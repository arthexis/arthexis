"""Join independent schema additions without renaming applied migrations."""
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("annual", "0002_campaign_timeline"),
        ("annual", "0003_films"),
        ("annual", "0003_birthdays"),
        ("annual", "0002_products"),
        ("annual", "0002_columns"),
    ]
    operations = []
