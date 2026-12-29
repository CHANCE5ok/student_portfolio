import uuid

from django.db import migrations, models


def populate_public_ids(apps, schema_editor):
    StudentProfile = apps.get_model("portfolio", "StudentProfile")
    for profile in StudentProfile.objects.filter(public_id__isnull=True).iterator():
        profile.public_id = uuid.uuid4()
        profile.save(update_fields=["public_id"])


class Migration(migrations.Migration):
    dependencies = [("portfolio", "0002_skill_studentprofile_skills")]

    operations = [
        migrations.AddField(
            model_name="studentprofile",
            name="public_id",
            field=models.UUIDField(null=True, editable=False, verbose_name="Публичный идентификатор"),
        ),
        migrations.RunPython(populate_public_ids, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="studentprofile",
            name="public_id",
            field=models.UUIDField(default=uuid.uuid4, unique=True, editable=False, verbose_name="Публичный идентификатор"),
        ),
    ]
