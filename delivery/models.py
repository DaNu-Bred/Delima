from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg


class User(AbstractUser):
    class Role(models.TextChoices):
        CLIENT = 'client', 'клиент'
        COMPANY = 'company', 'компания'
        COURIER = 'courier', 'курьер'

    role = models.CharField("Роль", max_length=20, choices=Role.choices, default=Role.CLIENT)


class Transport(models.Model):
    name = models.CharField("Название", max_length=50)
    speed = models.FloatField("Скорость, км/ч")
    capacity = models.FloatField("Грузоподъёмность, кг")

    class Meta:
        verbose_name = "Транспорт"
        verbose_name_plural = "Транспорт"

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField("Название", max_length=100)
    weight = models.FloatField("Вес единицы, кг")

    class Meta:
        verbose_name = "Продукт"
        verbose_name_plural = "Продукты"

    def __str__(self):
        return self.name


class CompanyProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='company_profile')
    name = models.CharField("Название", max_length=100)
    phone = models.CharField("Телефон", max_length=30, blank=True)
    address = models.CharField("Адрес офиса", max_length=200, blank=True)
    description = models.TextField("Описание", blank=True)

    class Meta:
        verbose_name = "Компания"
        verbose_name_plural = "Компании"

    def __str__(self):
        return self.name


class CourierProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='courier_profile')
    company = models.ForeignKey(CompanyProfile, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='couriers', verbose_name="Компания")
    transport = models.ForeignKey(Transport, on_delete=models.PROTECT, verbose_name="Транспорт")
    phone = models.CharField("Телефон", max_length=30, blank=True)
    is_available = models.BooleanField("Доступен для заявок", default=True)

    class Meta:
        verbose_name = "Курьер"
        verbose_name_plural = "Курьеры"

    def __str__(self):
        return self.user.get_full_name() or self.user.username

    @property
    def rating(self):
        """Средняя оценка по отзывам или None, если отзывов ещё нет."""
        result = self.orders.filter(review__isnull=False).aggregate(avg=Avg('review__rating'))['avg']
        return round(result, 1) if result is not None else None

    @property
    def is_busy(self):
        return self.orders.filter(status__in=[Order.Status.ACCEPTED, Order.Status.IN_TRANSIT]).exists()


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Новая'
        ACCEPTED = 'accepted', 'Принята'
        IN_TRANSIT = 'in_transit', 'В пути'
        DELIVERED = 'delivered', 'Доставлена'
        CANCELED = 'canceled', 'Отменена'

    BASE_PRICE = Decimal('5.00')
    PRICE_PER_KG = Decimal('0.50')

    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                               related_name='orders', verbose_name="Клиент")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, verbose_name="Продукт")
    quantity = models.PositiveIntegerField("Количество", default=1,
                                           validators=[MinValueValidator(1)])
    pickup_address = models.CharField("Адрес забора", max_length=200)
    delivery_address = models.CharField("Адрес доставки", max_length=200)
    desired_at = models.DateTimeField("Желаемые дата и время", null=True, blank=True)
    comment = models.TextField("Комментарий", blank=True)

    courier = models.ForeignKey(CourierProfile, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='orders', verbose_name="Курьер")
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    price = models.DecimalField("Стоимость", max_digits=8, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        verbose_name = "Заявка"
        verbose_name_plural = "Заявки"
        ordering = ['-created_at']

    def __str__(self):
        return f"Заявка №{self.pk}: {self.product} x{self.quantity}"

    @property
    def total_weight(self):
        return self.product.weight * self.quantity

    def calculate_price(self):
        price = self.BASE_PRICE + self.PRICE_PER_KG * Decimal(str(self.total_weight))
        return price.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    def save(self, *args, **kwargs):
        if self.price is None:
            self.price = self.calculate_price()
        super().save(*args, **kwargs)

    # --- логика смены статусов ---
    def accept(self, courier):
        if self.status != self.Status.NEW:
            raise ValueError("Заявку уже нельзя принять.")
        if not courier.is_available:
            raise ValueError("Курьер сейчас недоступен.")
        if courier.is_busy:
            raise ValueError("Сначала завершите текущую заявку.")
        if courier.transport.capacity < self.total_weight:
            raise ValueError("Груз слишком тяжёлый для транспорта курьера.")
        self.courier = courier
        self.status = self.Status.ACCEPTED
        self.save()

    def start(self):
        if self.status != self.Status.ACCEPTED:
            raise ValueError("В путь можно отправить только принятую заявку.")
        self.status = self.Status.IN_TRANSIT
        self.save()

    def deliver(self):
        if self.status != self.Status.IN_TRANSIT:
            raise ValueError("Доставить можно только заявку, которая в пути.")
        self.status = self.Status.DELIVERED
        self.save()

    def cancel(self):
        if self.status != self.Status.NEW:
            raise ValueError("Отменить можно только заявку, которую ещё не приняли.")
        self.status = self.Status.CANCELED
        self.save()

    @property
    def can_be_reviewed(self):
        return self.status == self.Status.DELIVERED and not hasattr(self, 'review')


class Review(models.Model):
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='review',
                                 verbose_name="Заявка")
    rating = models.PositiveSmallIntegerField("Оценка", validators=[MinValueValidator(1),
                                                                     MaxValueValidator(5)])
    text = models.TextField("Отзыв", blank=True)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"

    def __str__(self):
        return f"Отзыв на заявку №{self.order_id}: {self.rating}/5"