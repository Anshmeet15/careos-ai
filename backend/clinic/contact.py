from django.conf import settings
from django.db import transaction
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from .access import facility_scope
from .models import AuditEvent, ContactMessage, Facility, RoleAssignment
from .workflow import clean, conflict


class ContactThrottle(SimpleRateThrottle):
    scope = "public_contact"
    rate = "10/min"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class ContactForm(serializers.Serializer):
    request_key = serializers.UUIDField()
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    message = serializers.CharField(max_length=2000)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ContactThrottle])
@csrf_protect
@transaction.atomic
def submit(request):
    facility = Facility.objects.filter(pk=settings.PATIENT_PORTAL_FACILITY_ID).first()
    if not facility:
        return Response({"detail": "Contact submissions are currently unavailable."}, status=503)
    values = clean(ContactForm, request.data)
    row, created = ContactMessage.objects.get_or_create(
        facility=facility, request_key=values.pop("request_key"), defaults=values,
    )
    if not created and any(getattr(row, field) != value for field, value in values.items()):
        return conflict("A different message was already received for this form. Open a new form to send another.")
    if created:
        AuditEvent.objects.create(facility=facility, action="contact.received", subject_id=row.pk)
    return Response({"id": row.pk}, status=201 if created else 200)


@never_cache
@api_view(["GET"])
def inbox(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id,
                                 allowed_roles={RoleAssignment.Role.ADMIN, RoleAssignment.Role.RECEPTION})
    rows = ContactMessage.objects.filter(facility=facility).order_by("-pk")
    before = request.query_params.get("before")
    if before is not None:
        rows = rows.filter(pk__lt=serializers.IntegerField(min_value=1).run_validation(before))
    messages = list(rows.values("id", "name", "email", "message", "created_at")[:51])
    return Response({"messages": messages[:50], "next_before": messages[49]["id"] if len(messages) > 50 else None})
