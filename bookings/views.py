from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import (
    BookingForm, BookingPeriodForm, CategoryForm, EquipmentAddForm, EquipmentEditForm,
    PickupLocationForm, StatusForm,
)
from .models import Booking, Category, Equipment, PickupLocation
from .roles import get_role_group

REQUEST = "bookings.request_booking"
REVIEW = "bookings.review_booking"
Status = Booking.Status


def equipment_with_availability(units, start, end=None):
    if end is None:
        unavailable = Q(
            status__in=Booking.RESERVED_STATUSES, starts_at__lte=start, ends_at__gt=start
        ) | Q(status=Status.ISSUED)
    else:
        unavailable = Q(
            status__in=Booking.BLOCKING_STATUSES, starts_at__lt=end, ends_at__gt=start
        ) | Q(status=Status.ISSUED, ends_at__lte=timezone.now())
    conflicts = Booking.objects.filter(unavailable, equipment_id=OuterRef("pk"))
    return units.annotate(is_unavailable=Exists(conflicts))


def catalog_for_student(request, equipment):
    period = BookingPeriodForm(request.GET if "starts_at" in request.GET or "ends_at" in request.GET else None)
    if period.is_valid():
        start, end = period.cleaned_data["starts_at"], period.cleaned_data["ends_at"]
        query = urlencode({name: period[name].value() for name in period.fields})
    else:
        start, end, query = timezone.now(), None, ""

    models = {}
    for unit in equipment_with_availability(equipment, start, end):
        key = (unit.category_id, unit.name, unit.location_id)
        model = models.setdefault(key, {"equipment": unit, "total": 0, "available": 0})
        model["total"] += 1
        model["available"] += not unit.is_unavailable
    return {"period": period, "models": models.values(), "interval_query": query, "zone": settings.TIME_ZONE}


def visible_bookings(user):
    bookings = Booking.objects.select_related("equipment", "student")
    if user.has_perm(REVIEW):
        return bookings
    if user.has_perm(REQUEST):
        return bookings.filter(student=user)
    raise PermissionDenied


def allowed_statuses(user, booking, now):
    if user.has_perm(REVIEW):
        if booking.status == Status.PENDING:
            if now < booking.ends_at:
                return (Status.APPROVED, Status.REJECTED, Status.REVOKED)
            return (Status.REJECTED,)
        if booking.status == Status.APPROVED and now < booking.ends_at:
            if booking.starts_at <= now:
                return (Status.ISSUED, Status.REVOKED)
            return (Status.REVOKED,)
        if booking.status == Status.ISSUED:
            return (Status.RETURNED,)

    if (
        booking.starts_at > now
        and user.has_perm(REQUEST)
        and booking.student_id == user.pk
        and booking.status in Booking.RESERVED_STATUSES
    ):
        return (Status.CANCELLED,)
    return ()


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
def register_student(request):
    if request.user.is_authenticated:
        return redirect("catalog")

    form = UserCreationForm(request.POST if request.method == "POST" else None)
    if request.method == "POST":
        with transaction.atomic():
            if form.is_valid():
                user = form.save()
                user.groups.add(get_role_group("Студенты", "request_booking"))
                messages.success(request, "Аккаунт создан. Войдите в сервис.")
                return redirect("login")
    return render(request, "registration/register.html", {"form": form})


@never_cache
@login_required
@require_safe
def catalog(request):
    equipment = Equipment.objects.select_related("category", "location")
    active = equipment.filter(active=True)
    if not request.user.has_perm(REVIEW):
        return render(request, "catalog_student.html", catalog_for_student(request, active))

    unit_bookings = Booking.objects.filter(equipment_id=OuterRef("pk"))
    inventory = list(active.annotate(
        is_reserved=Exists(unit_bookings.filter(
            status__in=Booking.RESERVED_STATUSES, ends_at__gt=timezone.now()
        )),
        is_issued=Exists(unit_bookings.filter(status=Status.ISSUED)),
        return_count=Count("booking", filter=Q(booking__status=Status.RETURNED)),
    ))
    code = request.GET.get("code", "").strip()
    show_archived = request.GET.get("archived") == "1"
    archived = equipment.filter(active=False, inventory_number__icontains=code) if show_archived else ()
    context = {
        "equipment_list": [unit for unit in inventory if code.casefold() in unit.inventory_number.casefold()],
        "archived_list": archived,
        "code": code,
        "show_archived": show_archived,
        "inventory": {
            "total": len(inventory),
            "reserved": sum(unit.is_reserved and not unit.is_issued for unit in inventory),
            "issued": sum(unit.is_issued for unit in inventory),
            "returns": sum(unit.return_count for unit in inventory),
        },
    }
    return render(request, "catalog.html", context)


@never_cache
@login_required
@permission_required(REVIEW, raise_exception=True)
@require_http_methods(["GET", "HEAD", "POST"])
def add_equipment(request):
    form = EquipmentAddForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        added = Equipment.add_units(
            quantity=form.cleaned_data["quantity"],
            name=form.cleaned_data["name"],
            category=form.cleaned_data["category"],
            location=form.cleaned_data["location"],
            description=form.cleaned_data["description"],
        )
        codes = added[0].inventory_number
        if len(added) > 1:
            codes = f"{codes}–{added[-1].inventory_number}"
        messages.success(request, f"Добавлено экземпляров: {len(added)}. Инвентарные коды: {codes}.")
        return redirect("catalog")

    return render(request, "equipment_add.html", {"form": form})


@never_cache
@login_required
@permission_required(REVIEW, raise_exception=True)
@require_http_methods(["GET", "HEAD", "POST"])
def catalog_options(request):
    kind = request.POST.get("kind")
    category_form = CategoryForm(request.POST if kind == "category" else None, prefix="category")
    location_form = PickupLocationForm(request.POST if kind == "location" else None, prefix="location")
    if request.method == "POST":
        form = {"category": category_form, "location": location_form}.get(kind)
        if form is None:
            messages.error(request, "Выберите справочник.")
        else:
            with transaction.atomic():
                if form.is_valid():
                    option = form.save()
                    messages.success(request, f"Добавлено в справочник: {option.name}.")
                    return redirect("catalog_options")
    return render(request, "catalog_options.html", {
        "category_form": category_form,
        "location_form": location_form,
        "categories": Category.objects.all(),
        "locations": PickupLocation.objects.all(),
    })


def has_outstanding_bookings(equipment):
    return Booking.objects.filter(equipment=equipment).filter(
        Q(status=Status.ISSUED) | Q(status__in=Booking.RESERVED_STATUSES, ends_at__gt=timezone.now())
    ).exists()


@never_cache
@login_required
@permission_required(REVIEW, raise_exception=True)
@require_http_methods(["GET", "HEAD", "POST"])
def edit_equipment(request, code):
    equipment = get_object_or_404(Equipment, inventory_number=code)
    if request.method == "POST":
        with transaction.atomic():
            equipment.refresh_from_db()
            location_id = equipment.location_id
            form = EquipmentEditForm(request.POST, instance=equipment)
            if form.is_valid():
                if equipment.location_id != location_id and has_outstanding_bookings(equipment):
                    form.add_error("location", "Сначала завершите выдачу или отзовите действующие брони.")
                else:
                    form.save()
                    messages.success(request, f"Экземпляр {code} обновлён.")
                    return redirect("edit_equipment", code=code)
    else:
        form = EquipmentEditForm(instance=equipment)
    return render(request, "equipment_edit.html", {"equipment": equipment, "form": form})


@never_cache
@login_required
@permission_required(REVIEW, raise_exception=True)
@require_POST
def set_equipment_visibility(request, code):
    action = request.POST.get("action")
    if action not in ("archive", "restore"):
        messages.error(request, "Выберите действие с экземпляром.")
        return redirect("edit_equipment", code=code)

    with transaction.atomic():
        equipment = get_object_or_404(Equipment, inventory_number=code)
        if action == "archive" and has_outstanding_bookings(equipment):
            messages.error(request, "Сначала оформите возврат или отзовите действующие брони.")
            return redirect("edit_equipment", code=code)
        equipment.active = action == "restore"
        equipment.save(update_fields=["active"])

    if equipment.active:
        messages.success(request, f"Экземпляр {code} возвращён в каталог.")
        return redirect("catalog")
    messages.success(request, f"Экземпляр {code} снят с каталога.")
    return redirect(f"{reverse('catalog')}?archived=1")


@never_cache
@login_required
@permission_required(REQUEST, raise_exception=True)
@require_http_methods(["GET", "HEAD", "POST"])
def create_booking(request, pk):
    equipment = get_object_or_404(Equipment, pk=pk, active=True)
    form_data = request.POST if request.method == "POST" else request.GET
    period = BookingPeriodForm(form_data)
    if not period.is_valid():
        return redirect("catalog")

    start, end = period.cleaned_data["starts_at"], period.cleaned_data["ends_at"]
    units = Equipment.objects.filter(
        active=True, name=equipment.name, category=equipment.category, location=equipment.location
    )
    initial = {name: form_data[name] for name in period.fields}
    form = BookingForm(request.POST if request.method == "POST" else None, initial=initial)

    if request.method == "POST" and form.is_valid():
        # SQLite acquires the writer lock before selecting a free unit.
        with transaction.atomic():
            if start <= timezone.now():
                return redirect("catalog")
            unit = (
                equipment_with_availability(units, start, end)
                .filter(is_unavailable=False)
                .order_by("inventory_number")
                .first()
            )
            if unit is not None:
                booking = Booking.objects.create(
                    equipment=unit, student=request.user, **form.cleaned_data
                )
                messages.success(request, f"Заявка отправлена. Инвентарный код: {unit.inventory_number}.")
                return redirect("booking", pk=booking.pk)

    available = equipment_with_availability(units, start, end).filter(is_unavailable=False).count()
    return render(request, "book_form.html", {
        "equipment": equipment,
        "form": form,
        "start": start,
        "end": end,
        "available": available,
        "interval_query": urlencode(initial),
    })


@never_cache
@login_required
@require_safe
def booking_list(request):
    bookings = visible_bookings(request.user)
    status = request.GET.get("status", "")
    if status in Status.values:
        bookings = bookings.filter(status=status)
    else:
        status = ""
    pages = Paginator(bookings.order_by("-created_at", "-pk"), 20)
    return render(
        request,
        "booking_list.html",
        {"page": pages.get_page(request.GET.get("page")), "status": status, "statuses": Status.choices},
    )


@never_cache
@login_required
@require_safe
def booking_detail(request, pk):
    booking = get_object_or_404(visible_bookings(request.user), pk=pk)
    return render(
        request,
        "booking_detail.html",
        {"booking": booking, "actions": allowed_statuses(request.user, booking, timezone.now())},
    )


@never_cache
@login_required
@require_POST
def change_status(request, pk):
    form = StatusForm(request.POST)
    with transaction.atomic():
        booking = get_object_or_404(visible_bookings(request.user), pk=pk)
        if not form.is_valid():
            messages.error(request, "Выберите допустимое действие.")
            return redirect("booking", pk=pk)

        now = timezone.now()
        status = form.cleaned_data["status"]
        if status not in allowed_statuses(request.user, booking, now):
            messages.error(request, "Действие недоступно для этой брони.")
            return redirect("booking", pk=pk)

        changed_fields = ["status"]
        if status == Status.ISSUED:
            if Booking.objects.filter(equipment=booking.equipment, status=Status.ISSUED).exists():
                messages.error(request, "По этому коду уже есть выдача. Сначала оформите возврат.")
                return redirect("booking", pk=pk)
            booking.issued_at = now
            changed_fields.append("issued_at")
        elif status == Status.RETURNED:
            booking.returned_at = now
            changed_fields.append("returned_at")

        booking.status = status
        booking.save(update_fields=changed_fields)
        messages.success(request, "Статус брони обновлён.")
    return redirect("booking", pk=pk)
