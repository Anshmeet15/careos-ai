from datetime import datetime, time
from zoneinfo import ZoneInfo

from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .access import facility_scope
from .laboratory import open_report
from .models import Admission, Attachment, Bed, BedTurnover, Bill, Communication, EncounterInvoice, Enquiry, FollowUp, InsuranceClaim, LabOrder, Patient, PatientFeedback, Referral, RoleAssignment
from .laboratory import report_text
from .workflow import PatientForm, S, clean, event, patient_matches, visit_data, visits_at

Role = RoleAssignment.Role
CLINIC_TIME = ZoneInfo("Asia/Kolkata")


class DirectoryForm(serializers.Serializer):
    query = serializers.CharField(max_length=150, allow_blank=True, default="")
    page = serializers.IntegerField(min_value=1, default=1)


@never_cache
@api_view(["POST"])
def directory(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    data = clean(DirectoryForm, request.data)
    visits = visits_at(facility).filter(patient_id=OuterRef("pk"))
    last = visits.filter(checked_in_at__isnull=False).order_by("-checked_in_at")
    upcoming = visits.filter(status=S.BOOKED, scheduled_at__gte=timezone.now()).order_by("scheduled_at")
    patients = Patient.objects.filter(facility=facility)
    if data["query"]:
        patients = patients.filter(patient_matches(data["query"]))
    patients = patients.annotate(
        last_visit=Subquery(last.values("checked_in_at")[:1]),
        next_appointment=Subquery(upcoming.values("scheduled_at")[:1]),
    ).order_by("name", "pk")
    page = Paginator(patients.values("id", "name", "phone", "last_visit", "next_appointment"), 15).get_page(data["page"])
    return Response({"records": list(page), "page": page.number, "pages": page.paginator.num_pages,
                     "total": page.paginator.count})


@never_cache
@api_view(["GET"])
def profile(request, organization_id, facility_id, patient_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    patient = get_object_or_404(Patient, pk=patient_id, facility=facility)
    timeline = []
    for visit in visits_at(facility).filter(patient=patient):
        timeline.append({"id": f"appointment-{visit.pk}", "at": visit.scheduled_at,
                         "label": "Appointment", "detail": f"{visit.department.name} · {visit.get_status_display()}"})
        if visit.checked_in_at:
            timeline.append({"id": f"opd-{visit.pk}", "at": visit.checked_in_at,
                             "label": "OPD check-in", "detail": f"V-{visit.pk} · {visit.department.name}"})
    for admission in Admission.objects.filter(patient=patient, bed__facility=facility):
        timeline.append({"id": f"admission-{admission.pk}", "at": admission.admitted_at, "label": "Admitted"})
        if admission.discharged_at:
            timeline.append({"id": f"discharge-{admission.pk}", "at": admission.discharged_at, "label": "Discharged"})
    for attachment in Attachment.objects.filter(patient=patient):
        timeline.append({"id": f"document-{attachment.pk}", "at": attachment.uploaded_at,
                         "label": "Document uploaded", "detail": attachment.title})
    if Role.BILLING in roles:
        for bill in Bill.objects.filter(visit__patient=patient, visit__note__signed_at__isnull=False):
            timeline.append({"id": f"bill-{bill.pk}", "at": bill.issued_at, "label": "Bill and receipt issued",
                             "detail": f"B-{bill.pk:06} · {bill.total}"})
        for invoice in EncounterInvoice.objects.filter(visit__patient=patient, issued_at__isnull=False):
            timeline.append({"id": f"invoice-{invoice.pk}", "at": invoice.issued_at, "label": "Invoice issued",
                             "detail": f"INV-{invoice.pk:06} · {invoice.total}"})
    for row in FollowUp.objects.filter(patient=patient).select_related("assignee"):
        timeline.append({"id": f"followup-{row.pk}", "at": row.completed_at or
                         datetime.combine(row.due_date, time.min, tzinfo=CLINIC_TIME),
                         "label": "Follow-up completed" if row.completed_at else "Follow-up due",
                         "detail": row.outcome or f"Assigned to {row.assignee.get_username()}"})
    for row in Enquiry.objects.filter(facility=facility, patient=patient):
        timeline.append({"id": f"enquiry-{row.pk}", "at": row.created_at,
                         "label": "Enquiry received", "detail": row.get_source_display()})
    for row in Referral.objects.filter(patient=patient, facility=facility).select_related("contact", "appointment"):
        timeline.append({"id": f"referral-{row.pk}", "at": row.created_at, "label": "Referral",
                         "detail": f"{row.get_direction_display()} · {row.contact.facility_name}"})
    for row in Communication.objects.filter(patient=patient).order_by("-pk")[:100]:
        timeline.append({"id": f"communication-{row.pk}", "at": row.created_at, "label": "Communication",
                         "detail": f"{row.get_channel_display()} · {row.status}"})
    for row in LabOrder.objects.filter(visit__patient=patient, released_at__isnull=False).order_by("-pk")[:100]:
        timeline.append({"id": f"released-report-{row.pk}", "at": row.released_at, "label": "Report released"})
    for row in PatientFeedback.objects.filter(visit__patient=patient).order_by("-pk")[:100]:
        timeline.append({"id": f"feedback-{row.pk}", "at": row.created_at, "label": "Feedback received"})
    timeline.sort(key=lambda entry: (entry["at"], entry["id"]), reverse=True)
    reports = LabOrder.objects.filter(visit__patient=patient, released_at__isnull=False).order_by("-released_at", "-pk")
    return Response({"patient": PatientForm(patient).data, "timeline": timeline,
                     "reports": [{"id": row.pk, "name": row.name, "released_at": row.released_at,
                                  "has_report": bool(row.report_file)} for row in reports[:100]]})


def released_report(request, organization_id, facility_id, patient_id, report_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    row = get_object_or_404(LabOrder.objects.select_related("visit__patient__facility"), pk=report_id,
                            visit__patient_id=patient_id, visit__patient__facility=facility, released_at__isnull=False)
    return facility, row


@never_cache
@api_view(["GET"])
def report_download(request, organization_id, facility_id, patient_id, report_id):
    facility, row = released_report(request, organization_id, facility_id, patient_id, report_id)
    event(request, facility, "frontdesk.report_downloaded", row)
    return report_text(row.visit.patient, row)


@never_cache
@api_view(["GET"])
def report_scan(request, organization_id, facility_id, patient_id, report_id):
    facility, row = released_report(request, organization_id, facility_id, patient_id, report_id)
    response = open_report(row)
    event(request, facility, "frontdesk.report_scan_downloaded", row)
    return response


@never_cache
@api_view(["GET"])
def shift(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    today = timezone.localdate(timezone=CLINIC_TIME)
    visits = visits_at(facility).annotate(day=TruncDate("scheduled_at", tzinfo=CLINIC_TIME))
    counts = {}
    worklist = None
    if Role.RECEPTION in roles:
        counts["appointments"] = visits.filter(day=today, walk_in=False).exclude(status=S.CANCELLED).count()
        counts["no_shows"] = visits.filter(day=today, status=S.NO_SHOW).count()
        worklist = visits
    else:
        visibility = Q(pk__in=[])
        if Role.DOCTOR in roles:
            visibility |= Q(doctor=request.user, status__in=[S.WAITING, S.CONSULTATION, S.COMPLETE])
        if Role.REVIEWER in roles:
            visibility |= Q(note__isnull=False)
        if roles.intersection({Role.DOCTOR, Role.REVIEWER}):
            worklist = visits.filter(visibility)
    if worklist is not None:
        counts["waiting"] = worklist.filter(status=S.WAITING).count()
        worklist = [visit_data(row) for row in worklist.filter(
            Q(day=today) | Q(status__in=[S.WAITING, S.CONSULTATION])
        ).order_by("scheduled_at", "pk")]
    if roles.intersection({Role.ADMIN, Role.INPATIENT}):
        beds = Bed.objects.filter(facility=facility).aggregate(
            total=Count("pk", distinct=True),
            occupied=Count("admission", filter=Q(admission__discharged_at__isnull=True)),
        )
        counts["occupied"] = beds["occupied"]
        cleaning = BedTurnover.objects.filter(bed__facility=facility).exclude(status=BedTurnover.Status.READY)
        counts["available"] = beds["total"] - beds["occupied"] - cleaning.count()
    if roles.intersection({Role.ADMIN, Role.INSURANCE}):
        counts["insurance"] = InsuranceClaim.objects.filter(
            coverage__patient__facility=facility, status__in=[InsuranceClaim.Status.DRAFT, InsuranceClaim.Status.SUBMITTED]
        ).count()
    return Response({"counts": counts, "worklist": worklist, "date": today})


@never_cache
@api_view(["POST"])
def duplicates(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.RECEPTION})
    data = clean(PatientForm, request.data)
    match = Q(name__iexact=data["name"], birth_date=data["birth_date"])
    if data.get("phone"):
        match |= Q(phone=data["phone"])
    records = Patient.objects.filter(match, facility=facility).order_by("name", "pk")[:30]
    return Response(PatientForm(records, many=True).data)
