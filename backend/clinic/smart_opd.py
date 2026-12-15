from datetime import datetime, time, timedelta
from math import ceil

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from rest_framework import serializers as s
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from .access import facility_scope
from .availability import IST
from .models import AuditEvent, ClinicHours, Facility, FollowUp, OPDSession, OPDToken, PatientNotification, RoleAssignment, Visit

R = RoleAssignment.Role
S = Visit.Status
N = PatientNotification.Kind


def notify(visit, kind, occurrence="", due_at=None):
    PatientNotification.objects.get_or_create(
        visit=visit, kind=kind, occurrence=occurrence, defaults={"due_at": due_at or timezone.now()},
    )


def assign_token(visit, *, confirm=False):
    """The caller holds the facility lock before any visit or token lock."""
    local = visit.scheduled_at.astimezone(IST)
    session, _ = OPDSession.objects.get_or_create(
        facility_id=visit.patient.facility_id, department_id=visit.department_id, doctor_id=visit.doctor_id,
        day=local.date(), period="AM" if local.hour < 12 else "PM",
    )
    token = OPDToken.objects.filter(visit=visit).first()
    if token is None or token.session_id != session.pk:
        session.last_number += 1
        session.save(update_fields=["last_number"])
        token, _ = OPDToken.objects.update_or_create(
            visit=visit, defaults={"session": session, "number": session.last_number,
                                   "called_at": None, "skipped_at": None, "started_at": None},
        )
        AuditEvent.objects.create(facility_id=session.facility_id, action="opd.token_assigned", subject_id=visit.pk)
    if confirm:
        notify(visit, N.BOOKING, visit.scheduled_at.isoformat())
    return token


def token_label(token):
    return f"{token.session.period}-{token.number:03d}"


def token_status(token):
    status = token.visit.status
    if status != S.WAITING:
        return {S.BOOKED: "booked", S.CONSULTATION: "in_consultation",
                S.COMPLETE: "completed", S.CANCELLED: "cancelled", S.NO_SHOW: "skipped"}[status]
    if token.skipped_at:
        return "skipped"
    return "called" if token.called_at else "waiting"


def snapshot(rows, minutes, now):
    serving = next((t for t in rows if token_status(t) in {"called", "in_consultation"}), None)
    clock = now
    if serving:
        began = serving.started_at or serving.called_at or now
        clock = max(now + timedelta(minutes=1), began + timedelta(minutes=minutes))
    waiting = sorted((t for t in rows if token_status(t) == "waiting"),
                     key=lambda t: (t.visit.checked_in_at or now, t.number))
    booked = sorted((t for t in rows if t.visit.status == S.BOOKED
                     and t.visit.scheduled_at >= now - timedelta(minutes=30)),
                    key=lambda t: (t.visit.scheduled_at, t.number))
    estimates = {}
    for ahead, token in enumerate(waiting + booked):
        if token.visit.status == S.BOOKED:
            clock = max(clock, token.visit.scheduled_at)
        estimates[token.pk] = (ahead + int(serving is not None), ceil((clock - now).total_seconds() / 60))
        clock += timedelta(minutes=minutes)
    return serving, estimates


def session_rows(session):
    return list(session.tokens.select_related("visit__patient", "session").order_by("number"))


def session_minutes(session):
    return ClinicHours.objects.filter(
        assignment__facility_id=session.facility_id, assignment__user_id=session.doctor_id,
        department_id=session.department_id,
    ).values_list("minutes", flat=True).first() or 20


def token_data(token, serving, estimates):
    ahead, wait = estimates.get(token.pk, (0, 0) if token == serving else (None, None))
    return {
        "visit": token.visit_id, "token": token_label(token), "day": token.session.day,
        "period": token.session.period, "status": token_status(token), "at": token.visit.scheduled_at,
        "serving": token_label(serving) if serving else None, "ahead": ahead, "wait_minutes": wait,
    }


@never_cache
@api_view(["GET"])
def my_queue(request):
    from .longitudinal import owner

    patient = owner(request)
    now = timezone.now()
    today = timezone.localdate(now, IST)
    tokens = OPDToken.objects.filter(
        visit__patient=patient, session__facility_id=patient.facility_id, session__day__gte=today,
    ).select_related("session__department", "session__doctor", "visit").order_by("visit__scheduled_at")[:30]
    results = []
    for token in tokens:
        session = token.session
        serving, estimates = (snapshot(session_rows(session), session_minutes(session), now)
                              if session.day == today else (None, {}))
        results.append({**token_data(token, serving, estimates), "department": session.department.name,
                        "doctor": session.doctor.get_full_name()})
    return Response(results)


class Filters(s.Serializer):
    date = s.DateField(required=False)
    department = s.IntegerField(required=False, min_value=1)
    doctor = s.IntegerField(required=False, min_value=1)
    status = s.ChoiceField(["booked", "waiting", "called", "in_consultation", "completed", "cancelled", "skipped"],
                           required=False)


class Change(s.Serializer):
    session = s.IntegerField(min_value=1)
    visit = s.IntegerField(min_value=1, required=False)
    action = s.ChoiceField(["next", "start", "skip", "recall"])


@never_cache
@api_view(["GET", "POST"])
@transaction.atomic
def desk(request, organization_id, facility_id):
    from .workflow import clean, conflict, event

    facility, roles = facility_scope(request.user, organization_id, facility_id,
                                     allowed_roles={R.ADMIN, R.RECEPTION, R.DOCTOR})
    sessions = OPDSession.objects.filter(facility=facility).select_related("department", "doctor")
    if roles.isdisjoint({R.ADMIN, R.RECEPTION}):
        sessions = sessions.filter(doctor=request.user)
    doctors = sessions.order_by("doctor_id").values_list("doctor_id", "doctor__first_name", "doctor__last_name").distinct()
    now = timezone.now()
    today = timezone.localdate(now, IST)
    if request.method == "POST":
        if R.RECEPTION not in roles and R.DOCTOR not in roles:
            raise PermissionDenied()
        if R.RECEPTION not in roles:
            sessions = sessions.filter(doctor=request.user)
        data = clean(Change, request.data)
        Facility.objects.select_for_update(no_key=True).get(pk=facility.pk)
        session = get_object_or_404(sessions, pk=data["session"], day=today)
        rows = session_rows(session)
        serving, _ = snapshot(rows, session_minutes(session), now)
        action = data["action"]
        if action == "next":
            if serving:
                return conflict("Finish or skip the current token before calling the next patient.")
            token = min((t for t in rows if token_status(t) == "waiting"),
                        key=lambda t: (t.visit.checked_in_at or now, t.number), default=None)
            if not token:
                return conflict("No checked-in patients are waiting.")
        else:
            token = get_object_or_404(session.tokens.select_related("visit"), visit_id=data.get("visit"))
        state = token_status(token)
        if action in {"next", "recall"}:
            if serving or state != ("waiting" if action == "next" else "skipped") or token.visit.status != S.WAITING:
                return conflict("This token cannot be called now.")
            token.called_at, token.skipped_at = now, None
            token.save(update_fields=["called_at", "skipped_at"])
            notify(token.visit, N.CALLED, now.isoformat())
        elif action == "skip":
            if state not in {"waiting", "called"}:
                return conflict("Only a waiting or called token can be skipped.")
            token.called_at, token.skipped_at = None, now
            token.save(update_fields=["called_at", "skipped_at"])
        else:
            if state != "called":
                return conflict("Call the patient before starting consultation.")
            token.visit.status = S.CONSULTATION
            token.visit.save(update_fields=["status"])
            token.started_at = now
            token.save(update_fields=["started_at"])
        event(request, facility, "opd." + action, token.visit)
        return Response({"status": token_status(token)})

    filters = clean(Filters, request.query_params)
    sessions = sessions.filter(day=filters.get("date", today))
    for field in ("doctor", "department"):
        if field in filters:
            sessions = sessions.filter(**{field + "_id": filters[field]})
    groups = []
    for session in sessions.order_by("department__name", "doctor_id", "period"):
        rows = session_rows(session)
        serving, estimates = snapshot(rows, session_minutes(session), now)
        data = [dict(token_data(t, serving, estimates), patient=t.visit.patient.name,
                     delayed=token_status(t) in {"booked", "waiting"} and (
                         filters.get("date", today) == today and t.visit.scheduled_at + timedelta(minutes=15) < now
                     )) for t in rows]
        groups.append({"id": session.pk, "department": session.department.name, "doctor": session.doctor.get_full_name(),
                       "period": session.period, "serving": token_label(serving) if serving else None,
                       "can_manage": R.RECEPTION in roles or (R.DOCTOR in roles and session.doctor_id == request.user.pk),
                       "tokens": [row for row in data if not filters.get("status") or row["status"] == filters["status"]]})
    visits = Visit.objects.filter(department__facility=facility, patient__facility=facility)
    if roles.isdisjoint({R.ADMIN, R.RECEPTION}):
        visits = visits.filter(doctor=request.user)
    if "doctor" in filters:
        visits = visits.filter(doctor_id=filters["doctor"])
    if "department" in filters:
        visits = visits.filter(department_id=filters["department"])
    target = filters.get("date", today)
    start = datetime.combine(target, time.min, IST)
    end = start + timedelta(days=1)
    dated = visits.filter(scheduled_at__gte=start, scheduled_at__lt=end)
    notices = PatientNotification.objects.filter(visit__in=visits, due_at__gte=start, due_at__lt=end)
    followups = FollowUp.objects.filter(visit__in=visits, completed_at=None, due_date__gte=target)
    return Response({"date": target, "today": today, "sessions": groups,
                     "doctors": [{"id": pk, "name": (first + " " + last).strip() or f"Doctor {pk}"}
                                 for pk, first, last in doctors],
                     "counts": {"appointments": dated.count(), "waiting": dated.filter(status=S.WAITING, opd_token__skipped_at__isnull=True).count(),
                                "completed": dated.filter(status=S.COMPLETE).count(),
                                "delayed": dated.filter(status__in=[S.BOOKED, S.WAITING], scheduled_at__lt=now - timedelta(minutes=15)).count()
                                if target == today else 0,
                                "followups": followups.count(), "pending": notices.filter(status__in=["pending", "sending"]).count(),
                                "failed": notices.filter(status="failed").count()}})
