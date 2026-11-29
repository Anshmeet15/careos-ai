from django.conf import settings
from django.db import models

from .models import Department, Facility


class Patient(models.Model):
    facility = models.ForeignKey(Facility, on_delete=models.PROTECT)
    name = models.CharField(max_length=150)
    birth_date = models.DateField()
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        indexes = [models.Index(fields=["facility", "name"])]


class Visit(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked"
        WAITING = "waiting"
        CONSULTATION = "consultation"
        COMPLETE = "complete"
        CANCELLED = "cancelled"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    doctor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    scheduled_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.BOOKED)
    checked_in_at = models.DateTimeField(null=True)


class Note(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT)
    text = models.TextField()
    version = models.PositiveIntegerField(default=1)
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True)
    signed_at = models.DateTimeField(null=True)


class Bill(models.Model):
    visit = models.OneToOneField(Visit, on_delete=models.PROTECT)
    items = models.JSONField()
    total = models.DecimalField(max_digits=12, decimal_places=2)
    issued_at = models.DateTimeField(auto_now_add=True)
