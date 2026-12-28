from django.db import migrations


def create_demo_profile(apps, schema_editor):
    profile = apps.get_model("planner", "UserProfile")
    profile.objects.using(schema_editor.connection.alias).get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [("planner", "0001_initial")]
    operations = [migrations.RunPython(create_demo_profile, migrations.RunPython.noop)]
