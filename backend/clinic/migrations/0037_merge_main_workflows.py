from django.db import migrations


class Migration(migrations.Migration):
    """Join the OPD automation and contact-message migration branches."""

    dependencies = [
        ("clinic", "0034_existing_opd_tokens"),
        ("clinic", "0036_contact_message"),
    ]

    operations = []
