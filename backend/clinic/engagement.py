from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .followups import active_staff
from .models import CareReview, Patient, PatientFeedback, Referral, ReferralContact, RoleAssignment, Visit
from .workflow import clean, conflict, event

Role = RoleAssignment.Role


class ContactForm(serializers.ModelSerializer):
    class Meta:
        model = ReferralContact
        fields = ("clinician_name", "facility_name", "phone")


class ReferralForm(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    contact = serializers.IntegerField(min_value=1)
    direction = serializers.ChoiceField(choices=["inbound", "outbound"])
    owner = serializers.IntegerField(min_value=1)
    next_action = serializers.CharField(max_length=240)


class ReferralUpdate(serializers.Serializer):
    owner = serializers.IntegerField(min_value=1)
    next_action = serializers.CharField(max_length=240)
    appointment = serializers.IntegerField(min_value=1, allow_null=True)


class SurveyForm(serializers.Serializer):
    satisfaction = serializers.IntegerField(min_value=1, max_value=5)
    recommendation = serializers.IntegerField(min_value=0, max_value=10)
    complaint = serializers.CharField(max_length=1000, allow_blank=True, default="")


class FeedbackForm(SurveyForm):
    visit = serializers.IntegerField(min_value=1)


class ResolutionForm(serializers.Serializer):
    owner = serializers.IntegerField(min_value=1)
    resolution = serializers.CharField(max_length=1000, allow_blank=True)
    complete = serializers.BooleanField(default=False)


class RiskForm(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    risk = serializers.ChoiceField(choices=["routine", "elevated", "high"])
    reason = serializers.CharField(max_length=500)
    owner = serializers.IntegerField(min_value=1)


def front_desk(request, organization_id, facility_id):
    return facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})[0]


def survey(request, visit, values):
    row, created = PatientFeedback.objects.get_or_create(visit=visit, defaults=values)
    if not created and any(getattr(row, key) != value for key, value in values.items()):
        return conflict("Feedback has already been recorded for this visit.")
    if created:
        event(request, visit.patient.facility, "feedback.submitted", row)
    return Response({"id": row.pk}, status=201 if created else 200)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def contacts(request, organization_id, facility_id):
    facility = front_desk(request, organization_id, facility_id)
    rows = ReferralContact.objects.filter(facility=facility)
    if request.method == "POST":
        row = rows.create(facility=facility, **clean(ContactForm, request.data))
        event(request, facility, "referral.contact_created", row)
    return Response(list(rows.order_by("facility_name", "clinician_name").values("id", "clinician_name", "facility_name", "phone")))


def referral_data(row):
    state = "Received" if row.direction == "inbound" else "Referred"
    if row.appointment:
        state = ("Completed visit" if row.appointment.status == Visit.Status.COMPLETE else
                 row.appointment.get_status_display())
    return {"id": row.pk, "patient": row.patient.name, "patient_id": row.patient_id, "contact": row.contact.facility_name,
            "direction": row.direction, "owner": row.owner_id, "owner_name": row.owner.get_username(),
            "next_action": row.next_action, "appointment": row.appointment_id, "status": state}


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def referrals(request, organization_id, facility_id):
    facility = front_desk(request, organization_id, facility_id)
    rows = Referral.objects.filter(facility=facility).select_related("patient", "contact", "owner", "appointment")
    if request.method == "POST":
        values = clean(ReferralForm, request.data)
        patient = get_object_or_404(Patient, pk=values.pop("patient"), facility=facility)
        contact = get_object_or_404(ReferralContact, pk=values.pop("contact"), facility=facility)
        owner = get_object_or_404(active_staff(facility), pk=values.pop("owner"))
        row = Referral.objects.create(facility=facility, patient=patient, contact=contact, owner=owner, **values)
        event(request, facility, "referral.created", row)
        return Response(referral_data(row), status=201)
    return Response([referral_data(row) for row in rows.order_by("-pk")[:150]])


@never_cache
@api_view(["POST"])
@transaction.atomic
def update_referral(request, organization_id, facility_id, referral_id):
    facility = front_desk(request, organization_id, facility_id)
    row = get_object_or_404(Referral.objects.select_for_update(), facility=facility, pk=referral_id)
    values = clean(ReferralUpdate, request.data)
    row.owner = get_object_or_404(active_staff(facility), pk=values["owner"])
    row.next_action = values["next_action"]
    row.appointment = None
    if values["appointment"]:
        row.appointment = get_object_or_404(Visit, pk=values["appointment"], patient=row.patient)
    row.save(update_fields=["owner", "next_action", "appointment"])
    event(request, facility, "referral.updated", row)
    return Response(referral_data(row))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def feedback(request, organization_id, facility_id):
    facility = front_desk(request, organization_id, facility_id)
    if request.method == "POST":
        values = clean(FeedbackForm, request.data)
        visit = get_object_or_404(Visit, pk=values.pop("visit"), patient__facility=facility, status=Visit.Status.COMPLETE)
        return survey(request, visit, values)
    rows = PatientFeedback.objects.filter(visit__patient__facility=facility).select_related("owner", "visit__patient")
    return Response([{"id": row.pk, "visit": row.visit_id, "patient": row.visit.patient.name,
                      "satisfaction": row.satisfaction, "recommendation": row.recommendation,
                      "complaint": row.complaint, "owner": row.owner_id, "resolution": row.resolution,
                      "resolved_at": row.resolved_at} for row in rows.order_by("-pk")[:150]])


@never_cache
@api_view(["POST"])
@transaction.atomic
def resolve(request, organization_id, facility_id, feedback_id):
    facility = front_desk(request, organization_id, facility_id)
    row = get_object_or_404(PatientFeedback.objects.select_for_update(of=("self",)), pk=feedback_id,
                            visit__patient__facility=facility)
    values = clean(ResolutionForm, request.data)
    if not row.complaint or row.resolved_at:
        return conflict("This feedback has no open complaint.")
    if values["complete"] and not values["resolution"]:
        raise ValidationError({"resolution": "Record how the complaint was resolved."})
    row.owner = get_object_or_404(active_staff(facility), pk=values["owner"])
    row.resolution = values["resolution"]
    row.resolved_at = timezone.now() if values["complete"] else None
    row.save(update_fields=["owner", "resolution", "resolved_at"])
    event(request, facility, "feedback.complaint_resolved" if row.resolved_at else "feedback.complaint_updated", row)
    return Response({"id": row.pk})


@never_cache
@api_view(["GET"])
def clinical_staff(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.DOCTOR, Role.REVIEWER})
    staff = RoleAssignment.objects.filter(facility=facility, user__is_active=True, role__in=[Role.DOCTOR, Role.REVIEWER])
    return Response(list(staff.order_by("user__username").values("user_id", "user__username").distinct()))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def risk_review(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.DOCTOR, Role.REVIEWER})
    visit_scope = Visit.objects.filter(patient__facility=facility)
    rows = CareReview.objects.filter(visit__patient__facility=facility).select_related("visit__patient", "owner")
    if Role.REVIEWER not in roles:
        visit_scope = visit_scope.filter(doctor=request.user)
        rows = rows.filter(Q(visit__doctor=request.user) | Q(owner=request.user))
    if request.method == "POST":
        values = clean(RiskForm, request.data)
        visit = get_object_or_404(visit_scope, pk=values.pop("visit"))
        assignee = RoleAssignment.objects.filter(
            facility=facility, user_id=values.pop("owner"), user__is_active=True, role__in=[Role.DOCTOR, Role.REVIEWER],
        ).first()
        if not assignee:
            raise ValidationError({"owner": "Choose a clinician assigned to this facility."})
        row = CareReview.objects.create(visit=visit, owner=assignee.user, assigned_by=request.user, **values)
        event(request, facility, "care_review.created", row)
    return Response([{"id": row.pk, "patient": row.visit.patient.name, "visit": row.visit_id, "risk": row.get_risk_display(),
                      "reason": row.reason, "owner": row.owner.get_username(), "reviewed_at": row.reviewed_at}
                     for row in rows.order_by("-pk")[:100]])


@never_cache
@api_view(["POST"])
@transaction.atomic
def finish_review(request, organization_id, facility_id, review_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.DOCTOR, Role.REVIEWER})
    rows = CareReview.objects.filter(visit__patient__facility=facility)
    if Role.REVIEWER not in roles:
        rows = rows.filter(owner=request.user)
    row = get_object_or_404(rows.select_for_update(of=("self",)), pk=review_id)
    if not row.reviewed_at:
        row.reviewed_at = timezone.now()
        row.save(update_fields=["reviewed_at"])
        event(request, facility, "care_review.completed", row)
    return Response({"id": row.pk})
