from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from delivery.models import (CompanyProfile, CourierProfile, Order, Product, Review,
                             Transport, User)


class Command(BaseCommand):
    help = (
        'Удаляет данные проекта: отзывы, заявки, курьеров, компании и обычных пользователей. '
        'Суперпользователи сохраняются. Справочники (транспорт, продукты) остаются, '
        'если не указан ключ --catalog.'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--catalog', action='store_true',
            help='Дополнительно удалить справочники: транспорт и продукты.')
        parser.add_argument(
            '--superusers', action='store_true',
            help='Дополнительно удалить суперпользователей (будьте осторожны).')
        parser.add_argument(
            '--yes', action='store_true',
            help='Не спрашивать подтверждение.')

    def handle(self, *args, **options):
        users = User.objects.all() if options['superusers'] else User.objects.filter(
            is_superuser=False)

        counts = [
            ('Отзывы', Review.objects.count()),
            ('Заявки', Order.objects.count()),
            ('Курьеры', CourierProfile.objects.count()),
            ('Компании', CompanyProfile.objects.count()),
            ('Пользователи', users.count()),
        ]
        if options['catalog']:
            counts += [('Продукты', Product.objects.count()),
                       ('Транспорт', Transport.objects.count())]

        self.stdout.write('Будет удалено:')
        for name, count in counts:
            self.stdout.write(f'  {name}: {count}')
        if not options['superusers']:
            self.stdout.write('Суперпользователи сохраняются.')

        if not options['yes']:
            answer = input('Продолжить? Введите "да": ').strip().lower()
            if answer not in ('да', 'yes', 'y'):
                raise CommandError('Отменено, данные не тронуты.')

        
        with transaction.atomic():
            Review.objects.all().delete()
            Order.objects.all().delete()
            CourierProfile.objects.all().delete()
            CompanyProfile.objects.all().delete()
            users.delete()
            if options['catalog']:
                Product.objects.all().delete()
                Transport.objects.all().delete()

        self.stdout.write(self.style.SUCCESS('Готово: данные удалены.'))
