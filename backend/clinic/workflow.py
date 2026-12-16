from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope, grant_role
from .automation_queue import cancel_pending, schedule
from .smart_opd import assign_token, token_label
from .smart_prescriptions import prescription_review, release
from .models import AuditEvent, Bill, Department, EncounterInvoice, Enquiry, Facility, FollowUp, Note, Patient, RoleAssignment, Visit, WorkflowRule

Role = RoleAssignment.Role
S = Visit.Status
Trigger = WorkflowRule.Trigger


def clean(form, data):
    serializer = form(data=data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def event(request, facility, action, record):
    AuditEvent.objects.create(facility=facility, actor=request.user, action=action, subject_id=record.pk)


def conflict(message):
    return Response({"detail": message}, status=409)


class PatientForm(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "name", "birth_date", "phone"]

    def validate_birth_date(self, value):
        if value > timezone.localdate():
            raise ValidationError("Enter a date of birth in the past or today.")
        return value


class StaffForm(serializers.Serializer):
    username = serializers.RegexField(r"^[\w.@+-]+$", max_length=150)
    password = serializers.CharField(max_length=1024, trim_whitespace=False)
    role = serializers.ChoiceField(choices=Role.choices)


class DepartmentForm(serializers.Serializer):
    name = serializers.CharField(max_length=150)


class BookingForm(serializers.Serializer):
    patient = serializers.IntegerField(min_value=1)
    department = serializers.IntegerField(min_value=1)
    doctor = serializers.IntegerField(min_value=1)
    scheduled_at = serializers.DateTimeField()
    enquiry = serializers.IntegerField(min_value=1, required=False)
    followup = serializers.IntegerField(min_value=1, required=False)
    walk_in = serializers.BooleanField(default=False)


class VisitChange(serializers.Serializer):
    action = serializers.ChoiceField(choices=["reschedule", "cancel", "check-in", "start", "no-show"])
    scheduled_at = serializers.DateTimeField(required=False)


class NoteForm(serializers.Serializer):
    text = serializers.CharField(max_length=20000)
    version = serializers.IntegerField(min_value=0)
    diagnosis = serializers.CharField(max_length=500, allow_blank=True, required=False)
    follow_up_requested = serializers.BooleanField(required=False)
    follow_up_on = serializers.DateField(required=False, allow_null=True)


class SignForm(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)
    prescription_review = serializers.CharField(max_length=64, allow_blank=True, required=False)


class Item(serializers.Serializer):
    description = serializers.CharField(max_length=150)
    amount = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=Decimal("0.01"))


class BillForm(serializers.Serializer):
    items = Item(many=True, min_length=1, max_length=20)


def doctor_name(user, assignments):
    for assignment in assignments:
        profile = getattr(assignment, "doctorprofile", None)
        if profile and profile.display_name:
            return profile.display_name
    return user.get_full_name() or user.get_username()


def visit_data(visit):
    return {
        "id": visit.pk, "patient": visit.patient.name, "patient_id": visit.patient_id,
        "department": visit.department.name, "doctor": doctor_name(visit.doctor, getattr(visit.doctor, "doctor_assignments", [])),
        "doctor_username": visit.doctor.get_username(),
        "scheduled_at": visit.scheduled_at, "status": visit.status, "checked_in_at": visit.checked_in_at,
        "walk_in": visit.walk_in, "token": token_label(visit.opd_token) if hasattr(visit, "opd_token") else None, "note_version": getattr(getattr(visit, "note", None), "version", None),
    }


def note_data(note, visit):
    items, review = prescription_review(visit)
    return {
        "text": note.text if note else "", "version": note.version if note else 0,
        "signed_at": note.signed_at if note else None, "diagnosis": note.diagnosis if note else "",
        "follow_up_requested": bool(note and note.follow_up_requested),
        "follow_up_on": note.follow_up_on if note else None,
        "prescriptions": items, "prescription_review": review,
    }


def bill_data(bill):
    return {"number": f"B-{bill.pk:06}", "receipt": f"R-{bill.pk:06}", "items": bill.items,
            "total": str(bill.total), "issued_at": bill.issued_at, "patient": bill.visit.patient.name}


def visits_at(facility):
    profiles = RoleAssignment.objects.filter(facility=facility, role=Role.DOCTOR).select_related("doctorprofile")
    return Visit.objects.filter(patient__facility=facility).select_related(
        "patient", "department", "doctor", "note", "opd_token__session",
    ).prefetch_related(Prefetch("doctor__roleassignment_set", queryset=profiles, to_attr="doctor_assignments"))


@never_cache
@api_view(["POST"])
@transaction.atomic
def staff(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    data = clean(StaffForm, request.data)
    users = get_user_model()
    try:
        validate_password(data["password"], users(username=data["username"]))
        with transaction.atomic():
            user = users.objects.create_user(username=data["username"], password=data["password"])
    except PasswordError as error:
        raise ValidationError({"password": error.messages}) from error
    except IntegrityError:
        return conflict("Choose an unused username.")
    grant_role(user=user, facility=facility, role=data["role"], actor=request.user)
    return Response({"id": user.pk, "username": user.get_username()}, status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def department(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    data = clean(DepartmentForm, request.data)
    record, created = Department.objects.get_or_create(facility=facility, **data)
    if created:
        event(request, facility, "department.created", record)
    return Response({"id": record.pk, "name": record.name}, status=201 if created else 200)


@never_cache
@api_view(["POST"])
@transaction.atomic
def patient(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    record = Patient.objects.create(facility=facility, **clean(PatientForm, request.data))
    event(request, facility, "patient.registered", record)
    return Response(PatientForm(record).data, status=201)


class SearchForm(serializers.Serializer):
    query = serializers.CharField(max_length=150)


def patient_matches(query):
    match = Q(name__icontains=query) | Q(phone__icontains=query)
    number = query.upper().removeprefix("P-")
    if number.isascii() and number.isdigit() and len(number) <= 18:
        match |= Q(pk=int(number))
    return match


@never_cache
@api_view(["POST"])
def search(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    query = clean(SearchForm, request.data)["query"]
    records = Patient.objects.filter(patient_matches(query), facility=facility).order_by("name", "pk")[:30]
    return Response(PatientForm(records, many=True).data)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def appointments(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id,
                                     allowed_roles={Role.RECEPTION, Role.DOCTOR, Role.REVIEWER, Role.BILLING})
    if request.method == "POST":
        if Role.RECEPTION not in roles:
            raise PermissionDenied()
        data = clean(BookingForm, request.data)
        Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
        record = get_object_or_404(Patient, pk=data["patient"], facility=facility)
        enquiry = None
        followup = None
        if "followup" in data:
            followup = get_object_or_404(FollowUp.objects.select_for_update(), pk=data["followup"], patient=record)
            if followup.completed_at or data["walk_in"]:
                return conflict("This follow-up cannot be booked.")
        if "enquiry" in data:
            enquiry = get_object_or_404(Enquiry.objects.select_for_update(), pk=data["enquiry"], facility=facility)
            if enquiry.appointment_id:
                prior = visits_at(facility).get(pk=enquiry.appointment_id)
                if (prior.patient_id, prior.department_id, prior.doctor_id, prior.scheduled_at, prior.walk_in) == (
                    record.pk, data["department"], data["doctor"], data["scheduled_at"], data["walk_in"],
                ):
                    return Response(visit_data(prior))
                return conflict("This enquiry already has an appointment.")
            if enquiry.completed_at or enquiry.patient_id not in (None, record.pk):
                return conflict("This enquiry cannot be booked for the selected patient.")
        unit = get_object_or_404(Department, pk=data["department"], facility=facility)
        clinician = get_object_or_404(RoleAssignment, user_id=data["doctor"], user__is_active=True,
                                      facility=facility, role=Role.DOCTOR).user
        from .availability import allowed
        if not data["walk_in"] and not allowed(facility, clinician.pk, unit.pk, data["scheduled_at"]):
            return conflict("Outside available OPD slots. Check the doctor schedule.")
        slot = visits_at(facility).filter(scheduled_at=data["scheduled_at"], doctor=clinician).exclude(
            status__in=[S.CANCELLED, S.NO_SHOW],
        )
        if slot.exists():
            return conflict("That doctor already has a booking at this time.")
        visit = Visit.objects.create(
            patient=record, department=unit, doctor=clinician, scheduled_at=data["scheduled_at"],
            walk_in=data["walk_in"], status=S.WAITING if data["walk_in"] else S.BOOKED,
            checked_in_at=timezone.now() if data["walk_in"] else None,
        )
        event(request, facility, "appointment.walk_in" if visit.walk_in else "appointment.booked", visit)
        assign_token(visit, confirm=not visit.walk_in)
        if not visit.walk_in:
            schedule(facility, visit, Trigger.CONFIRMATION, Trigger.REMINDER)
        if followup:
            followup.completed_at, followup.outcome = timezone.now(), "Follow-up appointment booked."
            followup.save(update_fields=["completed_at", "outcome"])
            event(request, facility, "followup.booked", followup)
        if enquiry:
            origin = getattr(getattr(enquiry, "portalrequest", None), "origin_visit", None)
            if origin and origin.patient_id == record.pk:
                changed = FollowUp.objects.filter(visit=origin, completed_at__isnull=True).update(
                    completed_at=timezone.now(), outcome="Follow-up appointment booked.",
                )
                if changed:
                    event(request, facility, "followup.booked", origin.reminder_followup)
            enquiry.patient = record
            enquiry.appointment = visit
            enquiry.completed_at = timezone.now()
            enquiry.outcome = "Appointment booked."
            enquiry.save(update_fields=["patient", "appointment", "completed_at", "outcome"])
            event(request, facility, "enquiry.converted", enquiry)
        return Response(visit_data(visit), status=201)
    allowed = Q()
    if Role.RECEPTION not in roles:
        allowed = Q(pk__in=[])
        if Role.DOCTOR in roles:
            allowed |= Q(doctor=request.user, status__in=[S.WAITING, S.CONSULTATION, S.COMPLETE])
        if Role.REVIEWER in roles:
            allowed |= Q(note__isnull=False)
        if Role.BILLING in roles:
            allowed |= Q(note__signed_at__isnull=False)
    visits = visits_at(facility).filter(allowed)
    if "visit" in request.query_params:
        visits = visits.filter(pk=serializers.IntegerField(min_value=1).run_validation(request.query_params["visit"]))
    elif "from" in request.query_params:
        days = serializers.ChoiceField(choices=["1", "7"]).run_validation(request.query_params.get("days", "7"))
        first_day = serializers.DateField(input_formats=["%Y-%m-%d"]).run_validation(request.query_params["from"])
        if first_day.year > 9998:
            raise ValidationError({"from": "Select an earlier date."})
        zone = ZoneInfo("Asia/Kolkata")
        start = datetime.combine(first_day, time.min, zone)
        end = start + timedelta(days=int(days))
        visits = visits.filter(scheduled_at__gte=start, scheduled_at__lt=end).order_by("scheduled_at", "pk")
    else:
        visits = visits.order_by("-pk")[:100]
    return Response([visit_data(visit) for visit in visits])


@never_cache
@api_view(["GET"])
def doctors(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    rows = RoleAssignment.objects.filter(facility=facility, role=Role.DOCTOR, user__is_active=True)
    return Response(list(rows.order_by("user__username").values("user_id", "user__username", "doctorprofile__display_name")))



@never_cache
@api_view(["POST"])
@transaction.atomic
def change_visit(request, organization_id, facility_id, visit_id):
    data = clean(VisitChange, request.data)
    action = data["action"]
    role = Role.DOCTOR if action == "start" else Role.RECEPTION
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={role})
    Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    if action == "start":
        if visit.doctor_id != request.user.pk:
            raise PermissionDenied()
        if visit.status == S.CONSULTATION:
            return Response(visit_data(visit))
        if visit.status != S.WAITING:
            return conflict("Only waiting visits can be started.")
        token = assign_token(visit)
        if token.skipped_at or token.session.tokens.exclude(pk=token.pk).filter(
            Q(visit__status=S.CONSULTATION) | Q(visit__status=S.WAITING, called_at__isnull=False),
        ).exists():
            return conflict("Finish the current token or recall this patient before starting.")
        token.started_at = timezone.now()
        token.save(update_fields=["started_at"])
        visit.status = S.CONSULTATION
    else:
        if action == "check-in" and visit.checked_in_at:
            return Response(visit_data(visit))
        if visit.status != S.BOOKED:
            return conflict("Only booked visits can be changed.")
        if action == "check-in":
            visit.status, visit.checked_in_at = S.WAITING, timezone.now()
        elif action == "cancel":
            visit.status = S.CANCELLED
        elif action == "no-show":
            if visit.scheduled_at > timezone.now():
                return conflict("Mark a no-show after the scheduled time.")
            visit.status = S.NO_SHOW
        elif "scheduled_at" in data:
            from .availability import allowed
            if not allowed(facility, visit.doctor_id, visit.department_id, data["scheduled_at"], visit.pk):
                return conflict("Outside available OPD slots. Check the doctor schedule.")
            if visits_at(facility).filter(doctor=visit.doctor, scheduled_at=data["scheduled_at"]).exclude(
                Q(pk=visit.pk) | Q(status__in=[S.CANCELLED, S.NO_SHOW]),
            ).exists():
                return conflict("That doctor already has a booking at this time.")
            visit.scheduled_at = data["scheduled_at"]
        else:
            raise ValidationError({"scheduled_at": "Select a new time."})
    visit.save(update_fields=["status", "checked_in_at", "scheduled_at"])
    if action in {"check-in", "reschedule"}:
        assign_token(visit, confirm=action == "reschedule")
    if action in {"cancel", "check-in", "no-show"}:
        cancel_pending(visit, Trigger.CONFIRMATION, Trigger.REMINDER)
    if action == "no-show":
        schedule(facility, visit, Trigger.NO_SHOW)
    if action == "reschedule":
        schedule(facility, visit, Trigger.REMINDER)
    event(request, facility, {"check-in": "appointment.checked_in", "start": "encounter.started",
                             "cancel": "appointment.cancelled", "no-show": "appointment.no_show", "reschedule": "appointment.rescheduled"}[action], visit)
    return Response(visit_data(visit))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def notes(request, organization_id, facility_id, visit_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id,
                                     allowed_roles={Role.DOCTOR, Role.REVIEWER})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    attending = Role.DOCTOR in roles and visit.doctor_id == request.user.pk
    if (request.method == "POST" or Role.REVIEWER not in roles) and not attending:
        raise PermissionDenied()
    note = getattr(visit, "note", None)
    if request.method == "GET":
        return Response(note_data(note, visit))
    data = clean(NoteForm, request.data)
    if visit.status != S.CONSULTATION or (note and note.signed_at):
        return conflict("Start the encounter before saving a draft. Signed notes are locked.")
    if data["version"] != (note.version if note else 0):
        return conflict("The draft changed. Reopen the visit before editing again.")
    note = note or Note(visit=visit, version=0)
    for field in ("text", "diagnosis", "follow_up_requested", "follow_up_on"):
        if field in data:
            setattr(note, field, data[field])
    if note.follow_up_on:
        note.follow_up_requested = True
    note.version += 1
    note.save()
    event(request, facility, "note.draft_saved", visit)
    return Response(note_data(note, visit))


@never_cache
@api_view(["POST"])
@transaction.atomic
def sign(request, organization_id, facility_id, visit_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.REVIEWER})
    Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    if request.user.pk == visit.doctor_id:
        raise PermissionDenied("A different authorized clinician must sign this note.")
    data = clean(SignForm, request.data)
    note = getattr(visit, "note", None)
    if not note or note.signed_at or note.version != data["version"] or visit.status != S.CONSULTATION:
        return conflict("The draft is signed, missing or changed. Reopen the visit.")
    items, review = prescription_review(visit)
    if items and data.get("prescription_review") != review:
        return conflict("Review the current draft prescription before signing.")
    today = timezone.localdate(timezone=ZoneInfo("Asia/Kolkata"))
    if note.follow_up_on and note.follow_up_on < today:
        return conflict("The recommended follow-up date has passed. Ask the clinician to update the draft.")
    note.signed_by, note.signed_at = request.user, timezone.now()
    note.save(update_fields=["signed_by", "signed_at"])
    visit.status = S.COMPLETE
    visit.save(update_fields=["status"])
    follow_up = None
    if note.follow_up_requested:
        follow_up = FollowUp.objects.create(
            visit=visit, patient=visit.patient, assignee=visit.doctor,
            due_date=note.follow_up_on or today + timedelta(days=settings.CAREOS_FOLLOWUP_DAYS),
            reason="Clinician recommended follow-up",
        )
        event(request, facility, "followup.created", follow_up)
    release(visit, items, note, follow_up)
    schedule(facility, visit, Trigger.POST_VISIT)
    event(request, facility, "note.signed", visit)
    return Response(note_data(note, visit))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def billing(request, organization_id, facility_id, visit_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    bill = Bill.objects.filter(visit=visit).first()
    has_invoice = EncounterInvoice.objects.filter(visit=visit, admission__isnull=True).exists()
    if request.method == "GET":
        return Response({"bill": bill_data(bill) if bill else None, "has_invoice": has_invoice})
    if has_invoice:
        return conflict("Open the existing OPD invoice in Billing.")
    note = getattr(visit, "note", None)
    if not note or not note.signed_at:
        return conflict("The clinician must sign the note before billing.")
    data = clean(BillForm, request.data)["items"]
    items = [{"description": item["description"], "amount": str(item["amount"])} for item in data]
    if bill:
        return Response(bill_data(bill)) if bill.items == items else conflict("A bill already exists. Reopen the receipt.")
    bill = Bill.objects.create(visit=visit, items=items, total=sum(item["amount"] for item in data))
    event(request, facility, "bill.issued", bill)
    event(request, facility, "receipt.issued", bill)
    return Response(bill_data(bill), status=201)


@never_cache
@api_view(["GET"])
def dashboard(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    can_queue = not roles.isdisjoint({Role.RECEPTION, Role.DOCTOR, Role.REVIEWER})
    rows = visits_at(facility)
    if Role.DOCTOR in roles and roles.isdisjoint({Role.RECEPTION, Role.REVIEWER}):
        rows = rows.filter(doctor=request.user)
    active = rows.filter(status__in=[S.WAITING, S.CONSULTATION]).order_by("checked_in_at", "pk")
    clinic_time = ZoneInfo("Asia/Kolkata")
    today = timezone.localdate(timezone=clinic_time)
    counts = {}
    if Role.RECEPTION in roles:
        rows = rows.annotate(local_date=TruncDate("scheduled_at", tzinfo=clinic_time))
        counts["appointments"] = Count("pk", filter=Q(local_date=today) & ~Q(status=S.CANCELLED))
    if can_queue:
        counts["waiting"] = Count("pk", filter=Q(status=S.WAITING))
        counts["consultation"] = Count("pk", filter=Q(status=S.CONSULTATION))
    if can_queue or Role.BILLING in roles:
        counts["signed"] = Count("pk", filter=Q(status=S.COMPLETE))
    totals = rows.aggregate(**counts) if counts else {}
    return Response({
        "appointments": totals.get("appointments"),
        "waiting": totals.get("waiting"),
        "consultation": totals.get("consultation"),
        "signed": totals.get("signed"),
        "queue": [visit_data(v) for v in active[:30]] if can_queue else None,
    })
