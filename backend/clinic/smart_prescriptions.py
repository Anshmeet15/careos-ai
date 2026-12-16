import hashlib
import json
from io import BytesIO
from xml.sax.saxutils import escape

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer
from rest_framework.decorators import api_view

from .availability import IST
from .models import AuditEvent, HospitalProfile, Prescription, ReleasedPrescription
from .smart_opd import N, notify


def prescription_review(visit):
    items = list(Prescription.objects.filter(visit=visit).order_by("pk").values(
        "pk", "medicine__name", "quantity", "instructions",
    ))
    version = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest() if items else ""
    return items, version


def release(visit, items, note, follow_up):
    if not items:
        return
    facility = visit.patient.facility
    profile = HospitalProfile.objects.filter(facility=facility).first()
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#112d47")
    elements = []

    def paragraph(value, style="BodyText"):
        elements.append(Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[style]))
        elements.append(Spacer(1, 6))

    if profile and profile.logo:
        try:
            with profile.logo.open("rb") as logo:
                logo_bytes = logo.read(2_000_001)
            if len(logo_bytes) <= 2_000_000:
                image = ImageReader(BytesIO(logo_bytes))
                width, height = image.getSize()
                scale = min(105 / width, 54 / height)
                elements.append(Image(BytesIO(logo_bytes), width=width * scale, height=height * scale, hAlign="LEFT"))
        except (OSError, ValueError):
            pass

    paragraph(profile.name if profile and profile.name else facility.name, "Title")
    paragraph("Digital prescription", "Heading1")
    paragraph(f"Patient: {visit.patient.name} (P-{visit.patient_id})")
    paragraph(f"Date of birth: {visit.patient.birth_date:%d %b %Y}")
    paragraph(f"Doctor: {visit.doctor.get_full_name() or visit.doctor.get_username()} · {visit.department.name}")
    token = getattr(visit, "opd_token", None)
    consultation = (token.started_at if token else None) or visit.scheduled_at
    paragraph(f"Consultation: {timezone.localtime(consultation, IST):%d %b %Y, %H:%M} IST · V-{visit.pk}")
    if note.diagnosis:
        paragraph("Documented diagnosis", "Heading2")
        paragraph(note.diagnosis)
    paragraph("Medicines and instructions", "Heading2")
    for item in items:
        paragraph(f"{item['medicine__name']} · Quantity {item['quantity']}")
        paragraph(item["instructions"])
    if follow_up:
        paragraph(f"Recommended follow-up: {follow_up.due_date:%d %b %Y}")
    paragraph(f"Authorized by {note.signed_by.get_full_name() or note.signed_by.get_username()} on "
              f"{timezone.localtime(note.signed_at, IST):%d %b %Y at %H:%M} IST.")
    SimpleDocTemplate(buffer, title="Digital prescription").build(elements)
    ReleasedPrescription.objects.create(visit=visit, pdf=buffer.getvalue(), signed_by=note.signed_by)
    AuditEvent.objects.create(facility=facility, actor=note.signed_by, action="prescription.released", subject_id=visit.pk)
    notify(visit, N.PRESCRIPTION)


@never_cache
@api_view(["GET"])
def download(request, visit_id):
    from .longitudinal import owner

    patient = owner(request)
    record = get_object_or_404(ReleasedPrescription, visit_id=visit_id, visit__patient=patient,
                               visit__note__signed_at__isnull=False)
    AuditEvent.objects.create(facility=patient.facility, actor=request.user,
                              action="prescription.downloaded", subject_id=visit_id)
    response = HttpResponse(bytes(record.pdf), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="prescription-{visit_id}.pdf"'
    response["X-Content-Type-Options"] = "nosniff"
    return response
