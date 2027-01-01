from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("results", "0005_classprofile"),
    ]

    operations = [
        migrations.AddField(
            model_name="student",
            name="created_by_import_job",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.SET_NULL,
                related_name="created_students",
                to="results.importjob",
            ),
        ),
        migrations.AddField(
            model_name="subjectscore",
            name="import_job",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=models.SET_NULL,
                related_name="scores",
                to="results.importjob",
            ),
        ),
    ]
