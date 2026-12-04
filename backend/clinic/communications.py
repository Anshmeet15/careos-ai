from uuid import uuid4

from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .messaging_adapters import PROVIDERS
from .models import AuditEvent, Campaign, Communication, Facility, MessageTemplate, Patient, PatientConsent, RoleAssignment
from .workflow import clean, conflict, event

Role = RoleAssignment.Role
Channel = PatientConsent.Channel
Purpose = PatientConsent.Purpose


class ConsentForm(serializers.Serializer):
    channel = serializers.ChoiceField(choices=Channel.choices)
    purpose = serializers.ChoiceField(choices=Purpose.choices)
    allowed = serializers.BooleanField()


class MessageForm(serializers.Serializer):
    channel = serializers.ChoiceField(choices=Channel.choices)
    purpose = serializers.ChoiceField(choices=Purpose.choices)
    body = serializers.CharField(max_length=1200, required=False)
    template = serializers.IntegerField(min_value=1, required=False)
    request_id = serializers.UUIDField()


class TemplateForm(serializers.ModelSerializer):
    class Meta:
        model = MessageTemplate
        fields = ("title", "language", "body")


class CampaignForm(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    template = serializers.IntegerField(min_value=1)
    channel = serializers.ChoiceField(choices=list(PROVIDERS))
    scheduled_at = serializers.DateTimeField()
    patient_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), max_length=200,
                                        required=False, default=list)


def lock(facility):
    Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def consent(request, organization_id, facility_id, patient_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    patient = get_object_or_404(Patient, pk=patient_id, facility=facility)
    if request.method == "POST":
        lock(facility)
        values = clean(ConsentForm, request.data)
        row, _ = PatientConsent.objects.update_or_create(patient=patient, channel=values["channel"],
            purpose=values["purpose"], defaults={"allowed": values["allowed"]})
        event(request, facility, "communications.consent_updated", row)
    return Response(list(PatientConsent.objects.filter(patient=patient).values("channel", "purpose", "allowed")))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def messages(request, organization_id, facility_id, patient_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    patient = get_object_or_404(Patient, pk=patient_id, facility=facility)
    rows = Communication.objects.filter(patient=patient).order_by("-pk")
    if request.method == "POST":
        lock(facility)
        values = clean(MessageForm, request.data)
        template_id = values.pop("template", None)
        if values["channel"] == Channel.CALL:
            if not values.get("body") or template_id:
                raise ValidationError({"body": "Enter a manual call note."})
            state = "logged"
        else:
            template = get_object_or_404(MessageTemplate, facility=facility, pk=template_id, approved_at__isnull=False)
            values["body"] = template.body
            state = "awaiting setup"
        previous = rows.filter(request_id=values["request_id"]).first()
        if previous:
            if (previous.body, previous.channel, previous.purpose) != (values["body"], values["channel"], values["purpose"]):
                return conflict("This communication request was already used.")
            return Response({"id": previous.pk, "status": previous.status})
        if values["channel"] != Channel.CALL:
            if not PatientConsent.objects.filter(patient=patient, channel=values["channel"],
                                                purpose=values["purpose"], allowed=True).exists():
                raise PermissionDenied("The patient has not opted in to this channel and purpose.")
            state = PROVIDERS[values["channel"]].deliver(channel=values["channel"], request_id=values["request_id"])["status"]
        row = Communication.objects.create(patient=patient, actor=request.user, status=state, **values)
        event(request, facility, "communications.record_created", row)
        return Response({"id": row.pk, "status": row.status}, status=201)
    return Response(list(rows.values("id", "channel", "purpose", "body", "status", "created_at")[:100]))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def templates(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN, Role.RECEPTION})
    rows = MessageTemplate.objects.filter(facility=facility)
    if request.method == "POST":
        if Role.ADMIN not in roles:
            raise PermissionDenied()
        row = rows.create(facility=facility, **clean(TemplateForm, request.data))
        event(request, facility, "communications.template_created", row)
    if Role.ADMIN not in roles:
        rows = rows.filter(approved_at__isnull=False)
    return Response(list(rows.order_by("title", "pk").values("id", "title", "language", "body", "approved_at")))


@never_cache
@api_view(["POST"])
@transaction.atomic
def approve(request, organization_id, facility_id, template_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    row = get_object_or_404(MessageTemplate.objects.select_for_update(), facility=facility, pk=template_id)
    if not row.approved_at:
        row.approved_at = timezone.now()
        row.save(update_fields=["approved_at"])
        event(request, facility, "communications.template_approved", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def campaigns(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    rows = Campaign.objects.filter(facility=facility)
    if request.method == "POST":
        data = clean(CampaignForm, request.data)
        template = get_object_or_404(MessageTemplate, facility=facility, approved_at__isnull=False,
                                     pk=data.pop("template"))
        selected_ids = set(data.pop("patient_ids"))
        selected = list(Patient.objects.filter(facility=facility, pk__in=selected_ids).values_list("pk", flat=True))
        if len(selected) != len(selected_ids):
            raise ValidationError({"patient_ids": "Select patient IDs from this facility."})
        row = rows.create(facility=facility, template=template, **data)
        row.selected_patients.set(selected)
        event(request, facility, "campaign.scheduled", row)
    return Response([
        {"id": row.pk, "title": row.title, "channel": row.channel, "scheduled_at": row.scheduled_at,
         "executed_at": row.executed_at, "suppressed": row.suppressed,
         "simulated": row.simulations}
        for row in rows.annotate(simulations=Count("communication")).order_by("-pk")[:100]
    ])


@never_cache
@api_view(["POST"])
@transaction.atomic
def campaign_run(request, organization_id, facility_id, campaign_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    lock(facility)
    row = get_object_or_404(Campaign.objects.select_for_update(), pk=campaign_id, facility=facility)
    test = request.data.get("test") is True
    if test:
        result = PROVIDERS[row.channel].deliver(channel=row.channel, request_id=uuid4())
        event(request, facility, "campaign.test_simulated", row)
        return Response(result)
    if row.executed_at:
        return Response({"id": row.pk, "executed_at": row.executed_at})
    if row.scheduled_at > timezone.now():
        return conflict("This campaign is not due.")
    return Response(simulate_campaign(facility, row, request.user))


def simulate_campaign(facility, row, actor):
    """Execute one due campaign with the facility and campaign row locked."""
    audience = Patient.objects.filter(facility=facility)
    if row.selected_patients.exists():
        audience = audience.filter(pk__in=row.selected_patients.all())
    eligible = PatientConsent.objects.filter(
        patient__in=audience, channel=row.channel, purpose=Purpose.CAMPAIGN, allowed=True,
    ).values_list("patient_id", flat=True)
    recipients = list(eligible)
    row.suppressed = audience.count() - len(recipients)
    for patient_id in recipients:
        key = uuid4()
        result = PROVIDERS[row.channel].deliver(channel=row.channel, request_id=key)
        Communication.objects.create(patient_id=patient_id, campaign=row, actor=actor, channel=row.channel,
                                     purpose=Purpose.CAMPAIGN, body=row.template.body, status=result["status"], request_id=key)
    row.executed_at = timezone.now()
    row.save(update_fields=["executed_at", "suppressed"])
    AuditEvent.objects.create(facility=facility, actor=actor, action="campaign.simulation_completed", subject_id=row.pk)
    return {"id": row.pk, "simulated": len(recipients), "suppressed": row.suppressed}
