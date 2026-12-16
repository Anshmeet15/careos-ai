"""Patient-owned chart and staff publication boundaries."""
import hashlib
import secrets
import uuid
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as PasswordError
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404 as one
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers as s
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .access import facility_scope
from .automation_queue import cancel_pending, schedule
from .availability import IST, allowed, HoursForm, lock_doctor, openings
from .finance import present
from .laboratory import open_report, report_text
from .models import (Admission, ArchiveIntake, AuditEvent, Bill, ChartEntry, ChartRevision, ClinicHours, Department,
                     EncounterInvoice, Enquiry, Facility, FollowUp, LabOrder, Patient, PatientPortalAccount,
                     PatientConsent, PortalAccess, PortalBooking, PortalRequest, Prescription, ReleasedPrescription, RoleAssignment, TheatreBooking, Visit, WorkflowRule)
from .private_upload import download as private_file, evidence_bytes
from .patient_portal import account_for, active_doctors, contacts, PatientLoginThrottle, queue_status
from .smart_opd import assign_token
from .smart_notifications import phone_number
from .workflow import bill_data, clean, conflict, doctor_name, event

R = RoleAssignment.Role
T = WorkflowRule.Trigger


def digest(code):
    return salted_hmac("portal-invitation", code, algorithm="sha256").hexdigest()


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def access(request, organization_id, facility_id, patient_id):
    f, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={R.RECEPTION})
    patient = one(Patient.objects.select_for_update(), pk=patient_id, facility=f)
    account = PatientPortalAccount.objects.filter(patient=patient).first()
    state = PortalAccess.objects.filter(account=account).first()
    if request.method == "GET":
        status = "Not enabled"
        if account:
            status = ("Active" if account.user.is_active else "Disabled") if state else "Verification required"
        if state and state.digest:
            status = "Invited" if state.expires > timezone.now() else "Expired"
        return Response(dict(status=status, username=account.user.username if account else "",
                             correction=bool(state and state.correction), manage=R.ADMIN in roles))
    if R.ADMIN not in roles or request.data.get("verified") is not True:
        raise PermissionDenied()
    action = s.ChoiceField(["invite", "disable", "resolved"]).run_validation(request.data.get("action"))
    if action == "resolved" and not state:
        raise Http404
    if not account:
        if action != "invite":
            raise Http404
        user = get_user_model().objects.create_user(username=f"P-{patient.pk}-{secrets.token_hex(4)}", is_active=False)
        account = PatientPortalAccount.objects.create(patient=patient, user=user)
    user = account.user
    if user.is_staff or user.is_superuser or RoleAssignment.objects.filter(user=user).exists():
        raise PermissionDenied()
    state, _ = PortalAccess.objects.select_for_update().get_or_create(account=account)
    data = {"username": user.username}
    if action == "resolved":
        state.correction = False
    else:
        user.set_unusable_password()
        user.is_active = False
        user.save(update_fields=["password", "is_active"])
        account.demo_otp = False
        account.save(update_fields=["demo_otp"])
        state.digest, state.expires = "", None
        if action == "invite":
            data["code"] = secrets.token_urlsafe(32)
            state.digest = digest(data["code"])
            state.expires = timezone.now() + timedelta(minutes=30)
    state.save()
    event(request, f, "portal." + action, account)
    return Response(data)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([PatientLoginThrottle])
@csrf_protect
@transaction.atomic
def activate(request):
    code = s.CharField(max_length=100).run_validation(request.data.get("code"))
    state = PortalAccess.objects.select_for_update().filter(digest=digest(code), expires__gt=timezone.now()).first()
    if not state or state.account.user.username != request.data.get("username"):
        return conflict("Activation unavailable. Contact reception for a new invitation.")
    user = state.account.user
    password = s.CharField(max_length=256, trim_whitespace=False).run_validation(request.data.get("password"))
    try:
        validate_password(password, user)
    except PasswordError as exc:
        raise ValidationError({"password": exc.messages})
    user.set_password(password)
    user.is_active = True
    user.save(update_fields=["password", "is_active"])
    state.digest, state.expires = "", None
    state.save()
    AuditEvent.objects.create(actor=user, facility=state.account.patient.facility,
                              action="portal.activated", subject_id=state.account_id)
    return Response({"activated": True})


def owner(request):
    account = account_for(request)
    if not PortalAccess.objects.filter(account=account, digest="").exists():
        raise PermissionDenied("Contact reception to verify your identity and activate access.")
    return account.patient


def directory(f, staff=False):
    for a in active_doctors(f).select_related("user", "doctorprofile", "clinichours__department"):
        rule = getattr(a, "clinichours", None)
        profile = getattr(a, "doctorprofile", None)
        data = dict(id=a.user_id, name=doctor_name(a.user, [a]), specialty=getattr(profile, "specialty", ""),
                    slots=[], weekly=[], location="", unit="")
        if rule:
            data.update(weekly=rule.weekly, location=rule.location, unit=rule.department.name,
                        department=rule.department_id, minutes=rule.minutes, staff_only=rule.staff_only)
            if staff:
                data.update(exceptions=rule.exceptions, conflicts=openings(rule, conflicts=True))
            elif not rule.staff_only:
                data["slots"] = openings(rule)
        yield data


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def hours(request, organization_id, facility_id):
    f, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={R.ADMIN, R.RECEPTION})
    if request.method == "POST":
        if R.ADMIN not in roles:
            raise PermissionDenied()
        data = clean(HoursForm, request.data)
        Facility.objects.select_for_update(no_key=True).get(pk=f.pk)
        a = one(active_doctors(f), user_id=s.IntegerField().run_validation(request.data.get("doctor")))
        lock_doctor(a.user_id)
        data["department"] = one(Department, pk=data["department"], facility=f)
        rule, _ = ClinicHours.objects.update_or_create(assignment=a, defaults=data)
        event(request, f, "opd.hours_changed", rule)
    return Response(list(directory(f, True)))


class Booking(s.Serializer):
    key = s.UUIDField()
    action = s.ChoiceField(["book", "cancel", "reschedule"])
    visit = s.IntegerField(required=False)
    origin = s.IntegerField(required=False)
    doctor = s.IntegerField(required=False)
    scheduled_at = s.DateTimeField(required=False)


@never_cache
@api_view(["POST"])
@transaction.atomic
def booking(request):
    p = owner(request)
    f = Facility.objects.select_for_update(no_key=True).get(pk=p.facility_id)
    data = clean(Booking, request.data)
    action = data["action"]
    previous = PortalBooking.objects.filter(key=data["key"]).first()
    if previous:
        if (previous.visit.patient_id != p.pk or previous.action != action
                or (action != "book" and previous.visit_id != data.get("visit"))
                or (action != "cancel" and previous.scheduled_at != data.get("scheduled_at"))
                or (action == "book" and previous.visit.doctor_id != data.get("doctor"))
                or previous.origin_visit_id != data.get("origin")):
            return conflict("Invalid retry.")
        return Response({"id": previous.visit_id})
    visit = origin = None
    if action != "book":
        visit = one(Visit.objects.select_for_update(), patient=p, pk=data.get("visit"))
        if visit.status != "booked" or visit.scheduled_at <= timezone.now():
            return conflict("This visit can no longer be changed online.")
    if action == "cancel":
        visit.status = "cancelled"
        visit.save(update_fields=["status"])
        cancel_pending(visit, T.REMINDER, T.CONFIRMATION)
    else:
        uid = visit.doctor_id if visit else data.get("doctor")
        a = one(active_doctors(f), user_id=uid)
        rule = one(ClinicHours, assignment=a)
        at = data.get("scheduled_at")
        if data.get("origin"):
            origin = one(Visit, patient=p, pk=data["origin"], doctor_id=uid)
        dept = visit.department_id if visit else rule.department_id
        if not at or not allowed(f, uid, dept, at, visit.pk if visit else None, patient=True):
            return conflict("Slot unavailable. Choose another time.")
        if visit:
            cancel_pending(visit, T.REMINDER, T.CONFIRMATION)
            visit.scheduled_at = at
            visit.save(update_fields=["scheduled_at"])
        else:
            visit = Visit.objects.create(patient=p, doctor_id=uid, department_id=dept, scheduled_at=at)
        assign_token(visit, confirm=True)
        schedule(f, visit, T.CONFIRMATION, T.REMINDER)
    PortalBooking.objects.create(visit=visit, origin_visit=origin, scheduled_at=visit.scheduled_at,
                                 key=data["key"], action=action)
    event(request, f, "portal." + action, visit)
    return Response({"id": visit.pk})


class EntryForm(s.Serializer):
    id = s.IntegerField(required=False)
    theatre = s.IntegerField(required=False)
    followup = s.IntegerField(required=False)
    kind = s.ChoiceField(["Summary", "Follow-up", "Procedure", "Team", "Inpatient", "Discharge medicine",
                          "Discharge summary", "Archive"])
    title = s.CharField(max_length=150)
    instructions = s.CharField(max_length=4000, allow_blank=True)
    status = s.CharField(max_length=24)
    day = s.DateField()
    clinician = s.IntegerField(required=False)
    published = s.BooleanField(required=True)
    strength = s.CharField(max_length=100, required=False, allow_blank=True)
    dose = s.CharField(max_length=100, required=False, allow_blank=True)
    route = s.CharField(max_length=100, required=False, allow_blank=True)
    frequency = s.CharField(max_length=100, required=False, allow_blank=True)
    end = s.DateField(required=False)
    file = s.FileField(required=False)
    updated = s.DateTimeField(required=False)


def entry_data(row):
    status = "Completed" if row.followup and row.followup.completed_at else row.status
    day = row.day
    if row.theatre_id and status != "Completed":
        day = row.theatre.starts_at.astimezone(IST).date()
        status = {"booked": "Scheduled", "cancelled": "Cancelled", "postponed": "Postponed"}[row.theatre.status]
    return dict(id=row.pk, visit=row.visit_id, kind=row.kind, title=row.title, day=day,
                instructions=row.instructions, status=status,
                clinician=row.clinician.user_id if row.clinician else None, published=row.published,
                updated=row.updated, file=bool(row.archive), regimen=row.regimen)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def publish(request, organization_id, facility_id, visit_id):
    f, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={R.DOCTOR})
    v = one(Visit.objects.select_for_update(), pk=visit_id, patient__facility=f, doctor=request.user,
            status__in=["consultation", "complete"])
    rows = ChartEntry.objects.filter(visit=v)
    if request.method == "POST":
        data = clean(EntryForm, request.data)
        pk = data.pop("id", None)
        row = one(rows, pk=pk) if pk else ChartEntry(visit=v)
        kind = data["kind"]
        if pk and (row.kind != kind or row.updated != data.pop("updated", None)):
            return conflict("Entry changed. Refresh before editing.")
        theatre_id = data.pop("theatre", None)
        follow_id = data.pop("followup", None)
        if theatre_id:
            if pk or kind != "Procedure":
                raise ValidationError("Link a theatre booking to a new procedure.")
            row.theatre = one(TheatreBooking.objects.select_for_update(), visit=v, theatre__facility=f, pk=theatre_id)
            if ChartEntry.objects.filter(theatre=row.theatre).exists():
                return conflict("This theatre booking is already linked.")
        if row.theatre_id:
            data["day"] = row.theatre.starts_at.astimezone(IST).date()
            data["clinician"] = row.theatre.surgeon_id
            if row.theatre.status != "booked" and data["status"] == "Completed":
                return conflict("This theatre booking is not active.")
        if follow_id:
            if pk or kind != "Follow-up":
                raise ValidationError("Link a follow-up to a new entry.")
            row.followup = one(FollowUp.objects.select_for_update(), pk=follow_id, patient=v.patient,
                               assignee=request.user, completed_at=None)
            if ChartEntry.objects.filter(followup=row.followup).exists():
                return conflict("This follow-up is already linked.")
        if kind in ("Inpatient", "Discharge medicine", "Discharge summary") and not Admission.objects.filter(
                visit=v, patient=v.patient).exists():
            return conflict("Link to an admission first.")
        if kind in ("Inpatient", "Discharge medicine"):
            if data.get("end") and data["end"] < data["day"]:
                raise ValidationError("End date precedes the start date.")
            row.regimen = {key: str(data.pop(key)) for key in ("strength", "dose", "route", "frequency", "end")
                           if data.get(key)}
        if kind in ("Inpatient", "Discharge medicine") and data["status"] not in (
                "Active", "Held", "Discontinued", "Completed"):
            raise ValidationError("Select a medicine order status.")
        if kind == "Procedure" and data["status"] not in ("Scheduled", "Completed", "Cancelled"):
            raise ValidationError("Select a procedure status.")
        if kind in ("Team", "Procedure") and not data.get("clinician"):
            raise ValidationError("Select an assigned clinician.")
        if data["published"] and kind in ("Summary", "Discharge summary") and not getattr(getattr(v, "note", None), "signed_at", None):
            return conflict("Sign the encounter note before releasing a summary.")
        uid = data.pop("clinician", None)
        row.clinician = one(active_doctors(f), user_id=uid) if uid else None
        upload = data.pop("file", None)
        if upload:
            if kind != "Archive" or pk or upload.size > 8*1024*1024 or upload.read(5) != b"%PDF-":
                raise ValidationError("Attach a PDF up to 8 MB to a new archive record.")
            upload.seek(0)
            row.checksum = hashlib.sha256(evidence_bytes(upload)[0]).hexdigest()
            if rows.filter(checksum=row.checksum).exists():
                return conflict("This file is already linked to this encounter.")
            upload.seek(0)
            row.archive.save(f"archive/{uuid.uuid4()}.pdf", upload, save=False)
        if kind == "Archive" and not row.archive:
            raise ValidationError("Attach the original PDF.")
        if kind == "Follow-up" and data["published"]:
            follow = row.followup or FollowUp(patient=v.patient, assignee=v.doctor)
            follow.due_date = data["day"]
            follow.save()
            row.followup = follow
            event(request, f, "followup.published", follow)
        action = "released" if data["published"] else ("withdrawn" if row.published else "draft")
        for field, value in data.items():
            setattr(row, field, value)
        row.save()
        snapshot = entry_data(row)
        ChartRevision.objects.create(entry=row, actor=request.user, snapshot={
            **snapshot, "day": str(row.day), "updated": row.updated.isoformat()})
        event(request, f, "chart." + kind.lower().replace(" ", "_") + "." + action, row)
    followups = FollowUp.objects.filter(patient=v.patient, assignee=request.user, completed_at=None, chartentry=None)
    theatre = TheatreBooking.objects.filter(visit=v, theatre__facility=f, chartentry=None)
    return Response(dict(followups=list(followups.values("id", "due_date")),
                         procedures=list(theatre.values("id", "procedure", "starts_at")),
                         entries=[entry_data(r) for r in rows.order_by("-day")],
                         doctors=[dict(id=a.user_id, name=doctor_name(a.user, [a])) for a in active_doctors(f)]))


@never_cache
@api_view(["GET"])
def download(request, kind, pk):
    p = owner(request)
    if kind == "archive":
        row = one(ChartEntry, pk=pk, visit__patient=p, kind="Archive", published=True)
        response = private_file(row.archive, "application/pdf")
    elif kind in ("report", "summary"):
        row = one(LabOrder, pk=pk, visit__patient=p, released_at__isnull=False)
        if kind == "report" and not row.report_file:
            raise Http404
        response = report_text(p, row) if kind == "summary" else open_report(row)
    else:
        raise Http404
    event(request, p.facility, "portal.download." + kind, row)
    return response


def stays(p):
    for row in Admission.objects.filter(patient=p, visit__patient=p, bed__facility=p.facility).select_related("bed"):
        logs = AuditEvent.objects.filter(facility=p.facility, subject_id=row.pk,
                                         action__in=["ipd.admitted", "ipd.transferred"]).order_by("created_at")
        beds = p.facility.bed_set.in_bulk([log.details["bed_id"] for log in logs if log.details.get("bed_id")])
        history = []
        for log in logs:
            bed = beds.get(log.details.get("bed_id"))
            if bed:
                history.append(dict(at=log.created_at, ward=bed.ward, room=bed.room, bed=bed.label))
        yield dict(visit=row.visit_id, admitted=row.admitted_at, discharged=row.discharged_at,
                   ward=row.bed.ward, room=row.bed.room, bed=row.bed.label, history=history)


@never_cache
@api_view(["GET", "POST"])
def chart(request):
    p = owner(request)
    f = p.facility
    state = PortalAccess.objects.get(account__patient=p)
    if request.method == "POST":
        field = s.ChoiceField(["correction", "reminders", "whatsapp"]).run_validation(request.data.get("field"))
        value = s.BooleanField().run_validation(request.data.get("value"))
        if field == "whatsapp":
            destination = phone_number(p.phone)
            if value and (not destination or not PatientConsent.objects.filter(
                patient=p, channel=PatientConsent.Channel.WHATSAPP, purpose=PatientConsent.Purpose.CARE, allowed=True,
            ).exists()):
                return conflict("Ask reception to verify your mobile number and record your WhatsApp consent.")
            state.whatsapp_phone = destination if value else ""
            state.save(update_fields=["whatsapp_phone"])
        else:
            setattr(state, field, value)
            state.save(update_fields=[field])
        event(request, f, "portal." + field, state)
        return Response({"saved": True})
    visits = Visit.objects.filter(patient=p, department__facility=f).select_related("department", "doctor")
    updates = AuditEvent.objects.filter(facility=f, subject_id__in=visits.values("pk"),
        action__in=["appointment.rescheduled", "portal.reschedule", "appointment.cancelled", "portal.cancel"]
        ).order_by("-created_at")
    changes = {}
    for update in updates:
        changes.setdefault(update.subject_id, update.created_at)
    appointments = []
    doctors = list(directory(f))
    affected = {pk for rule in ClinicHours.objects.filter(assignment__facility=f)
                for pk in openings(rule, conflicts=True)}
    for v in visits.order_by("-scheduled_at"):
        appointments.append(dict(id=v.pk, at=v.scheduled_at, doctor=v.doctor_id,
                                 name=v.doctor.get_full_name() or "Consultant unavailable",
                                 unit=v.department.name, changed=changes.get(v.pk), status=v.status, checked=v.checked_in_at, affected=v.pk in affected))
    labs = LabOrder.objects.filter(visit__patient=p, released_at__isnull=False).select_related("ordered_by")
    reports = [dict(id=r.pk, visit=r.visit_id, title=r.name, type=r.get_modality_display(),
                    at=r.released_at, result=r.result, file=bool(r.report_file),
                    doctor=r.ordered_by.get_full_name()) for r in labs.order_by("-released_at")]
    medicines = Prescription.objects.filter(visit__patient=p, medicine__facility=f, visit__note__signed_at__isnull=False)
    bills = [{**bill_data(b), "visit": b.visit_id} for b in Bill.objects.filter(visit__patient=p)]
    for invoice in EncounterInvoice.objects.filter(visit__patient=p, issued_at__isnull=False):
        data = present(invoice)
        for receipt in data["transactions"]:
            receipt.pop("reference")
        bills.append(data)
    entries = ChartEntry.objects.filter(visit__patient=p, published=True).select_related("clinician", "followup", "theatre")
    requests = PortalRequest.objects.filter(enquiry__facility=f, enquiry__patient=p).select_related("enquiry", "doctor")
    inbox = [dict(id=r.enquiry_id, doctor=r.doctor.user_id if r.doctor else None, message=r.message,
                  created=r.enquiry.created_at, closed=r.enquiry.completed_at, booked=bool(r.enquiry.appointment_id),
                  preferred=r.preferred_at)
             for r in requests.order_by("-pk")]
    event(request, f, "portal.chart_viewed", p)
    return Response(dict(requests=inbox, can_request=RoleAssignment.objects.filter(
                         facility=f, role=R.RECEPTION, user__is_active=True).exists(), patient=p.name, id=p.pk, phone=p.phone, branch=f.name, support=contacts(f),
                         reminders=state.reminders, correction=state.correction, asof=timezone.now(),
                         whatsapp=bool(state.whatsapp_phone and state.whatsapp_phone == phone_number(p.phone)),
                         doctors=doctors, visits=appointments, stays=list(stays(p)), bills=bills,
                         queue=queue_status(p), reports=reports,
                         entries=[entry_data(r) for r in entries.order_by("-day")],
                         prescriptions=list(ReleasedPrescription.objects.filter(visit__patient=p).order_by("-released_at")
                                            .values("visit_id", "released_at")),
                         followup_reminders=list(FollowUp.objects.filter(patient=p, visit__isnull=False, completed_at=None)
                                                 .order_by("due_date").values("id", "visit_id", "due_date")),
                         medicines=list(medicines.values("visit_id", "medicine__name", "quantity", "instructions"))))


class IntakeForm(s.Serializer):
    source = s.CharField(max_length=80)
    external_id = s.CharField(max_length=120)
    day = s.DateField()
    category = s.CharField(max_length=60)
    file = s.FileField()


class MatchForm(s.Serializer):
    intake = s.IntegerField()
    patient = s.IntegerField()
    visit = s.IntegerField()
    verified = s.BooleanField()


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def intake(request, organization_id, facility_id):
    f, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={R.ADMIN})
    if R.RECEPTION not in roles:
        raise PermissionDenied()
    rows = ArchiveIntake.objects.filter(facility=f)
    if request.method == "POST":
        Facility.objects.select_for_update(no_key=True).get(pk=f.pk)
        if "intake" in request.data:
            data = clean(MatchForm, request.data)
            if not data["verified"]:
                raise PermissionDenied()
            item = one(rows, pk=data["intake"])
            v = one(Visit.objects.select_for_update(), patient__facility=f, pk=data["visit"],
                    patient_id=data["patient"], status__in=["complete", "consultation"])
            if item.entry_id and item.entry.visit_id != v.pk:
                return conflict("Source already linked. Review the original record.")
            if not item.entry_id:
                item.entry, _ = ChartEntry.objects.get_or_create(visit=v, checksum=item.checksum, defaults={
                    "kind": "Archive", "day": item.day, "title": f"{item.category} · {item.source}",
                    "status": "Archived", "archive": item.original.name})
                item.save(update_fields=["entry"])
                event(request, f, "archive.matched", item)
        else:
            data = clean(IntakeForm, request.data)
            upload = data.pop("file")
            if upload.size > 8*1024*1024 or upload.read(5) != b"%PDF-":
                raise ValidationError("Use a PDF up to 8 MB.")
            upload.seek(0)
            checksum = hashlib.sha256(evidence_bytes(upload)[0]).hexdigest()
            old = rows.filter(source=data["source"], external_id=data["external_id"]).first()
            if old and (old.checksum != checksum or old.day != data["day"] or old.category != data["category"]):
                return conflict("Source ID already exists with different content or metadata.")
            if not old:
                upload.seek(0)
                item = ArchiveIntake(facility=f, checksum=checksum, **data)
                item.original.save(f"archive/{uuid.uuid4()}.pdf", upload)
                event(request, f, "archive.staged", item)
    return Response(list(rows.filter(entry=None).order_by("pk").values("id","source","external_id","day","category")))


@never_cache
@api_view(["GET"])
def review_file(request, organization_id, facility_id, visit_id, pk):
    f, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={R.DOCTOR})
    row = one(ChartEntry, visit_id=visit_id, visit__doctor=request.user, visit__patient__facility=f,
              kind="Archive", pk=pk)
    event(request, f, "archive.reviewed", row)
    return private_file(row.archive, "application/pdf")


@never_cache
@api_view(["POST"])
@transaction.atomic
def callback(request):
    patient = owner(request)
    f = Facility.objects.select_for_update(no_key=True).get(pk=patient.facility_id)
    staff = RoleAssignment.objects.filter(facility=f, role=R.RECEPTION, user__is_active=True).order_by("pk").first()
    if not staff:
        return conflict("Reception is unavailable.")
    doctor = None
    topic = "Portal support"
    if "doctor" in request.data:
        doctor = one(active_doctors(f), user_id=s.IntegerField().run_validation(request.data["doctor"]))
        topic = "Appointment requested with " + doctor_name(doctor.user, [doctor])
    message = s.CharField(max_length=600).run_validation(request.data.get("message"))
    existing = PortalRequest.objects.filter(enquiry__patient=patient, enquiry__facility=f, doctor=doctor,
                                            enquiry__completed_at=None).first()
    if existing:
        if existing.message != message:
            return conflict("An open request already exists. Contact reception for changes.")
        return Response({"id": existing.enquiry_id})
    row = Enquiry.objects.create(facility=f, patient=patient, name=patient.name, phone=patient.phone,
                                 source="website", assignee=staff.user, due_date=timezone.localdate(timezone=IST),
                                 notes=f"{topic} · P-{patient.pk} · {message}")
    PortalRequest.objects.create(enquiry=row, doctor=doctor, message=message)
    event(request, f, "portal.enquiry", row)
    return Response({"id": row.pk})


class AppointmentRequest(s.Serializer):
    key = s.UUIDField()
    doctor = s.IntegerField(min_value=1)
    scheduled_at = s.DateTimeField()
    origin = s.IntegerField(min_value=1, required=False)


@never_cache
@api_view(["POST"])
@transaction.atomic
def request_appointment(request):
    patient = owner(request)
    f = Facility.objects.select_for_update(no_key=True).get(pk=patient.facility_id)
    data = clean(AppointmentRequest, request.data)
    previous = PortalRequest.objects.filter(request_key=data["key"]).select_related("enquiry", "doctor").first()
    if previous:
        if (previous.enquiry.patient_id != patient.pk or previous.doctor.user_id != data["doctor"]
                or previous.preferred_at != data["scheduled_at"]):
            return conflict("Invalid retry.")
        return Response({"id": previous.enquiry_id, "appointment": previous.enquiry.appointment_id})
    doctor = one(active_doctors(f), user_id=data["doctor"])
    rule = one(ClinicHours, assignment=doctor)
    origin = one(Visit, pk=data["origin"], patient=patient) if data.get("origin") else None
    if not allowed(f, doctor.user_id, rule.department_id, data["scheduled_at"], patient=True):
        return conflict("Slot unavailable. Choose another time.")
    existing = PortalRequest.objects.filter(
        enquiry__patient=patient, enquiry__completed_at__isnull=True, doctor=doctor, preferred_at=data["scheduled_at"],
    ).first()
    if existing:
        return Response({"id": existing.enquiry_id})
    reception = RoleAssignment.objects.filter(facility=f, role=R.RECEPTION, user__is_active=True).order_by("pk").first()
    if not reception:
        return conflict("Reception is unavailable.")
    enquiry = Enquiry.objects.create(
        facility=f, patient=patient, name=patient.name, phone=patient.phone, source=Enquiry.Source.WEBSITE,
        assignee=reception.user, due_date=timezone.localdate(timezone=IST), notes="Requested an OPD appointment.",
    )
    PortalRequest.objects.create(enquiry=enquiry, doctor=doctor, preferred_at=data["scheduled_at"],
                                 request_key=data["key"], origin_visit=origin, message="Appointment request")
    event(request, f, "portal.appointment_requested", enquiry)
    return Response({"id": enquiry.pk}, status=201)
