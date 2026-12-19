from django import forms
from django.utils import timezone

from .models import Booking, Category, Equipment, PickupLocation


class EquipmentEditForm(forms.ModelForm):
    class Meta:
        model = Equipment
        fields = ["name", "category", "location", "description"]
        labels = {
            "name": "Название модели",
            "category": "Категория",
            "location": "Место выдачи",
            "description": "Описание",
        }
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class EquipmentAddForm(EquipmentEditForm):
    quantity = forms.IntegerField(
        label="Количество экземпляров",
        min_value=1,
        max_value=1000,
        initial=1,
        help_text="До 1000 экземпляров за одно добавление.",
    )


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name"]
        labels = {"name": "Название категории"}


class PickupLocationForm(forms.ModelForm):
    class Meta:
        model = PickupLocation
        fields = ["name"]
        labels = {"name": "Название места выдачи"}


class BookingPeriodForm(forms.Form):
    starts_at = forms.DateTimeField(
        label="Начало",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
        ),
    )
    ends_at = forms.DateTimeField(
        label="Окончание",
        input_formats=["%Y-%m-%dT%H:%M"],
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
        ),
    )

    def clean(self):
        data = super().clean()
        start = data.get("starts_at")
        end = data.get("ends_at")
        if start and start <= timezone.now():
            self.add_error("starts_at", "Выберите время в будущем.")
        if start and end and end <= start:
            self.add_error("ends_at", "Окончание должно быть позже начала.")
        return data


class BookingForm(BookingPeriodForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("starts_at", "ends_at"):
            self.fields[name].widget = forms.HiddenInput()

    purpose = forms.CharField(
        label="Цель бронирования",
        max_length=300,
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class StatusForm(forms.Form):
    status = forms.ChoiceField(
        choices=Booking.Status.choices,
    )
