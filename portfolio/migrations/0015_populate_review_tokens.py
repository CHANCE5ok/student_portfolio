import uuid
from django.db import migrations, models

def populate_review_tokens(apps, schema_editor):
    StudentProfile = apps.get_model("portfolio", "StudentProfile")
    # A database may have used one statement-level default while adding the
    # nullable column to existing rows. Give every pre-feature profile a fresh
    # value before the unique constraint is installed.
    for profile in StudentProfile.objects.all().iterator():
        profile.review_token = uuid.uuid4()
        profile.save(update_fields=["review_token"])

class Migration(migrations.Migration):
    dependencies = [("portfolio", "0014_studentprofile_review_token_portfoliodesignversion_and_more")]
    operations = [
        migrations.RunPython(populate_review_tokens, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="studentprofile",
            name="review_token",
            field=models.UUIDField(default=uuid.uuid4, editable=False, unique=True, verbose_name="Закрытая ссылка для отзыва"),
        ),
    ]
