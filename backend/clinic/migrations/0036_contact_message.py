import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("clinic", "0035_doctor_public_directory")]

    operations = [
        migrations.CreateModel(
            name="ContactMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_key", models.UUIDField()),
                ("name", models.CharField(max_length=150)),
                ("email", models.EmailField(max_length=254)),
                ("message", models.TextField(max_length=2000)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("facility", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="clinic.facility")),
            ],
            options={
                "constraints": [models.UniqueConstraint(fields=("facility", "request_key"), name="unique_facility_contact_request")],
            },
        ),
    ]
