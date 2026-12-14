"""Surgery enquiry topics, not a statement of clinical availability."""
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Facility
from .public_hospital import VisitThrottle, website_enquiry
from .workflow import clean

TOPICS = {
    "General surgery": ["Hernia repair", "Gallstone surgery", "Appendix surgery", "Lipoma removal"],
    "Eye care": ["Cataract surgery", "LASIK", "Glaucoma surgery"],
    "Orthopaedics": ["Knee replacement", "Hip replacement", "Knee arthroscopy", "Shoulder arthroscopy", "ACL reconstruction"],
    "Urology": ["Kidney stone removal", "Prostate surgery", "Hydrocele repair", "Circumcision"],
    "Proctology": ["Piles surgery", "Anal fissure surgery", "Fistula surgery", "Pilonidal sinus surgery"],
    "Vascular surgery": ["Varicose vein treatment", "Vascular bypass surgery"],
    "Women's health": ["Fibroid removal", "Ovarian cyst removal", "Hysterectomy"],
    "Ear, nose & throat": ["Sinus surgery", "Tonsil removal", "Septoplasty"],
    "Dental care": ["Dental implants", "Wisdom tooth removal"],
    "Cosmetic surgery": ["Hair transplant", "Rhinoplasty", "Gynaecomastia surgery"],
}
CATEGORIES = {topic: group for group, topics in TOPICS.items() for topic in topics}
REASONS = ["Surgeon consultation", "Cost estimate", "Insurance enquiry", "Second opinion"]
UNSURE = "Other or not sure"


class SurgeryRequest(serializers.Serializer):
    name = serializers.CharField(max_length=150)
    phone = serializers.RegexField(r"^[0-9]{10}$")
    city = serializers.RegexField(r"^[^\r\n]+$", max_length=80, required=False, allow_blank=True)
    procedure = serializers.ChoiceField(choices=[UNSURE, *CATEGORIES])
    reason = serializers.ChoiceField(choices=REASONS)


class SurgeryThrottle(VisitThrottle):
    scope = "surgery_request"


@never_cache
@api_view(["GET", "POST"])
@permission_classes([AllowAny])
@throttle_classes([SurgeryThrottle])
@csrf_protect
def surgeries(request):
    if request.method == "GET":
        return Response({"groups": TOPICS, "reasons": REASONS, "unsure": UNSURE})
    facility = get_object_or_404(Facility, pk=settings.PATIENT_PORTAL_FACILITY_ID)
    data = clean(SurgeryRequest, request.data)
    notes = ["Surgery callback", data["reason"], data["procedure"]]
    if data.get("city"):
        notes.append(data["city"])
    return website_enquiry(facility, data, notes, "surgery.callback_requested")
