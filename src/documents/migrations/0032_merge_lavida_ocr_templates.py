"""Join independent shared-ASN and upstream OCR-template migration branches."""

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("documents", "0031_merge_lavida_asn"),
        ("documents", "0031_ocrtemplate_ocrtemplatezone"),
    ]
    operations = []
