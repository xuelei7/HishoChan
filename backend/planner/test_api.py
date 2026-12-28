from datetime import time
from uuid import uuid4

from django.test import Client, TestCase
from django.utils import timezone

from .models import Delivery, OperationReceipt, Reminder, Task, UserProfile

DAY = "2026-12-28"
LIST = "/api/v1/tasks/?date=" + DAY
WRITE = "/api/v1/task-changes/"
CREATE = {"action": "create", "fields": {"title": "散歩", "planned_on": DAY, "start_time": "08:00"}}


def target(task, action, revision=None, **values):
    return dict(action=action, version=task.version, revision=revision, task_id=task.pk, **values)


class TaskApiTests(TestCase):
    def setUp(self):
        self.task = Task.objects.create(owner_id=1, **CREATE["fields"])
        self.other = UserProfile.objects.create()
        self.foreign = Task.objects.create(owner=self.other, **CREATE["fields"])

    def commit(self, *changes, key=None, **extra):
        data = dict(operation_id=key or str(uuid4()), confirmed=True, changes=list(changes))
        return self.client.post(WRITE, {**data, **extra}, content_type="application/json")

    def test_csrf(self):
        self.client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.commit(CREATE).status_code, 403)
        token = self.client.get(LIST).cookies["csrftoken"].value
        data = dict(operation_id=str(uuid4()), confirmed=True, changes=[CREATE])
        response = self.client.post(WRITE, data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)

    def test_read_scope_and_order(self):
        untimed = Task.objects.create(owner_id=1, title="洗濯", planned_on=DAY)
        rows = self.client.get(LIST).json()
        self.assertEqual([r["task_id"] for r in rows], [self.task.pk, untimed.pk])
        self.assertEqual(rows[0]["fields"]["start_time"], "08:00")
        self.assertIsNone(rows[1]["fields"]["start_time"])
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task.pk}/").json(), rows[0])
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.foreign.pk}/").status_code, 404)
        self.assertEqual(self.commit(target(self.foreign, "delete")).status_code, 404)
        self.assertEqual(self.client.get(LIST + "&owner_id=1").status_code, 400)
        self.assertEqual(self.client.get(LIST + "&status=done").json(), [])

    def test_approval_required_and_input_validated(self):
        for extra in [{"confirmed": False}, {"confirmed": 1}, {"owner_id": 1}, {"operation_id": "abc"}]:
            self.assertEqual(self.commit(CREATE, **extra).status_code, 400)
        self.assertEqual(self.commit().status_code, 400)
        for fields in [{"title": "　"}, {"planned_on": "2026-02-29"}, {"start_time": "24:00"},
                       {"duration_min": True}, {"owner_id": 2}, {"importance": 4},
                       {"deadline_at": "2026-12-28T08:00:00+09:00"}]:
            bad = {**CREATE, "fields": {**CREATE["fields"], **fields}}
            self.assertEqual(self.commit(bad).status_code, 422)
        self.assertEqual(self.commit(target(self.task, "complete"), target(self.task, "delete")).status_code, 422)
        self.assertEqual(Task.objects.for_owner(1).count(), 1)
        self.assertFalse(OperationReceipt.objects.exists())

    def test_retry_before_checking_versions_and_receipt_scope(self):
        key = str(uuid4())
        update = target(self.task, "update", fields={"start_time": "08:30"})
        first = self.commit(update, CREATE, key=key)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.commit(dict(reversed(list(update.items()))), CREATE, key=key).json(), first.json())
        self.assertEqual(self.client.get(f"/api/v1/operations/{key}/").json(), first.json())
        self.assertEqual(self.commit(CREATE, key=key).json()["code"], "operation_mismatch")
        self.assertEqual(Task.objects.for_owner(1).count(), 2)
        self.task.refresh_from_db()
        self.assertEqual((self.task.version, self.task.start_time), (2, time(8, 30)))
        self.assertNotIn("散歩", str(first.json()))
        OperationReceipt.objects.update(owner=self.other)
        self.assertEqual(self.client.get(f"/api/v1/operations/{key}/").status_code, 404)

    def test_conflicting_second_item_rolls_back_change_and_reminder(self):
        first = {**CREATE, "reminder": {"mode": "before", "lead_min": 15}}
        second = target(self.task, "complete")
        second["version"] = 2
        response = self.commit(first, second)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["index"], 1)
        self.assertEqual(Task.objects.for_owner(1).count(), 1)
        self.assertFalse(Reminder.objects.exists())
        self.assertFalse(OperationReceipt.objects.exists())

    def test_reminder_revision_and_lifecycle(self):
        reminder = Reminder.objects.create(task=self.task, mode="start", state="ready")
        delivery = Delivery.objects.create(
            reminder=reminder, revision=1, stage="normal", reason="start", due_at=timezone.now()
        )
        self.assertIsNotNone(self.client.get(LIST).json()[0]["reminder"]["next_due_at"])
        self.assertEqual(self.commit(target(self.task, "complete")).status_code, 409)
        self.assertEqual(self.commit(target(self.task, "update", 1, fields={"start_time": None})).status_code, 422)
        self.assertEqual(self.commit(target(self.task, "complete", 1)).status_code, 200)
        delivery.refresh_from_db()
        self.assertEqual(delivery.state, "cancelled")
        self.task.refresh_from_db()
        self.assertEqual(self.client.get(LIST + "&status=done").json()[0]["reminder"]["state"], "off")
        self.assertEqual(self.commit(target(self.task, "reopen", 2)).json()["results"][0]["reminder_state"], "pending")
        self.task.refresh_from_db()
        self.assertEqual(self.commit(target(self.task, "delete", 3)).status_code, 200)
        self.assertEqual(self.client.get(LIST).json(), [])
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task.pk}/").status_code, 404)

    def test_disabled_reminder_stays_off_after_reopen(self):
        Reminder.objects.create(task=self.task, mode="start")
        for revision, action, options in [(1, "update", {"reminder": None}), (2, "complete", {}), (3, "reopen", {})]:
            response = self.commit(target(self.task, action, revision, **options))
            self.assertEqual(response.json()["results"][0]["reminder_state"], "off")
            self.task.refresh_from_db()

    def test_absolute_notification_and_move(self):
        rule = {"mode": "absolute", "notify_at": "2026-12-27T23:00:00Z"}
        result = self.commit(target(self.task, "update", fields={"planned_on": "2026-12-29"}, reminder=rule))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get(LIST).json(), [])
        row = self.client.get("/api/v1/tasks/?date=2026-12-29").json()[0]
        self.assertEqual(row["reminder"]["rule"], rule)


class SettingsTests(TestCase):
    url = "/api/v1/settings/"

    def test_settings_are_scoped_and_csrf_protected(self):
        client = Client(enforce_csrf_checks=True)
        other = UserProfile.objects.create()
        data = {"muted": True, "focus_mode": True}
        response = client.get(self.url)
        self.assertEqual(response.json(), {"muted": False, "focus_mode": False, "subscribed": False})
        self.assertEqual(client.put(self.url, data, content_type="application/json").status_code, 403)
        response = client.put(self.url, data, content_type="application/json",
                              HTTP_X_CSRFTOKEN=response.cookies["csrftoken"].value)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assertEqual(client.get(self.url).json(), {**data, "subscribed": False})
        other.refresh_from_db()
        self.assertFalse(other.muted)

    def test_invalid_settings_do_not_change_profile(self):
        for data in [{"muted": True}, {"muted": 1, "focus_mode": False},
                     {"muted": True, "focus_mode": False, "owner_id": 1}]:
            result = self.client.put(self.url, data, content_type="application/json")
            self.assertEqual(result.status_code, 400)
        self.assertFalse(self.client.get(self.url).json()["muted"])
