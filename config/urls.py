from django.contrib.auth import views as auth_views
from django.urls import path

from bookings import views

urlpatterns = [
    path("register/", views.register_student, name="register"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", views.catalog, name="catalog"),
    path("equipment/add/", views.add_equipment, name="add_equipment"),
    path("equipment/options/", views.catalog_options, name="catalog_options"),
    path("equipment/<str:code>/edit/", views.edit_equipment, name="edit_equipment"),
    path("equipment/<str:code>/visibility/", views.set_equipment_visibility, name="equipment_visibility"),
    path("equipment/<int:pk>/book/", views.create_booking, name="book"),
    path("bookings/", views.booking_list, name="bookings"),
    path("bookings/<int:pk>/", views.booking_detail, name="booking"),
    path("bookings/<int:pk>/status/", views.change_status, name="change_status"),
]
