from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('planner', '0002_demo_profile'),
    ]

    operations = [
        migrations.AddField(
            model_name='reminder',
            name='resume_on_reopen',
            field=models.BooleanField(default=False),
        ),
    ]
