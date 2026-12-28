from datetime import date, datetime, time, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase
from django.utils.timezone import localtime

from .models import Delivery, OperationReceipt, PushSubscription, Reminder, Task, UserProfile


DAY = date(2026, 12, 28)
NOW = datetime(2026, 12, 28, 3, 45, tzinfo=timezone.utc)


class PlannerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = UserProfile.objects.get(pk=1)
        cls.other = UserProfile.objects.create()
        cls.walk = Task.objects.create(
            owner=cls.owner, title="散歩", planned_on=DAY, start_time=time(8)
        )

    def test_owner_day_order_and_soft_delete(self):
        tasks = Task.objects.for_owner(self.owner).on_day(DAY)
        unscheduled = Task.objects.create(owner=self.owner, title="洗濯", planned_on=DAY)
        evening = Task.objects.create(
            owner=self.owner, title="散歩", planned_on=DAY, start_time=time(17)
        )
        Task.objects.create(owner=self.other, title="散歩", planned_on=DAY)
        Task.objects.create(owner=self.owner, title="散歩", planned_on=DAY + timedelta(days=1))
        Task.objects.create(
            owner=self.owner, title="削除済み", planned_on=DAY, status="deleted", deleted_at=NOW
        )
        self.assertEqual(list(tasks), [self.walk, evening, unscheduled])
        self.assertIsNone(tasks.get(pk=unscheduled.pk).start_time)
        self.assertFalse(Task.objects.for_owner(self.other).filter(pk=self.walk.pk).exists())

    def test_same_name_and_time_can_be_updated_independently(self):
        second = Task.objects.create(
            owner=self.owner, title="散歩", planned_on=DAY, start_time=time(8)
        )
        tasks = Task.objects.for_owner(self.owner).on_day(DAY)
        self.assertEqual(list(tasks), [self.walk, second])
        self.assertEqual(tasks.filter(pk=self.walk.pk, version=1).update(
            status="done", completed_at=NOW, version=2,
        ), 1)
        self.assertEqual(tasks.filter(pk=self.walk.pk, version=1).update(title="古い変更"), 0)
        self.assertEqual(tasks.get(pk=second.pk).status, "open")

    def test_local_clock_and_absolute_datetime(self):
        self.walk.deadline_at = datetime.fromisoformat("2026-12-29T08:30:00+09:00")
        self.walk.save()
        self.walk.refresh_from_db()
        self.assertEqual(self.walk.planned_on, DAY)
        self.assertEqual(self.walk.start_time, time(8))
        self.assertEqual(self.walk.deadline_at.isoformat(), "2026-12-28T23:30:00+00:00")
        self.assertEqual(localtime(self.walk.deadline_at).date(), DAY + timedelta(days=1))

    def test_invalid_tasks_are_rejected_by_sqlite(self):
        for values in [
            {"title": "   "}, {"duration_min": 0}, {"remaining_min": -1},
            {"importance": 4}, {"version": 0}, {"preferred_from": NOW, "preferred_until": NOW},
            {"status": "done"}, {"status": "deleted"}, {"completed_at": NOW},
            {"deleted_at": NOW}, {"status": "draft"},
        ]:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Task.objects.filter(pk=self.walk.pk).update(**values)

    def test_reminder_rule_and_unique_task(self):
        for values in [
            {"mode": "before"}, {"mode": "absolute"}, {"mode": "start", "lead_min": 5},
            {"mode": "start", "grace_min": 0}, {"mode": "before", "lead_min": 5, "grace_min": 1},
            {"mode": "start", "revision": 0}, {"mode": "start", "state": "unknown"},
        ]:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Reminder.objects.create(task=self.walk, **values)
        reminder = Reminder.objects.create(task=self.walk, mode="before", lead_min=15)
        self.assertEqual(reminder.pk, self.walk.pk)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Reminder.objects.create(task=self.walk, mode="absolute", notify_at=NOW)

    def test_delivery_stage_unique_per_revision(self):
        reminder = Reminder.objects.create(task=self.walk, mode="start", grace_min=10)
        values = dict(reminder=reminder, stage="normal", reason="start", due_at=NOW)
        Delivery.objects.create(**values, revision=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Delivery.objects.create(**values, revision=1)
        Delivery.objects.create(**values, revision=2)
        Delivery.objects.create(
            reminder=reminder, revision=2, stage="important", reason="grace",
            due_at=NOW + timedelta(minutes=10),
        )
        self.assertEqual(Delivery.objects.count(), 3)

    def test_delivery_claim_and_acceptance_fields(self):
        reminder = Reminder.objects.create(task=self.walk, mode="absolute", notify_at=NOW)
        item = Delivery.objects.create(
            reminder=reminder, revision=1, stage="normal", reason="absolute", due_at=NOW
        )
        for values in [
            {"channel": "push"}, {"state": "sending", "claimed_at": NOW},
            {"accepted_at": NOW}, {"state": "accepted", "claimed_at": NOW, "channel": "push"},
            {"state": "sending", "claimed_at": NOW, "channel": "invalid"},
        ]:
            with self.subTest(values=values), self.assertRaises(IntegrityError), transaction.atomic():
                Delivery.objects.filter(pk=item.pk).update(**values)
        Delivery.objects.filter(pk=item.pk).update(
            state="accepted", claimed_at=NOW, channel="foreground", accepted_at=NOW
        )

    def test_one_subscription_per_profile_and_endpoint(self):
        props = dict(endpoint="https://example.invalid/test", p256dh="demo", auth="demo")
        PushSubscription.objects.create(owner=self.owner, **props)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PushSubscription.objects.create(owner=self.other, **props)
        with self.assertRaises(IntegrityError), transaction.atomic():
            PushSubscription.objects.create(owner=self.owner, **{**props, "endpoint": "other"})

    def test_duplicate_receipt_rolls_back_second_batch(self):
        receipt = dict(operation_id=uuid4(), request_digest="a" * 64, result_json=[{"task_id": self.walk.pk}])
        OperationReceipt.objects.create(owner=self.owner, **receipt)
        OperationReceipt.objects.create(owner=self.other, **receipt)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Task.objects.create(owner=self.owner, title="再送分", planned_on=DAY)
            OperationReceipt.objects.create(owner=self.owner, **receipt)
        self.assertEqual(Task.objects.for_owner(self.owner).count(), 1)

    def test_partial_indexes_and_foreign_keys(self):
        with connection.cursor() as cursor:
            cursor.execute("PRAGMA foreign_keys")
            self.assertEqual(cursor.fetchone(), (1,))
            cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND sql LIKE '% WHERE %'")
            indexes = {row[0] for row in cursor.fetchall()}
            self.assertTrue({"task_by_day", "reminder_to_build", "delivery_due"} <= indexes)

    def test_health_only_returns_status(self):
        self.assertEqual(self.client.get("/health/").json(), {"status": "ok"})
        self.assertEqual(self.client.post("/health/").status_code, 405)
        with patch.object(Task.objects, "exists", side_effect=DatabaseError("DB unavailable")):
            response = self.client.get("/health/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
