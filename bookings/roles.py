from django.contrib.auth.models import Group, Permission


def get_role_group(name, codename):
    permission = Permission.objects.get(
        content_type__app_label="bookings",
        content_type__model="booking",
        codename=codename,
    )
    group, _ = Group.objects.get_or_create(name=name)
    group.permissions.add(permission)
    return group
