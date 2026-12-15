from uuid import uuid4

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .access import facility_scope
from .documents import image_content
from .models import ConsultationChat, ConsultationMessage, DoctorProfile, RoleAssignment
from .workflow import clean, event

Role = RoleAssignment.Role
CHAT_ROLES = {Role.RECEPTION, Role.DOCTOR, Role.REVIEWER}


class ProfileForm(serializers.ModelSerializer):
    assistant_id = serializers.IntegerField(min_value=1, allow_null=True, required=False)
    experience_years = serializers.IntegerField(min_value=0, max_value=80, allow_null=True, required=False)
    photo = serializers.FileField(write_only=True, required=False)

    class Meta:
        model = DoctorProfile
        fields = ("display_name", "specialty", "subspecialty", "credentials", "bio", "assistant_id",
                  "experience_years", "photo", "public_directory")


class MessageForm(serializers.Serializer):
    text = serializers.CharField(max_length=1000)


def doctors_at(facility):
    return RoleAssignment.objects.filter(facility=facility, role=Role.DOCTOR, user__is_active=True).select_related(
        "user", "doctorprofile",
    )


def assistants_at(facility):
    return RoleAssignment.objects.filter(facility=facility, role=Role.RECEPTION, user__is_active=True)


def doctor_data(assignment, active_assistants):
    profile = getattr(assignment, "doctorprofile", None)
    values = ProfileForm(profile or DoctorProfile()).data
    return {
        **values, "id": assignment.user_id, "name": values["display_name"] or
        assignment.user.get_full_name() or assignment.user.get_username(),
        "photo": (f"doctor-directory/{assignment.user_id}/photo/{profile.photo.name.rsplit('/', 1)[-1]}/"
                  if profile and profile.photo else None),
        "demo": bool(profile and profile.demo),
        "has_assistant": values["assistant_id"] in active_assistants,
    }


@never_cache
@api_view(["GET"])
def directory(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id)
    assistants = dict(assistants_at(facility).order_by("user__username").values_list("user_id", "user__username"))
    doctors = [doctor_data(row, assistants) for row in doctors_at(facility).order_by("user__username")]
    for doctor in doctors:
        if Role.ADMIN not in roles:
            doctor.pop("assistant_id")
    return Response({"doctors": doctors, "assistants": assistants if Role.ADMIN in roles else {}})


@never_cache
@api_view(["POST"])
def profile(request, organization_id, facility_id, doctor_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles={Role.ADMIN})
    values = clean(ProfileForm, request.data)
    if "public_directory" not in request.data:
        values.pop("public_directory", None)
    if values.get("assistant_id"):
        get_object_or_404(assistants_at(facility), user_id=values["assistant_id"])
    upload = values.pop("photo", None)
    image = image_content(upload) if upload else None
    new_path = None
    try:
        with transaction.atomic():
            doctor = get_object_or_404(doctors_at(facility).select_for_update(of=("self",)), user_id=doctor_id)
            current = getattr(doctor, "doctorprofile", None)
            published = values.get("public_directory", getattr(current, "public_directory", False))
            display_name = values.get("display_name", getattr(current, "display_name", ""))
            if published and not display_name:
                raise ValidationError({"display_name": "Enter the doctor's public name before publishing."})
            if image:
                content, ext, _ = image
                new_path = default_storage.save(f"doctor-portraits/{uuid4().hex}.{ext}", ContentFile(content))
                values["photo"] = new_path
                if current and current.photo:
                    old_path = current.photo.name
                    transaction.on_commit(lambda: default_storage.delete(old_path), robust=True)
            row, _ = DoctorProfile.objects.update_or_create(assignment=doctor, defaults=values)
            event(request, facility, "doctor_profile.updated", row)
    except Exception:
        if new_path:
            default_storage.delete(new_path)
        raise
    return Response({"saved": True})


@never_cache
@api_view(["GET"])
def photo(request, organization_id, facility_id, doctor_id, filename):
    facility, _ = facility_scope(request.user, organization_id, facility_id)
    doctor = get_object_or_404(doctors_at(facility), user_id=doctor_id)
    profile = getattr(doctor, "doctorprofile", None)
    if not profile or not profile.photo or profile.photo.name.rsplit("/", 1)[-1] != filename:
        raise Http404
    try:
        file = profile.photo.open("rb")
    except FileNotFoundError as error:
        raise Http404 from error
    mime = "image/png" if filename.endswith(".png") else "image/jpeg"
    response = FileResponse(file, content_type=mime)
    response["X-Content-Type-Options"] = "nosniff"
    return response


@never_cache
@api_view(["POST"])
@transaction.atomic
def start_chat(request, organization_id, facility_id, doctor_id):
    facility, _ = facility_scope(request.user, organization_id, facility_id, allowed_roles=CHAT_ROLES)
    doctor = get_object_or_404(doctors_at(facility).select_for_update(of=("self",)), user_id=doctor_id)
    assistant = getattr(getattr(doctor, "doctorprofile", None), "assistant_id", None)
    if not assistants_at(facility).filter(user_id=assistant).exists():
        raise ValidationError({"detail": "This doctor does not have an available assistant."})
    if assistant == request.user.pk:
        raise ValidationError({"detail": "You are the assigned assistant. Open your consultation inbox to reply."})
    thread, _ = ConsultationChat.objects.get_or_create(doctor=doctor, requester=request.user, assistant_id=assistant)
    return Response({"id": thread.pk})


def visible_chats(request, facility, roles):
    member = Q(requester=request.user)
    if Role.RECEPTION in roles:
        member |= Q(assistant=request.user)
    return ConsultationChat.objects.filter(member, doctor__facility=facility).select_related(
        "doctor__doctorprofile", "doctor__user", "requester", "assistant",
    )


@never_cache
@api_view(["GET"])
def inbox(request, organization_id, facility_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=CHAT_ROLES)
    rows = visible_chats(request, facility, roles).filter(consultationmessage__isnull=False).distinct().order_by("-pk")
    return Response([
        {"id": row.pk, "doctor": doctor_data(row.doctor, ())["name"],
         "other": (row.assistant if row.requester_id == request.user.pk else row.requester).get_username()}
        for row in rows
    ])


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def messages(request, organization_id, facility_id, chat_id):
    facility, roles = facility_scope(request.user, organization_id, facility_id, allowed_roles=CHAT_ROLES)
    chat = get_object_or_404(visible_chats(request, facility, roles), pk=chat_id)
    if request.method == "POST":
        if not assistants_at(facility).filter(user_id=chat.assistant_id).exists():
            raise PermissionDenied("The assistant no longer has access to this facility.")
        message = ConsultationMessage.objects.create(chat=chat, sender=request.user,
                                                      **clean(MessageForm, request.data))
        event(request, facility, "consultation_message.sent", message)
        return Response({"id": message.pk}, status=201)
    rows = list(ConsultationMessage.objects.filter(chat=chat).order_by("-pk")[:100])
    return Response([{"id": row.pk, "text": row.text, "mine": row.sender_id == request.user.pk,
                      "created_at": row.created_at} for row in reversed(rows)])
