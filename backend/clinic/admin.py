from django.contrib import admin

from .access import record_assignment
from .models import AuditEvent, Department, Facility, Organization, RoleAssignment

admin.site.register([Organization, Facility, Department])


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "facility", "role")
    list_filter = ("role", "facility")
    actions = None

    def has_change_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record_assignment(obj, "role.granted", request.user)

    def delete_model(self, request, obj):
        record_assignment(obj, "role.revoked", request.user)
        super().delete_model(request, obj)


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "facility", "action", "subject_id", "actor")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False