from decimal import Decimal
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope, grant_role
from .models import AuditEvent, Bill, Department, Note, Patient, RoleAssignment, Visit

Role = RoleAssignment.Role
S = Visit.Status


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


class VisitChange(serializers.Serializer):
    action = serializers.ChoiceField(choices=["reschedule", "cancel", "check-in", "start"])
    scheduled_at = serializers.DateTimeField(required=False)


class NoteForm(serializers.Serializer):
    text = serializers.CharField(max_length=20000)
    version = serializers.IntegerField(min_value=0)


class SignForm(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)


class Item(serializers.Serializer):
    description = serializers.CharField(max_length=150)
    amount = serializers.DecimalField(max_digits=9, decimal_places=2, min_value=Decimal("0.01"))


class BillForm(serializers.Serializer):
    items = Item(many=True, min_length=1, max_length=20)


def visit_data(visit):
    return {
        "id": visit.pk, "patient": visit.patient.name, "patient_id": visit.patient_id,
        "department": visit.department.name, "doctor": visit.doctor.get_username(),
        "scheduled_at": visit.scheduled_at, "status": visit.status, "checked_in_at": visit.checked_in_at,
        "note_version": getattr(getattr(visit, "note", None), "version", None),
    }


def note_data(note):
    return {"text": note.text, "version": note.version, "signed_at": note.signed_at} if note else {
        "text": "", "version": 0, "signed_at": None,
    }


def bill_data(bill):
    return {"number": f"B-{bill.pk:06}", "receipt": f"R-{bill.pk:06}", "items": bill.items,
            "total": str(bill.total), "issued_at": bill.issued_at, "patient": bill.visit.patient.name}


def visits_at(facility):
    return Visit.objects.filter(patient__facility=facility).select_related("patient", "department", "doctor", "note")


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


@never_cache
@api_view(["POST"])
def search(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    query = clean(SearchForm, request.data)["query"]
    match = Q(name__icontains=query) | Q(phone__icontains=query)
    number = query.upper().removeprefix("P-")
    if number.isascii() and number.isdigit() and len(number) <= 18:
        match |= Q(pk=int(number))
    records = Patient.objects.filter(match, facility=facility).order_by("name", "pk")[:30]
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
        record = get_object_or_404(Patient, pk=data["patient"], facility=facility)
        unit = get_object_or_404(Department, pk=data["department"], facility=facility)
        clinician = get_object_or_404(RoleAssignment, user_id=data["doctor"], user__is_active=True,
                                      facility=facility, role=Role.DOCTOR).user
        visit = Visit.objects.create(patient=record, department=unit, doctor=clinician, scheduled_at=data["scheduled_at"])
        event(request, facility, "appointment.booked", visit)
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
    return Response([visit_data(v) for v in visits_at(facility).filter(allowed).order_by("-pk")[:100]])


@never_cache
@api_view(["GET"])
def doctors(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    return Response(list(RoleAssignment.objects.filter(facility=facility, role=Role.DOCTOR, user__is_active=True)
                         .order_by("user__username").values("user_id", "user__username")))


@never_cache
@api_view(["POST"])
@transaction.atomic
def change_visit(request, organization_id, facility_id, visit_id):
    data = clean(VisitChange, request.data)
    action = data["action"]
    role = Role.DOCTOR if action == "start" else Role.RECEPTION
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={role})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    if action == "start":
        if visit.doctor_id != request.user.pk:
            raise PermissionDenied()
        if visit.status == S.CONSULTATION:
            return Response(visit_data(visit))
        if visit.status != S.WAITING:
            return conflict("Only waiting visits can be started.")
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
        elif "scheduled_at" in data:
            visit.scheduled_at = data["scheduled_at"]
        else:
            raise ValidationError({"scheduled_at": "Select a new time."})
    visit.save(update_fields=["status", "checked_in_at", "scheduled_at"])
    event(request, facility, {"check-in": "appointment.checked_in", "start": "encounter.started",
                             "cancel": "appointment.cancelled", "reschedule": "appointment.rescheduled"}[action], visit)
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
        return Response(note_data(note))
    data = clean(NoteForm, request.data)
    if visit.status != S.CONSULTATION or (note and note.signed_at):
        return conflict("Start the encounter before saving a draft. Signed notes are locked.")
    if data["version"] != (note.version if note else 0):
        return conflict("The draft changed. Reopen the visit before editing again.")
    if note:
        note.text, note.version = data["text"], note.version + 1
        note.save(update_fields=["text", "version"])
    else:
        note = Note.objects.create(visit=visit, text=data["text"])
    event(request, facility, "note.draft_saved", visit)
    return Response(note_data(note))


@never_cache
@api_view(["POST"])
@transaction.atomic
def sign(request, organization_id, facility_id, visit_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.REVIEWER})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    if request.user.pk == visit.doctor_id:
        raise PermissionDenied("A different authorized clinician must sign this note.")
    data = clean(SignForm, request.data)
    note = getattr(visit, "note", None)
    if not note or note.signed_at or note.version != data["version"] or visit.status != S.CONSULTATION:
        return conflict("The draft is signed, missing or changed. Reopen the visit.")
    note.signed_by, note.signed_at = request.user, timezone.now()
    note.save(update_fields=["signed_by", "signed_at"])
    visit.status = S.COMPLETE
    visit.save(update_fields=["status"])
    event(request, facility, "note.signed", visit)
    return Response(note_data(note))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def billing(request, organization_id, facility_id, visit_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.BILLING})
    visit = get_object_or_404(visits_at(facility).select_for_update(of=("self",)), pk=visit_id)
    bill = Bill.objects.filter(visit=visit).first()
    if request.method == "GET":
        return Response({"bill": bill_data(bill) if bill else None})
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
