"""Patient scheduling requests, separate from clinical orders and billing."""
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.views.decorators.csrf import csrf_protect
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .demo_otp import demo_facility, synthetic_facility
from .documents import image_content
from .enquiries import reception_facility
from .models import AuditEvent, Facility, LabRequest, Patient
from .patient_portal import PatientLoginThrottle, account_for
from .workflow import clean, conflict, event

# Synthetic catalogue only. Prices are estimates, never invoice lines.
DEMO = [
    ("cbc", "Complete blood count (CBC)", "Blood", 350, ""),
    ("glucose", "Blood glucose", "Blood", 120, ""),
    ("thyroid", "Thyroid profile", "Blood", 650, "T3, T4, TSH"),
    ("lipid", "Lipid profile", "Blood", 550, ""),
    ("liver", "Liver function (LFT)", "Blood", 600, ""),
    ("kidney", "Kidney function (KFT)", "Blood", 600, ""),
    ("a1c", "HbA1c", "Blood", 450, ""),
    ("d", "Vitamin D", "Blood", 900, ""),
    ("b12", "Vitamin B12", "Blood", 750, ""),
    ("urine", "Urine routine", "Urine", 180, ""),
    ("xray", "Chest X-ray", "Imaging", 500, ""),
    ("usg", "Abdominal ultrasound", "Imaging", 1200, ""),
    ("mri", "MRI brain", "Imaging", 4500, ""),
    ("ct", "CT chest", "Imaging", 3200, ""),
    ("basic", "Basic health check", "Package", 950, "CBC, blood glucose, lipid profile"),
    ("plus", "Extended health check", "Package", 2100, "CBC, HbA1c, thyroid, liver and kidney profiles"),
]


@never_cache
@api_view(["GET"])
@permission_classes([AllowAny])
def public_catalogue(request):
    return Response({"catalogue": list(catalogue().values())})


def catalogue(patient=None):
    facility = synthetic_facility() if settings.DEMO_LAB_CATALOGUE else demo_facility()
    if not facility or (patient and facility != patient.facility):
        return {}
    return {code: dict(code=code, name=name, category=category, price=price, includes=includes,
                       home=category != "Imaging") for code, name, category, price, includes in DEMO}


class Booking(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["home", "centre", "callback"])
    phone = serializers.RegexField(r"^\+?[0-9]{7,15}$")
    preferred = serializers.DateTimeField(required=False)
    address = serializers.CharField(required=False, max_length=300)
    prescription = serializers.FileField(required=False)
    codes = serializers.ListField(child=serializers.CharField(), max_length=30, required=False)


def present(row, staff=False):
    data = dict(id=row.pk, items=row.items, status=row.status, preferred=row.preferred,
                mode=row.mode, created=row.created_at, uploaded=bool(row.mime))
    if staff:
        data.update(patient=row.patient.name if row.patient_id else row.guest_name, patient_id=row.patient_id, phone=row.phone, address=row.address)
    return data


@never_cache
@api_view(["GET", "POST"])
def requests(request):
    patient = account_for(request).patient
    products = catalogue(patient)
    if request.method == "GET":
        rows = LabRequest.objects.filter(patient=patient).defer("prescription").order_by("-pk")
        return Response(dict(catalogue=list(products.values()), phone=patient.phone,
                             requests=[present(row) for row in rows[:100]]))
    return create_request(request, patient.facility, patient, products, LabRequest.objects.filter(patient=patient))


class GuestThrottle(PatientLoginThrottle):
    scope = "guest_lab"
    rate = "20/min"


def guest_rows(request, facility):
    return LabRequest.objects.filter(guest_facility=facility, patient=None,
                                     pk__in=request.session.get("lab_requests", []))


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([GuestThrottle])
@csrf_protect
def guest(request):
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    rows = guest_rows(request, facility)
    products = catalogue()
    if request.method == "GET":
        return Response(dict(catalogue=list(products.values()),
                             requests=[present(row) for row in rows.defer("prescription").order_by("-pk")]))
    return create_request(request, facility, None, products, rows)


@never_cache
@api_view(["POST"])
@permission_classes([AllowAny])
@csrf_protect
@transaction.atomic
def guest_cancel(request, pk):
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    row = get_object_or_404(guest_rows(request, facility).select_for_update().defer("prescription"), pk=pk)
    if row.status != "pending":
        return conflict("Only pending requests can be cancelled online.")
    row.status = "cancelled"
    row.save(update_fields=["status"])
    AuditEvent.objects.create(facility=facility, action="lab_request.cancelled", subject_id=row.pk)
    return Response(present(row))


def create_request(request, facility, patient, products, rows):
    data = clean(Booking, request.data)
    if not patient:
        data["guest_facility"] = facility
        data["guest_name"] = serializers.CharField(max_length=150).run_validation(request.data.get("name"))
    codes = data.pop("codes", [])
    upload = data.pop("prescription", None)
    if len(set(codes)) != len(codes) or any(code not in products for code in codes):
        raise serializers.ValidationError("Check the selected tests.")
    items = [products[code] for code in codes]
    if data["mode"] == "callback":
        data.pop("preferred", None)
    else:
        if not items or not data.get("preferred") or data["preferred"] <= timezone.now():
            raise serializers.ValidationError({"preferred": "Choose tests and a future time."})
    if data["mode"] == "home":
        if not data.get("address") or not all(item["home"] for item in items):
            raise serializers.ValidationError({"address": "Enter an address and select home collection tests only."})
    else:
        data.pop("address", None)
    if upload:
        data["prescription"], _, data["mime"] = image_content(upload)
    with transaction.atomic():
        if patient:
            Patient.objects.select_for_update().get(pk=patient.pk)
        if rows.filter(status="pending", mode=data["mode"],
                                     preferred=data.get("preferred"), items=items).exists():
            return conflict("A matching request is already pending.")
        row = LabRequest.objects.create(patient=patient, items=items, **data)
        if patient:
            event(request, facility, "lab_request.created", row)
        else:
            request.session["lab_requests"] = (request.session.get("lab_requests", []) + [row.pk])[-50:]
            AuditEvent.objects.create(facility=facility, action="lab_request.created", subject_id=row.pk)
    return Response(present(row), status=201)


@never_cache
@api_view(["POST"])
@transaction.atomic
def cancel(request, pk):
    patient = account_for(request).patient
    row = get_object_or_404(LabRequest.objects.select_for_update().defer("prescription"), pk=pk, patient=patient)
    if row.status != "pending":
        return conflict("Only pending requests can be cancelled online.")
    row.status = "cancelled"
    row.save(update_fields=["status"])
    event(request, patient.facility, "lab_request.cancelled", row)
    return Response(present(row))


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def desk(request, organization_id, facility_id):
    facility = reception_facility(request, organization_id, facility_id)
    rows = LabRequest.objects.filter(Q(patient__facility=facility) | Q(guest_facility=facility, patient=None)).select_related("patient").defer("prescription")
    if request.method == "GET":
        return Response([present(row, True) for row in rows.filter(status__in=["pending", "confirmed"]).order_by("pk")])
    pk = serializers.IntegerField(min_value=1).run_validation(request.data.get("id"))
    row = get_object_or_404(rows.select_for_update(of=("self",)), pk=pk)
    target = request.data.get("status")
    allowed = ["declined"]
    if row.status == "pending":
        allowed.append("contacted" if row.mode == "callback" else "confirmed")
    elif row.status == "confirmed":
        allowed = ["completed", "cancelled"]
    else:
        return conflict("Request already closed.")
    if target not in allowed:
        return conflict("Refresh and check the request status.")
    row.status = target
    row.save(update_fields=["status"])
    event(request, facility, "lab_request." + target, row)
    return Response(present(row, True))


@never_cache
@api_view(["GET"])
def prescription(request, organization_id, facility_id, pk):
    facility = reception_facility(request, organization_id, facility_id)
    row = get_object_or_404(LabRequest, Q(patient__facility=facility) | Q(guest_facility=facility, patient=None), pk=pk, prescription__isnull=False)
    event(request, facility, "lab_request.download", row)
    response = HttpResponse(bytes(row.prescription), content_type=row.mime)
    ext = "png" if row.mime == "image/png" else "jpg"
    response["Content-Disposition"] = f'attachment; filename="prescription.{ext}"'
    return response
