import io
import uuid
from time import time

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from kombu.exceptions import OperationalError
from PIL import Image, UnidentifiedImageError
from rest_framework import serializers
from rest_framework.decorators import api_view, parser_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from .access import facility_scope
from .models import Attachment, Patient, RoleAssignment
from .tasks import extract_document
from .workflow import clean, conflict, event

Role = RoleAssignment.Role
READ = {Role.RECEPTION, Role.DOCTOR, Role.REVIEWER}
UPLOAD = {Role.RECEPTION, Role.DOCTOR}
EDIT = {Role.DOCTOR, Role.REVIEWER}
MAX_BYTES = 8 * 1024 * 1024
FORMATS = {"PNG": ("png", "image/png"), "JPEG": ("jpg", "image/jpeg")}


class Upload(serializers.Serializer):
    title = serializers.CharField(max_length=120)
    image = serializers.FileField()


class Lookup(serializers.Serializer):
    query = serializers.CharField(max_length=150)


class Correction(serializers.Serializer):
    text = serializers.CharField(max_length=50000, allow_blank=True, trim_whitespace=False)
    version = serializers.IntegerField(min_value=1)


def present(attachment, roles, *, detail=False):
    result = {
        "id": attachment.pk, "title": attachment.title, "job": attachment.job_id,
        "status": attachment.status, "uploaded_at": attachment.uploaded_at,
    }
    if detail and roles & EDIT:
        result.update(text=attachment.draft, version=attachment.version)
    return result


def enqueue(job):
    try:
        extract_document.apply_async(args=[str(job)], task_id=str(job), retry=False,
                                     headers={"queued_at": time()})
    except OperationalError:
        Attachment.objects.filter(job_id=job, status=Attachment.Status.QUEUED).update(
            status=Attachment.Status.FAILED,
        )


def image_content(upload):
    if upload.size > MAX_BYTES:
        raise ValidationError({"image": "Choose a PNG or JPEG no larger than 8 MiB."})
    content = upload.read(MAX_BYTES + 1)
    try:
        with Image.open(io.BytesIO(content), formats=list(FORMATS)) as image:
            if image.width * image.height > 12_000_000 or getattr(image, "n_frames", 1) != 1:
                raise ValidationError({"image": "Choose a single image no larger than 12 megapixels."})
            image.load()
            ext, mime = FORMATS[image.format]
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as error:
        raise ValidationError({"image": "Choose a valid PNG or JPEG image."}) from error
    return content, ext, mime


def find(request, organization_id, facility_id, patient_id, attachment_id=None):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=READ)
    patient = get_object_or_404(Patient, pk=patient_id, facility=facility)
    rows = Attachment.objects.filter(patient=patient)
    return facility, roles, patient, rows if attachment_id is None else get_object_or_404(rows, pk=attachment_id)


@never_cache
@api_view(["POST"])
def lookup(request, organization_id, facility_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles=READ)
    query = clean(Lookup, request.data)["query"]
    matches = Q(name__icontains=query)
    number = query.upper().removeprefix("P-")
    if number.isascii() and number.isdigit() and len(number) <= 18:
        matches |= Q(pk=int(number))
    return Response(list(Patient.objects.filter(matches, facility=facility).order_by("name", "pk")
                         .values("id", "name")[:30]))


@never_cache
@api_view(["GET", "POST"])
@parser_classes([MultiPartParser])
def collection(request, organization_id, facility_id, patient_id):
    facility, roles, patient, rows = find(request, organization_id, facility_id, patient_id)
    if request.method == "GET":
        return Response([present(row, roles) for row in rows.order_by("-pk")[:100]])
    if not roles & UPLOAD:
        raise PermissionDenied()
    data = clean(Upload, request.data)
    content, extension, mime = image_content(data["image"])
    name = default_storage.save(f"originals/{uuid.uuid4().hex}.{extension}", ContentFile(content))
    try:
        with transaction.atomic():
            row = Attachment.objects.create(patient=patient, title=data["title"], original=name, mime=mime)
            event(request, facility, "document.uploaded", row)
    except Exception:
        default_storage.delete(name)
        raise
    enqueue(row.job_id)
    row.refresh_from_db(fields=["status"])
    return Response(present(row, roles), status=202)


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def detail(request, organization_id, facility_id, patient_id, attachment_id):
    facility, roles, _, row = find(request, organization_id, facility_id, patient_id, attachment_id)
    if request.method == "POST":
        if not roles & EDIT:
            raise PermissionDenied()
        data = clean(Correction, request.data)
        updated = Attachment.objects.filter(pk=row.pk, version=data["version"], status=Attachment.Status.READY).update(
            draft=data["text"], version=data["version"] + 1,
        )
        if not updated:
            return conflict("Reload the draft before saving again.")
        event(request, facility, "document.draft_saved", row)
        row.refresh_from_db()
    return Response(present(row, roles, detail=True))


@never_cache
@api_view(["POST"])
def retry(request, organization_id, facility_id, patient_id, attachment_id):
    facility, roles, _, row = find(request, organization_id, facility_id, patient_id, attachment_id)
    if not roles & UPLOAD:
        raise PermissionDenied()
    job = uuid.uuid4()
    with transaction.atomic():
        if not Attachment.objects.filter(pk=row.pk, status=Attachment.Status.FAILED).update(
            job_id=job, status=Attachment.Status.QUEUED,
        ):
            return conflict("Only failed OCR jobs can be retried.")
        event(request, facility, "document.ocr_retried", row)
    enqueue(job)
    row.refresh_from_db()
    return Response(present(row, roles), status=202)


@never_cache
@api_view(["GET"])
def original(request, organization_id, facility_id, patient_id, attachment_id):
    _, _, _, row = find(request, organization_id, facility_id, patient_id, attachment_id)
    try:
        source = row.original.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    suffix = "png" if row.mime == "image/png" else "jpg"
    return FileResponse(source, content_type=row.mime, as_attachment=True, filename=f"attachment-{row.pk}.{suffix}")
