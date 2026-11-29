from django.db import transaction
from rest_framework.exceptions import NotFound, PermissionDenied

from .models import AuditEvent, Facility, RoleAssignment


def facility_scope(user, organization_id, facility_id, *, allowed_roles=None):
    facility = Facility.objects.filter(pk=facility_id, organization_id=organization_id).first()
    if facility is None:
        raise NotFound("Facility not found in this organization.")
    roles = set(RoleAssignment.objects.filter(user=user, facility=facility).values_list("role", flat=True))
    if not roles or (allowed_roles is not None and roles.isdisjoint(allowed_roles)):
        raise PermissionDenied("Your account does not have the required role at this facility.")
    return facility, roles


@transaction.atomic
def grant_role(*, user, facility, role, actor=None):
    assignment, created = RoleAssignment.objects.get_or_create(user=user, facility=facility, role=role)
    if created:
        record_assignment(assignment, "role.granted", actor)
    return assignment


def record_assignment(assignment, action, actor):
    return AuditEvent.objects.create(
        facility=assignment.facility, actor=actor, action=action, subject_id=assignment.pk,
        details={"user_id": assignment.user_id, "role": assignment.role},
    )