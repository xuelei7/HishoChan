import uuid

from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Trim
from django.db.models.lookups import Exact


class UserProfile(models.Model):
    focus_mode = models.BooleanField(default=False)
    muted = models.BooleanField(default=False)

    class Meta:
        db_table = "user_profile"
        constraints = [
            models.CheckConstraint(
                condition=Q(focus_mode__in=[False, True], muted__in=[False, True]),
                name="profile_flags",
            ),
        ]


class TaskQuerySet(models.QuerySet):
    def for_owner(self, owner):
        return self.filter(owner=owner).exclude(status="deleted")

    def on_day(self, day):
        return self.filter(planned_on=day).order_by(F("start_time").asc(nulls_last=True), "id")


class Task(models.Model):
    owner = models.ForeignKey(UserProfile, on_delete=models.PROTECT)
    title = models.TextField()
    planned_on = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    is_fixed = models.BooleanField(default=False)
    preferred_from = models.DateTimeField(null=True, blank=True)
    preferred_until = models.DateTimeField(null=True, blank=True)
    deadline_at = models.DateTimeField(null=True, blank=True)
    duration_min = models.PositiveIntegerField(null=True, blank=True)
    remaining_min = models.PositiveIntegerField(null=True, blank=True)
    importance = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=7, default="open")
    completed_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)
    objects = TaskQuerySet.as_manager()

    class Meta:
        db_table = "task"
        indexes = [
            models.Index(
                fields=["owner", "planned_on", "start_time", "id"],
                condition=~Q(status="deleted"), name="task_by_day",
            ),
        ]
        constraints = [
            models.CheckConstraint(condition=~Exact(Trim("title"), ""), name="task_title"),
            models.CheckConstraint(condition=Q(is_fixed__in=[False, True]), name="task_fixed"),
            models.CheckConstraint(condition=Q(version__gte=1), name="task_version"),
            models.CheckConstraint(condition=Q(duration_min__gt=0), name="task_duration"),
            models.CheckConstraint(condition=Q(importance__range=(1, 3)), name="task_importance"),
            models.CheckConstraint(
                condition=Q(preferred_from__lt=F("preferred_until")), name="task_preference",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="open", completed_at__isnull=True, deleted_at__isnull=True)
                    | Q(status="done", completed_at__isnull=False, deleted_at__isnull=True)
                    | Q(status="deleted", deleted_at__isnull=False)
                ),
                name="task_status_dates",
            ),
        ]


class Reminder(models.Model):
    task = models.OneToOneField(Task, primary_key=True, on_delete=models.PROTECT)
    revision = models.PositiveIntegerField(default=1)
    mode = models.CharField(max_length=8)
    lead_min = models.PositiveIntegerField(null=True, blank=True)
    notify_at = models.DateTimeField(null=True, blank=True)
    grace_min = models.PositiveIntegerField(null=True, blank=True)
    snoozed_until = models.DateTimeField(null=True, blank=True)
    state = models.CharField(max_length=7, default="pending")
    # 完了による停止と、本人が通知を解除した場合を区別する。
    resume_on_reopen = models.BooleanField(default=False)

    class Meta:
        db_table = "reminder"
        indexes = [
            models.Index(fields=["state", "task"], condition=Q(state="pending"),
                         name="reminder_to_build"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(revision__gte=1), name="reminder_revision"),
            models.CheckConstraint(condition=Q(lead_min__gt=0), name="reminder_lead"),
            models.CheckConstraint(condition=Q(grace_min__gt=0), name="reminder_grace"),
            models.CheckConstraint(
                condition=Q(state__in=["pending", "ready", "error", "off"]), name="reminder_state",
            ),
            models.CheckConstraint(
                condition=(
                    Q(mode="start", lead_min__isnull=True, notify_at__isnull=True)
                    | Q(mode="before", lead_min__isnull=False, notify_at__isnull=True, grace_min__isnull=True)
                    | Q(mode="absolute", lead_min__isnull=True, notify_at__isnull=False, grace_min__isnull=True)
                ),
                name="reminder_rule",
            ),
        ]


class Delivery(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reminder = models.ForeignKey(Reminder, db_column="task_id", on_delete=models.PROTECT)
    revision = models.PositiveIntegerField()
    stage = models.CharField(max_length=9)
    reason = models.CharField(max_length=8)
    due_at = models.DateTimeField()
    state = models.CharField(max_length=9, default="waiting")
    channel = models.CharField(max_length=10, null=True, blank=True)
    claimed_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "delivery"
        indexes = [
            models.Index(fields=["due_at"], condition=Q(state="waiting"), name="delivery_due"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["reminder", "revision", "stage"], name="delivery_once"),
            models.CheckConstraint(condition=Q(revision__gte=1), name="delivery_revision"),
            models.CheckConstraint(condition=Q(stage__in=["normal", "important"]), name="delivery_stage"),
            models.CheckConstraint(
                condition=Q(reason__in=["start", "grace", "before", "absolute", "snooze"]),
                name="delivery_reason",
            ),
            models.CheckConstraint(
                condition=(
                    Q(state__in=["waiting", "cancelled"], channel__isnull=True, claimed_at__isnull=True)
                    | Q(state__in=["sending", "accepted", "failed", "unknown"],
                        channel__isnull=False, channel__in=["foreground", "push"], claimed_at__isnull=False)
                ),
                name="delivery_claim",
            ),
            models.CheckConstraint(
                condition=(
                    Q(state="accepted", accepted_at__isnull=False)
                    | (~Q(state="accepted") & Q(accepted_at__isnull=True))
                ),
                name="delivery_accepted",
            ),
        ]


class PushSubscription(models.Model):
    owner = models.OneToOneField(UserProfile, primary_key=True, on_delete=models.CASCADE)
    endpoint = models.TextField(unique=True)
    p256dh = models.TextField()
    auth = models.TextField()

    class Meta:
        db_table = "push_subscription"


class OperationReceipt(models.Model):
    owner = models.ForeignKey(UserProfile, on_delete=models.PROTECT)
    operation_id = models.UUIDField()
    request_digest = models.CharField(max_length=64)
    result_json = models.JSONField()
    committed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "operation_receipt"
        constraints = [
            models.UniqueConstraint(fields=["owner", "operation_id"], name="operation_once"),
        ]
