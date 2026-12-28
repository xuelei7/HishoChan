import django.db.models.deletion
import django.db.models.expressions
import django.db.models.functions.text
import django.db.models.lookups
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
    ]

    operations = [
        migrations.CreateModel(
            name='Delivery',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('revision', models.PositiveIntegerField()),
                ('stage', models.CharField(max_length=9)),
                ('reason', models.CharField(max_length=8)),
                ('due_at', models.DateTimeField()),
                ('state', models.CharField(default='waiting', max_length=9)),
                ('channel', models.CharField(blank=True, max_length=10, null=True)),
                ('claimed_at', models.DateTimeField(blank=True, null=True)),
                ('accepted_at', models.DateTimeField(blank=True, null=True)),
                ('received_at', models.DateTimeField(blank=True, null=True)),
            ],
            options={
                'db_table': 'delivery',
            },
        ),
        migrations.CreateModel(
            name='OperationReceipt',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('operation_id', models.UUIDField()),
                ('request_digest', models.CharField(max_length=64)),
                ('result_json', models.JSONField()),
                ('committed_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={
                'db_table': 'operation_receipt',
            },
        ),
        migrations.CreateModel(
            name='UserProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('focus_mode', models.BooleanField(default=False)),
                ('muted', models.BooleanField(default=False)),
            ],
            options={
                'db_table': 'user_profile',
            },
        ),
        migrations.CreateModel(
            name='Task',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.TextField()),
                ('planned_on', models.DateField()),
                ('start_time', models.TimeField(blank=True, null=True)),
                ('is_fixed', models.BooleanField(default=False)),
                ('preferred_from', models.DateTimeField(blank=True, null=True)),
                ('preferred_until', models.DateTimeField(blank=True, null=True)),
                ('deadline_at', models.DateTimeField(blank=True, null=True)),
                ('duration_min', models.PositiveIntegerField(blank=True, null=True)),
                ('remaining_min', models.PositiveIntegerField(blank=True, null=True)),
                ('importance', models.PositiveSmallIntegerField(blank=True, null=True)),
                ('status', models.CharField(default='open', max_length=7)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('deleted_at', models.DateTimeField(blank=True, null=True)),
                ('version', models.PositiveIntegerField(default=1)),
            ],
            options={
                'db_table': 'task',
            },
        ),
        migrations.CreateModel(
            name='PushSubscription',
            fields=[
                ('owner', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, serialize=False, to='planner.userprofile')),
                ('endpoint', models.TextField(unique=True)),
                ('p256dh', models.TextField()),
                ('auth', models.TextField()),
            ],
            options={
                'db_table': 'push_subscription',
            },
        ),
        migrations.AddConstraint(
            model_name='userprofile',
            constraint=models.CheckConstraint(condition=models.Q(('focus_mode__in', [False, True]), ('muted__in', [False, True])), name='profile_flags'),
        ),
        migrations.AddField(
            model_name='operationreceipt',
            name='owner',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='planner.userprofile'),
        ),
        migrations.CreateModel(
            name='Reminder',
            fields=[
                ('task', models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, primary_key=True, serialize=False, to='planner.task')),
                ('revision', models.PositiveIntegerField(default=1)),
                ('mode', models.CharField(max_length=8)),
                ('lead_min', models.PositiveIntegerField(blank=True, null=True)),
                ('notify_at', models.DateTimeField(blank=True, null=True)),
                ('grace_min', models.PositiveIntegerField(blank=True, null=True)),
                ('snoozed_until', models.DateTimeField(blank=True, null=True)),
                ('state', models.CharField(default='pending', max_length=7)),
            ],
            options={
                'db_table': 'reminder',
            },
        ),
        migrations.AddField(
            model_name='task',
            name='owner',
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to='planner.userprofile'),
        ),
        migrations.AddConstraint(
            model_name='operationreceipt',
            constraint=models.UniqueConstraint(fields=('owner', 'operation_id'), name='operation_once'),
        ),
        migrations.AddIndex(
            model_name='reminder',
            index=models.Index(condition=models.Q(('state', 'pending')), fields=['state', 'task'], name='reminder_to_build'),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(condition=models.Q(('revision__gte', 1)), name='reminder_revision'),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(condition=models.Q(('lead_min__gt', 0)), name='reminder_lead'),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(condition=models.Q(('grace_min__gt', 0)), name='reminder_grace'),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(condition=models.Q(('state__in', ['pending', 'ready', 'error', 'off'])), name='reminder_state'),
        ),
        migrations.AddConstraint(
            model_name='reminder',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('lead_min__isnull', True), ('mode', 'start'), ('notify_at__isnull', True)), models.Q(('grace_min__isnull', True), ('lead_min__isnull', False), ('mode', 'before'), ('notify_at__isnull', True)), models.Q(('grace_min__isnull', True), ('lead_min__isnull', True), ('mode', 'absolute'), ('notify_at__isnull', False)), _connector='OR'), name='reminder_rule'),
        ),
        migrations.AddField(
            model_name='delivery',
            name='reminder',
            field=models.ForeignKey(db_column='task_id', on_delete=django.db.models.deletion.PROTECT, to='planner.reminder'),
        ),
        migrations.AddIndex(
            model_name='task',
            index=models.Index(condition=models.Q(('status', 'deleted'), _negated=True), fields=['owner', 'planned_on', 'start_time', 'id'], name='task_by_day'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=django.db.models.expressions.NegatedExpression(django.db.models.lookups.Exact(django.db.models.functions.text.Trim('title'), '')), name='task_title'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(('is_fixed__in', [False, True])), name='task_fixed'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(('version__gte', 1)), name='task_version'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(('duration_min__gt', 0)), name='task_duration'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(('importance__range', (1, 3))), name='task_importance'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(('preferred_from__lt', models.F('preferred_until'))), name='task_preference'),
        ),
        migrations.AddConstraint(
            model_name='task',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('completed_at__isnull', True), ('deleted_at__isnull', True), ('status', 'open')), models.Q(('completed_at__isnull', False), ('deleted_at__isnull', True), ('status', 'done')), models.Q(('deleted_at__isnull', False), ('status', 'deleted')), _connector='OR'), name='task_status_dates'),
        ),
        migrations.AddIndex(
            model_name='delivery',
            index=models.Index(condition=models.Q(('state', 'waiting')), fields=['due_at'], name='delivery_due'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.UniqueConstraint(fields=('reminder', 'revision', 'stage'), name='delivery_once'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.CheckConstraint(condition=models.Q(('revision__gte', 1)), name='delivery_revision'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.CheckConstraint(condition=models.Q(('stage__in', ['normal', 'important'])), name='delivery_stage'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.CheckConstraint(condition=models.Q(('reason__in', ['start', 'grace', 'before', 'absolute', 'snooze'])), name='delivery_reason'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('channel__isnull', True), ('claimed_at__isnull', True), ('state__in', ['waiting', 'cancelled'])), models.Q(('channel__in', ['foreground', 'push']), ('channel__isnull', False), ('claimed_at__isnull', False), ('state__in', ['sending', 'accepted', 'failed', 'unknown'])), _connector='OR'), name='delivery_claim'),
        ),
        migrations.AddConstraint(
            model_name='delivery',
            constraint=models.CheckConstraint(condition=models.Q(models.Q(('accepted_at__isnull', False), ('state', 'accepted')), models.Q(models.Q(('state', 'accepted'), _negated=True), ('accepted_at__isnull', True)), _connector='OR'), name='delivery_accepted'),
        ),
    ]
