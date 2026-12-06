from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .models import (CompanyProfile, CourierProfile, Order, Product, Review, Transport,
                     User)

PASSWORD = 'Str0ng-pass-91'


def make_courier(username, capacity=10, company=None):
    transport = Transport.objects.create(name=f'Транспорт {username}', speed=15, capacity=capacity)
    user = User.objects.create_user(username, password=PASSWORD, role=User.Role.COURIER)
    return CourierProfile.objects.create(user=user, transport=transport, company=company)


def make_client(username):
    return User.objects.create_user(username, password=PASSWORD, role=User.Role.CLIENT)


class OrderLogicTests(TestCase):
    """Проверка бизнес-логики заявки: цена, статусы, отзывы."""

    def setUp(self):
        self.client_user = make_client('client1')
        self.product = Product.objects.create(name='Коробка', weight=2)
        self.courier = make_courier('courier1', capacity=10)

    def new_order(self, quantity=1):
        return Order.objects.create(
            client=self.client_user, product=self.product, quantity=quantity,
            pickup_address='Откуда', delivery_address='Куда')

    def test_price_is_base_plus_weight(self):
        order = self.new_order(quantity=3)  # вес 6 кг
        self.assertEqual(order.price, Decimal('8.00'))  # 5 + 0.5 * 6

    def test_full_cycle_of_statuses(self):
        order = self.new_order()
        self.assertEqual(order.status, Order.Status.NEW)
        order.accept(self.courier)
        self.assertEqual(order.status, Order.Status.ACCEPTED)
        self.assertEqual(order.courier, self.courier)
        order.start()
        self.assertEqual(order.status, Order.Status.IN_TRANSIT)
        order.deliver()
        self.assertEqual(order.status, Order.Status.DELIVERED)

    def test_cannot_skip_statuses(self):
        order = self.new_order()
        with self.assertRaises(ValueError):
            order.start()
        with self.assertRaises(ValueError):
            order.deliver()

    def test_cancel_only_new_order(self):
        order = self.new_order()
        order.accept(self.courier)
        with self.assertRaises(ValueError):
            order.cancel()

    def test_new_order_can_be_cancelled(self):
        order = self.new_order()
        order.cancel()
        self.assertEqual(order.status, Order.Status.CANCELED)

    def test_courier_cannot_take_too_heavy_order(self):
        order = self.new_order(quantity=6)  # 12 кг при вместимости 10
        with self.assertRaises(ValueError):
            order.accept(self.courier)

    def test_courier_has_only_one_active_order(self):
        first = self.new_order()
        second = self.new_order()
        first.accept(self.courier)
        with self.assertRaises(ValueError):
            second.accept(self.courier)

    def test_unavailable_courier_cannot_accept(self):
        self.courier.is_available = False
        self.courier.save()
        with self.assertRaises(ValueError):
            self.new_order().accept(self.courier)

    def test_review_only_after_delivery_and_only_once(self):
        order = self.new_order()
        self.assertFalse(order.can_be_reviewed)
        order.accept(self.courier)
        order.start()
        order.deliver()
        self.assertTrue(order.can_be_reviewed)
        Review.objects.create(order=order, rating=5)
        order = Order.objects.get(pk=order.pk)
        self.assertFalse(order.can_be_reviewed)

    def test_courier_rating_is_average_of_reviews(self):
        self.assertIsNone(self.courier.rating)
        for rating in (5, 4):
            order = self.new_order()
            order.accept(self.courier)
            order.start()
            order.deliver()
            Review.objects.create(order=order, rating=rating)
        self.assertEqual(self.courier.rating, 4.5)


class AccessTests(TestCase):
    """Проверка разграничения доступа между ролями."""

    def setUp(self):
        self.client_a = make_client('client_a')
        self.client_b = make_client('client_b')
        self.courier_a = make_courier('courier_a')
        self.courier_b = make_courier('courier_b')
        product = Product.objects.create(name='Книга', weight=1)
        self.order = Order.objects.create(
            client=self.client_a, product=product, quantity=1,
            pickup_address='Откуда', delivery_address='Куда')

    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse('client_home'))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response['Location'])

    def test_client_cannot_open_courier_pages(self):
        self.client.login(username='client_a', password=PASSWORD)
        response = self.client.get(reverse('courier_home'))
        self.assertEqual(response.status_code, 403)

    def test_courier_cannot_open_client_pages(self):
        self.client.login(username='courier_a', password=PASSWORD)
        response = self.client.get(reverse('client_home'))
        self.assertEqual(response.status_code, 403)

    def test_client_cannot_see_someone_elses_order(self):
        self.client.login(username='client_b', password=PASSWORD)
        response = self.client.get(reverse('order_detail', args=[self.order.pk]))
        self.assertEqual(response.status_code, 404)

    def test_client_sees_own_order(self):
        self.client.login(username='client_a', password=PASSWORD)
        response = self.client.get(reverse('order_detail', args=[self.order.pk]))
        self.assertEqual(response.status_code, 200)

    def test_courier_cannot_see_order_taken_by_other_courier(self):
        self.order.accept(self.courier_a)
        self.client.login(username='courier_b', password=PASSWORD)
        response = self.client.get(reverse('courier_order_detail', args=[self.order.pk]))
        self.assertEqual(response.status_code, 404)

    def test_courier_can_see_free_order(self):
        self.client.login(username='courier_b', password=PASSWORD)
        response = self.client.get(reverse('courier_order_detail', args=[self.order.pk]))
        self.assertEqual(response.status_code, 200)

    def test_courier_accepts_order_through_page(self):
        self.client.login(username='courier_a', password=PASSWORD)
        url = reverse('courier_order_action', args=[self.order.pk, 'accept'])
        self.client.post(url)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.ACCEPTED)
        self.assertEqual(self.order.courier, self.courier_a)

    def test_registration_creates_profile_for_company(self):
        response = self.client.post(reverse('register'), {
            'username': 'new_company',
            'password1': PASSWORD,
            'password2': PASSWORD,
            'role': User.Role.COMPANY,
            'company_name': 'Тестовая компания',
        })
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username='new_company')
        self.assertEqual(user.role, User.Role.COMPANY)
        self.assertTrue(CompanyProfile.objects.filter(user=user).exists())
