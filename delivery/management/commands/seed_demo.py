from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from delivery.models import (CompanyProfile, CourierProfile, Order, Product, Review,
                             Transport, User)

PASSWORD = 'demo12345'


class Command(BaseCommand):
    help = 'Создаёт демонстрационные данные: компании, курьеров, клиентов, заявки и отзывы.'

    def handle(self, *args, **options):
        if User.objects.filter(username='client_alex').exists():
            self.stdout.write(self.style.WARNING('Демо-данные уже созданы, ничего не делаю.'))
            return
        try:
            with transaction.atomic():
                self.create_demo_data()
        except ValueError as error:
            raise CommandError(
                f'Не удалось создать заявки: {error} '
                'Проверьте, что в админке нет транспорта и продуктов с такими же названиями '
                'и другими характеристиками.'
            )
        self.stdout.write(self.style.SUCCESS('Демо-данные созданы.'))
        self.stdout.write(f'Пароль для всех демо-пользователей: {PASSWORD}')
        self.stdout.write('Клиенты: client_alex, client_maria, client_oleg')
        self.stdout.write('Курьеры: courier_anna, courier_ivan, courier_olga, courier_max')
        self.stdout.write('Компании: company_fast, company_city')

    # --- вспомогательные функции ---

    def make_user(self, username, first, last, role):
        return User.objects.create_user(
            username, password=PASSWORD, first_name=first, last_name=last, role=role)

    def make_company(self, username, name, phone, address, description):
        user = self.make_user(username, name, '', User.Role.COMPANY)
        return CompanyProfile.objects.create(
            user=user, name=name, phone=phone, address=address, description=description)

    def make_courier(self, username, first, last, company, transport, phone):
        user = self.make_user(username, first, last, User.Role.COURIER)
        return CourierProfile.objects.create(
            user=user, company=company, transport=transport, phone=phone)

    def make_order(self, client, product, quantity, pickup, delivery, comment=''):
        return Order.objects.create(
            client=client, product=product, quantity=quantity,
            pickup_address=pickup, delivery_address=delivery, comment=comment)

    def complete(self, order, courier, rating=None, text=''):
        order.accept(courier)
        order.start()
        order.deliver()
        if rating:
            Review.objects.create(order=order, rating=rating, text=text)

    # --- сами данные ---

    def create_demo_data(self):
        walk, _ = Transport.objects.get_or_create(
            name='Пеший', defaults={'speed': 5, 'capacity': 5})
        bike, _ = Transport.objects.get_or_create(
            name='Велосипед', defaults={'speed': 15, 'capacity': 10})
        moto, _ = Transport.objects.get_or_create(
            name='Мотоцикл', defaults={'speed': 40, 'capacity': 30})
        car, _ = Transport.objects.get_or_create(
            name='Автомобиль', defaults={'speed': 50, 'capacity': 200})

        pizza, _ = Product.objects.get_or_create(name='Пицца', defaults={'weight': 0.8})
        book, _ = Product.objects.get_or_create(name='Книга', defaults={'weight': 0.5})
        docs, _ = Product.objects.get_or_create(
            name='Коробка с документами', defaults={'weight': 2})
        food, _ = Product.objects.get_or_create(
            name='Ящик с продуктами', defaults={'weight': 8})

        fast = self.make_company(
            'company_fast', 'БыстроДоставка', '+375 29 111-11-11',
            'Минск, пр. Независимости, 10', 'Быстрая доставка по городу в течение часа.')
        city = self.make_company(
            'company_city', 'ГородКурьер', '+375 29 222-22-22',
            'Минск, ул. Мясникова, 5', 'Доставка грузов любого веса.')

        anna = self.make_courier('courier_anna', 'Анна', 'Петрова', fast, bike, '+375 29 301-00-01')
        ivan = self.make_courier('courier_ivan', 'Иван', 'Сидоров', fast, moto, '+375 29 301-00-02')
        olga = self.make_courier('courier_olga', 'Ольга', 'Ковалёва', city, car, '+375 29 301-00-03')
        max_ = self.make_courier('courier_max', 'Максим', 'Орлов', city, walk, '+375 29 301-00-04')

        alex = self.make_user('client_alex', 'Алексей', 'Иванов', User.Role.CLIENT)
        maria = self.make_user('client_maria', 'Мария', 'Смирнова', User.Role.CLIENT)
        oleg = self.make_user('client_oleg', 'Олег', 'Кузнецов', User.Role.CLIENT)

        # доставленные заявки с отзывами
        self.complete(
            self.make_order(alex, pizza, 2, 'ул. Притыцкого, 20', 'ул. Немига, 3'),
            ivan, 5, 'Привезли горячей и быстро.')
        self.complete(
            self.make_order(maria, docs, 1, 'пр. Победителей, 9', 'ул. Кальварийская, 15'),
            ivan, 4, 'Всё хорошо, немного опоздал.')
        self.complete(
            self.make_order(oleg, book, 3, 'ул. Мясникова, 40', 'ул. Берсона, 8'),
            anna, 5, 'Отлично!')
        self.complete(
            self.make_order(alex, food, 4, 'ул. Козлова, 1', 'ул. Червякова, 12'),
            olga, 4, 'Груз доставлен в целости.')
        self.complete(
            self.make_order(maria, book, 2, 'ул. Интернациональная, 7', 'ул. Революционная, 3'),
            max_, 3, 'Долго шёл пешком.')

        # заявки в работе
        self.make_order(oleg, pizza, 1, 'ул. Сурганова, 2', 'ул. Янки Купалы, 6').accept(anna)

        in_transit = self.make_order(
            alex, docs, 2, 'ул. Мельникайте, 4', 'пр. Дзержинского, 70',
            'Позвоните за 10 минут до приезда.')
        in_transit.accept(olga)
        in_transit.start()

        # свободные и отменённая
        self.make_order(maria, pizza, 3, 'ул. Куйбышева, 21', 'ул. Богдановича, 18')
        self.make_order(oleg, book, 1, 'ул. Бобруйская, 6', 'ул. Ленина, 11')
        cancelled = self.make_order(alex, pizza, 1, 'ул. Сторожовская, 3', 'ул. Гикало, 9')
        cancelled.cancel()
