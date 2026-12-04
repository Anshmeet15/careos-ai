import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.http import FileResponse, Http404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .documents import image_content
from .models import Facility, HospitalProfile, RoleAssignment
from .workflow import clean, event

IMAGE_FIELDS = ("logo", "cover_photo")
MAX_BRANDING_BYTES = 4 * 1024 * 1024


class ProfileForm(serializers.ModelSerializer):
    logo = serializers.FileField(required=False, use_url=False)
    cover_photo = serializers.FileField(required=False, use_url=False)
    remove_logo = serializers.BooleanField(default=False)
    remove_cover_photo = serializers.BooleanField(default=False)

    class Meta:
        model = HospitalProfile
        fields = ("name", "tagline", "description", "specialties", "address", "reception_phone",
                  "emergency_phone", "opd_hours", "logo", "cover_photo", "remove_logo", "remove_cover_photo")


def present(profile):
    data = ProfileForm(profile).data
    for field in IMAGE_FIELDS:
        saved = getattr(profile, field)
        data[field] = f"hospital-profile/{field}/{saved.name.rsplit('/', 1)[-1]}/" if saved else None
        data.pop(f"remove_{field}", None)
    return data


@never_cache
@api_view(["GET", "POST"])
def profile_view(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    if request.method == "GET":
        return Response(present(HospitalProfile.objects.filter(facility=facility).first() or HospitalProfile()))
    if RoleAssignment.Role.ADMIN not in roles:
        raise PermissionDenied()
    data = clean(ProfileForm, request.data)
    images = {}
    removals = set()
    for field in IMAGE_FIELDS:
        upload = data.pop(field, None)
        if data.pop(f"remove_{field}", False):
            removals.add(field)
        if upload is not None:
            if field in removals:
                raise ValidationError({field: "Choose either a replacement or removal."})
            if upload.size > MAX_BRANDING_BYTES:
                raise ValidationError({field: "Choose a PNG or JPEG no larger than 4 MiB."})
            try:
                images[field] = image_content(upload)[:2]
            except ValidationError as error:
                raise ValidationError({field: error.detail["image"]}) from error

    created_files = []
    try:
        with transaction.atomic():
            Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
            profile, _ = HospitalProfile.objects.get_or_create(facility=facility)
            old_files = []
            for field in removals | images.keys():
                old = getattr(profile, field)
                if old:
                    old_files.append(old.name)
                data[field] = ""
                if field in images:
                    content, ext = images[field]
                    data[field] = default_storage.save(f"branding/{uuid.uuid4().hex}.{ext}", ContentFile(content))
                    created_files.append(data[field])
            for field, value in data.items():
                setattr(profile, field, value)
            profile.save()
            event(request, facility, "hospital_profile.updated", profile)
    except Exception:
        for name in created_files:
            default_storage.delete(name)
        raise
    for name in old_files:
        default_storage.delete(name)
    return Response(present(profile))


@never_cache
@api_view(["GET"])
def branding(request, organization_id, facility_id, field, filename):
    facility, _ = facility_scope(request.user, organization_id, facility_id)
    profile = HospitalProfile.objects.filter(facility=facility).first()
    if profile is None or field not in IMAGE_FIELDS:
        raise Http404
    asset = getattr(profile, field)
    if not asset or asset.name.rsplit("/", 1)[-1] != filename:
        raise Http404
    try:
        image = asset.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    mime = "image/png" if filename.endswith(".png") else "image/jpeg"
    response = FileResponse(image, content_type=mime)
    response["X-Content-Type-Options"] = "nosniff"
    return response
