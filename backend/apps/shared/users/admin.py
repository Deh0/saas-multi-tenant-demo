from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # O UserAdmin padrão espera o campo username; ajustamos para o login por e-mail.
    ordering = ["email"]
    list_display = ["email", "name", "surname", "cpf", "is_staff", "is_active"]
    search_fields = ["email", "name", "surname", "cpf"]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (_("Dados pessoais"), {"fields": ("name", "surname", "cpf", "phone_number", "date_of_birth")}),
        (_("Permissões"), {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        (_("Datas"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "name", "surname", "cpf", "password1", "password2"),
            },
        ),
    )
