from django.conf import settings
from django.db import models, transaction


class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class PickupLocation(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Equipment(models.Model):
    inventory_number = models.CharField(max_length=32, unique=True)
    name = models.CharField(max_length=100)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    description = models.TextField()
    location = models.ForeignKey(PickupLocation, on_delete=models.PROTECT)
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name", "inventory_number"]

    @classmethod
    @transaction.atomic
    def add_units(cls, *, quantity, name, category, location, description):
        # SQLite locks writes before allocating a batch of inventory numbers.
        existing_codes = cls.objects.filter(inventory_number__startswith="EQ-").values_list(
            "inventory_number", flat=True
        )
        numbers = (code.removeprefix("EQ-") for code in existing_codes)
        last_number = max((int(number) for number in numbers if number.isascii() and number.isdigit()), default=0)
        return cls.objects.bulk_create([
            cls(
                inventory_number=f"EQ-{number:06d}",
                name=name,
                category=category,
                location=location,
                description=description,
            )
            for number in range(last_number + 1, last_number + quantity + 1)
        ])

    def __str__(self):
        return f"{self.name} · {self.inventory_number}"


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "На рассмотрении"
        APPROVED = "approved", "Подтверждена"
        ISSUED = "issued", "Выдано"
        RETURNED = "returned", "Возвращено"
        REJECTED = "rejected", "Отклонена"
        CANCELLED = "cancelled", "Отменена"
        REVOKED = "revoked", "Отозвана сотрудником"

    RESERVED_STATUSES = (Status.PENDING, Status.APPROVED)
    BLOCKING_STATUSES = (*RESERVED_STATUSES, Status.ISSUED)

    equipment = models.ForeignKey(Equipment, on_delete=models.PROTECT)
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    purpose = models.CharField(max_length=300)
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    returned_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        permissions = [
            ("request_booking", "Can request and cancel own bookings"),
            ("review_booking", "Can review student bookings"),
        ]
        indexes = [
            models.Index(fields=["equipment", "status", "starts_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_at__gt=models.F("starts_at")),
                name="booking_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["equipment"],
                condition=models.Q(status="issued"),
                name="booking_one_issued_per_unit",
            ),
        ]
