import django.db.models.deletion
from django.db import migrations, models


def populate_references(apps, schema_editor):
    Equipment = apps.get_model("bookings", "Equipment")
    Category = apps.get_model("bookings", "Category")
    PickupLocation = apps.get_model("bookings", "PickupLocation")
    database = schema_editor.connection.alias

    for legacy_name, reference, option_model in [
        ("legacy_category", "category_id", Category),
        ("legacy_location", "location_id", PickupLocation),
    ]:
        units = Equipment.objects.using(database)
        names = list(units.order_by().values_list(legacy_name, flat=True).distinct())
        for name in names:
            option, _ = option_model.objects.using(database).get_or_create(name=name)
            units.filter(**{legacy_name: name}).update(**{reference: option.pk})


def restore_names(apps, schema_editor):
    Equipment = apps.get_model("bookings", "Equipment")
    units = Equipment.objects.using(schema_editor.connection.alias)
    for unit in units.select_related("category", "location").iterator():
        unit.legacy_category = unit.category.name
        unit.legacy_location = unit.location.name
        unit.save(update_fields=["legacy_category", "legacy_location"])


class Migration(migrations.Migration):
    dependencies = [("bookings", "0002_booking_issued_at_booking_returned_at_and_more")]

    operations = [
        migrations.CreateModel(
            name="Category",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=60, unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="PickupLocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.RenameField("equipment", "category", "legacy_category"),
        migrations.RenameField("equipment", "location", "legacy_location"),
        migrations.AlterField("equipment", "legacy_category", models.CharField(max_length=60, null=True)),
        migrations.AlterField("equipment", "legacy_location", models.CharField(max_length=100, null=True)),
        migrations.AddField(
            "equipment", "category",
            models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="bookings.category"),
        ),
        migrations.AddField(
            "equipment", "location",
            models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="bookings.pickuplocation"),
        ),
        migrations.RunPython(populate_references, restore_names),
        migrations.RemoveField("equipment", "legacy_category"),
        migrations.RemoveField("equipment", "legacy_location"),
        migrations.AlterField(
            "equipment", "category",
            models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="bookings.category"),
        ),
        migrations.AlterField(
            "equipment", "location",
            models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="bookings.pickuplocation"),
        ),
        migrations.AlterField(
            "booking", "status",
            models.CharField(
                choices=[
                    ("pending", "На рассмотрении"),
                    ("approved", "Подтверждена"),
                    ("issued", "Выдано"),
                    ("returned", "Возвращено"),
                    ("rejected", "Отклонена"),
                    ("cancelled", "Отменена"),
                    ("revoked", "Отозвана сотрудником"),
                ],
                default="pending",
                max_length=12,
            ),
        ),
    ]
