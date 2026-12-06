"""Join upstream's new migrations with the existing shared-ASN migration."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0028_lavida_shared_asn"),
        ("documents", "0030_note_format"),
    ]
    operations = []
