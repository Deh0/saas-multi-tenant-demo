from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import Address, AuditLog, Employee, LGPDConsent, Role, User, UserMaster


class UserCreateForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("email", "cpf", "name", "surname")


class UserEditForm(UserChangeForm):
    class Meta(UserChangeForm.Meta):
        model = User
        fields = "__all__"


class EmployeeInline(admin.StackedInline):
    model = Employee
    extra = 0
    fk_name = "user"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserEditForm
    add_form = UserCreateForm
    ordering = ("email",)
    list_display = ("email", "name", "surname", "cpf", "is_staff", "is_active")
    search_fields = ("email", "name", "surname", "cpf")
    readonly_fields = ("last_login", "created_at", "updated_at")
    inlines = [EmployeeInline]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Dados pessoais", {"fields": ("cpf", "name", "surname", "phone_number", "date_of_birth")}),
        ("Acesso", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Segurança", {"fields": ("email_verified_at", "failed_login_attempts", "locked_until")}),
        ("Datas", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "cpf", "name", "surname", "password1", "password2"),
            },
        ),
    )


admin.site.register(Address)
admin.site.register(Role)
admin.site.register(UserMaster)
admin.site.register(LGPDConsent)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    """Somente leitura: a trilha de auditoria não pode ser alterada nem apagada."""

    list_display = ("created_at", "action", "user_email", "ip_address")
    list_filter = ("action",)
    search_fields = ("user_email", "ip_address")
    readonly_fields = [f.name for f in AuditLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
