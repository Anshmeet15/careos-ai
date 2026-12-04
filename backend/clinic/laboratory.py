from uuid import uuid4
from zoneinfo import ZoneInfo

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .access import facility_scope
from .documents import image_content
from .models import LabOrder, RoleAssignment, Visit
from .workflow import clean, conflict, event

Role = RoleAssignment.Role
LAB_ROLES = {Role.DOCTOR, Role.REVIEWER, Role.LAB}


class OrderForm(serializers.Serializer):
    visit = serializers.IntegerField(min_value=1)
    name = serializers.CharField(max_length=120)
    request_id = serializers.UUIDField()
    modality = serializers.ChoiceField(choices=LabOrder.Modality.choices, default=LabOrder.Modality.LAB)


class ReviewForm(serializers.Serializer):
    version = serializers.IntegerField(min_value=0)


class ResultForm(ReviewForm):
    result = serializers.CharField(max_length=10000)


def scope_orders(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=LAB_ROLES)
    rows = LabOrder.objects.filter(visit__patient__facility=facility).select_related("visit__patient")
    if not roles.intersection({Role.REVIEWER, Role.LAB}):
        rows = rows.filter(visit__doctor=request.user)
    return facility, roles, rows


def order_data(order, roles, user):
    status = "released" if order.released_at else "reviewed" if order.reviewed_at else "resulted" if order.version else "collected" if order.collected_at else "ordered"
    return {
        "id": order.pk, "visit_id": order.visit_id, "patient": order.visit.patient.name,
        "name": order.name, "modality": order.modality, "collected_at": order.collected_at,
        "released_at": order.released_at, "has_report": bool(order.report_file),
        "can_collect": Role.LAB in roles and not order.collected_at and not order.reviewed_at,
        "can_release": Role.REVIEWER in roles and bool(order.reviewed_at) and not order.released_at, "status": status, "result": order.result, "version": order.version,
        "ordered_at": order.ordered_at, "resulted_at": order.resulted_at, "reviewed_at": order.reviewed_at,
        "can_result": Role.LAB in roles and not order.reviewed_at,
        "can_review": status == "resulted" and order.resulted_by_id != user.pk and (
            Role.REVIEWER in roles or (Role.DOCTOR in roles and order.visit.doctor_id == user.pk)
        ),
    }


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def orders(request, organization_id, facility_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    if request.method == "GET":
        query = request.query_params.get("before")
        if query is not None:
            value = clean(Before, {"before": query})["before"]
            rows = rows.filter(pk__lt=value)
        page = list(rows.order_by("-pk")[:51])
        return Response({"orders": [order_data(row, roles, request.user) for row in page[:50]],
                         "next_before": page[49].pk if len(page) > 50 else None})
    if Role.DOCTOR not in roles:
        raise PermissionDenied()
    data = clean(OrderForm, request.data)
    visit = get_object_or_404(Visit.objects.filter(patient__facility=facility, doctor=request.user)
                              .select_for_update(of=("self",)), pk=data["visit"])
    existing = rows.filter(visit=visit, request_id=data["request_id"]).first()
    if existing:
        if existing.name != data["name"] or existing.modality != data["modality"]:
            return conflict("This request already created a different order.")
        return Response(order_data(existing, roles, request.user))
    if visit.status not in {Visit.Status.CONSULTATION, Visit.Status.COMPLETE}:
        return conflict("Start the encounter before ordering a lab test.")
    record = LabOrder.objects.create(visit=visit, name=data["name"], modality=data["modality"], request_id=data["request_id"],
                                     ordered_by=request.user)
    event(request, facility, "lab.ordered", record)
    return Response(order_data(record, roles, request.user), status=201)


class Before(serializers.Serializer):
    before = serializers.IntegerField(min_value=1, max_value=9223372036854775807)


@never_cache
@api_view(["POST"])
@transaction.atomic
def result(request, organization_id, facility_id, order_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    if Role.LAB not in roles:
        raise PermissionDenied()
    order = get_object_or_404(rows.select_for_update(of=("self",)), pk=order_id)
    data = clean(ResultForm, request.data)
    if order.reviewed_at or order.version != data["version"]:
        return conflict("Reload the order. Reviewed results are locked.")
    order.result, order.resulted_by, order.resulted_at = data["result"], request.user, timezone.now()
    order.version += 1
    order.save(update_fields=["result", "resulted_by", "resulted_at", "version"])
    event(request, facility, "lab.result_saved", order)
    return Response(order_data(order, roles, request.user))


@never_cache
@api_view(["POST"])
@transaction.atomic
def review(request, organization_id, facility_id, order_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    order = get_object_or_404(rows.select_for_update(of=("self",)), pk=order_id)
    if (Role.REVIEWER not in roles and (Role.DOCTOR not in roles or order.visit.doctor_id != request.user.pk)
            or order.resulted_by_id == request.user.pk):
        raise PermissionDenied("A separate authorized clinician must review this result.")
    data = clean(ReviewForm, request.data)
    if not order.version or order.reviewed_at or order.version != data["version"]:
        return conflict("Reload the order. Only the current saved result can be reviewed.")
    order.reviewed_by, order.reviewed_at = request.user, timezone.now()
    order.save(update_fields=["reviewed_by", "reviewed_at"])
    event(request, facility, "lab.reviewed", order)
    return Response(order_data(order, roles, request.user))


@never_cache
@api_view(["POST"])
@transaction.atomic
def collect(request, organization_id, facility_id, order_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    if Role.LAB not in roles:
        raise PermissionDenied()
    row = get_object_or_404(rows.select_for_update(of=("self",)), pk=order_id)
    if row.reviewed_at:
        return conflict("Reviewed orders are locked.")
    if not row.collected_at:
        row.collected_at = timezone.now()
        row.save(update_fields=["collected_at"])
        event(request, facility, "lab.sample_or_scan_recorded", row)
    return Response(order_data(row, roles, request.user))


class UploadReport(serializers.Serializer):
    file = serializers.FileField()


def open_report(row):
    if not row.report_file:
        raise Http404
    try:
        file = row.report_file.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    response = FileResponse(file, content_type=row.report_mime, as_attachment=True)
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response


@never_cache
@api_view(["GET", "POST"])
def report(request, organization_id, facility_id, order_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    if request.method == "GET":
        return open_report(get_object_or_404(rows, pk=order_id))
    if Role.LAB not in roles:
        raise PermissionDenied()
    upload = clean(UploadReport, request.data)["file"]
    content, extension, mime = image_content(upload)
    path = None
    try:
        with transaction.atomic():
            row = get_object_or_404(rows.select_for_update(of=("self",)), pk=order_id)
            if row.reviewed_at or row.report_file:
                return conflict("This report is already uploaded or reviewed.")
            path = default_storage.save(f"lab-reports/{uuid4().hex}.{extension}", ContentFile(content))
            row.report_file, row.report_mime = path, mime
            row.save(update_fields=["report_file", "report_mime"])
            event(request, facility, "lab.report_uploaded", row)
    except Exception:
        if path:
            default_storage.delete(path)
        raise
    return Response(order_data(row, roles, request.user))


@never_cache
@api_view(["POST"])
@transaction.atomic
def release(request, organization_id, facility_id, order_id):
    facility, roles, rows = scope_orders(request, organization_id, facility_id)
    if Role.REVIEWER not in roles:
        raise PermissionDenied()
    row = get_object_or_404(rows.select_for_update(of=("self",)), pk=order_id)
    if not row.reviewed_at:
        return conflict("Review the result before release.")
    if not row.released_at:
        row.released_at = timezone.now()
        row.save(update_fields=["released_at"])
        event(request, facility, "lab.report_released", row)
    return Response(order_data(row, roles, request.user))


def report_text(patient, row):
    released = row.released_at.astimezone(ZoneInfo("Asia/Kolkata"))
    text = "\n".join([
        patient.facility.name, f"Patient: {patient.name}", f"Test: {row.name}",
        f"Released: {released:%d/%m/%Y %H:%M} IST", "", row.result, "",
    ])
    response = HttpResponse(text, content_type="text/plain; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="report-{row.pk}.txt"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
