from django.db import migrations, models


def set_fixed_school_identity(apps, schema_editor):
    School = apps.get_model("results", "School")
    School.objects.all().update(
        school_name="AUGMAT",
        logo="logos/augmatLogo.png",
    )


class Migration(migrations.Migration):

    dependencies = [
        ("results", "0006_importjob_tracking_fields"),
    ]

    operations = [
        migrations.RunPython(set_fixed_school_identity, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="school",
            name="school_name",
            field=models.CharField(
                default="AUGMAT", editable=False, max_length=120
            ),
        ),
        migrations.AlterField(
            model_name="school",
            name="logo",
            field=models.ImageField(
                default="logos/augmatLogo.png",
                editable=False,
                upload_to="logos/",
            ),
        ),
    ]
