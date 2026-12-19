from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction

from bookings.models import Category, Equipment, PickupLocation
from bookings.roles import get_role_group


class Command(BaseCommand):
    help = "Создаёт роли, локальные демо-аккаунты и каталог оборудования."

    @transaction.atomic
    def handle(self, *args, **options):
        student = get_role_group("Студенты", "request_booking")
        employee = get_role_group("Сотрудники", "review_booking")

        for username, password, name, group in [
            ("student1", "Campus-Student1!27", "Анна", student),
            ("student2", "Campus-Student2!54", "Иван", student),
            ("employee", "Campus-Employee!83", "Мария", employee),
        ]:
            if User.objects.filter(username=username).exists():
                continue
            user = User.objects.create_user(username=username, password=password, first_name=name)
            user.groups.add(group)

        for number, name, category, location, description in [
            ("NB-001", "Lenovo ThinkPad", "Ноутбуки", "Лаборатория 302",
             "Ноутбук с блоком питания для занятий и презентаций."),
            ("MS-001", "Logitech M185", "Мыши", "Лаборатория 302",
             "Беспроводная мышь с USB-приёмником."),
            ("MS-002", "Logitech M185", "Мыши", "Лаборатория 302",
             "Беспроводная мышь с USB-приёмником."),
            ("MS-003", "Logitech M185", "Мыши", "Лаборатория 302",
             "Беспроводная мышь с USB-приёмником."),
            ("PJ-001", "Epson EB-FH52", "Проекторы", "Лаборатория 302",
             "Проектор Full HD с кабелем HDMI и пультом."),
            ("AV-001", "Logitech C920", "Аудио и видео", "Медиалаборатория 218",
             "Веб-камера с USB-подключением и встроенным микрофоном."),
            ("AV-002", "Zoom H1n", "Аудио и видео", "Медиалаборатория 218",
             "Портативный диктофон для записи интервью и выступлений."),
        ]:
            if Equipment.objects.filter(inventory_number=number).exists():
                continue
            category_option, _ = Category.objects.get_or_create(name=category)
            location_option, _ = PickupLocation.objects.get_or_create(name=location)
            Equipment.objects.create(
                inventory_number=number,
                name=name,
                category=category_option,
                location=location_option,
                description=description,
            )

        self.stdout.write(self.style.SUCCESS("Демо-данные готовы."))
