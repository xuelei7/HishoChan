"""承認済みの変更と操作結果を、同一トランザクションで記録する。"""

import hashlib
import json

from django.db import transaction
from django.utils import timezone

from . import validation
from .models import Delivery, OperationReceipt, Reminder, Task
from .validation import ApiError, invalid


def not_found():
    raise ApiError(404, "not_found", "対象が見つかりません。")


def conflict():
    raise ApiError(409, "version_conflict", "ほかの画面で予定が更新されました。最新の内容を確認してください。")


def update_reminder(task, reminder, change, moved):
    action = change["action"]
    supplied = "reminder" in change
    rule = change.get("reminder")
    if not reminder and not rule:
        return None
    enabled = bool(rule) if supplied else reminder.state != "off" or reminder.resume_on_reopen
    mode = rule["mode"] if rule else reminder.mode
    if enabled and mode != "absolute" and not task.start_time and action != "delete":
        invalid("開始時刻を設定するか、開始基準の通知を解除してください。")
    if not supplied and action == "update" and not (moved and enabled and mode != "absolute"):
        return reminder

    if reminder:
        Delivery.objects.filter(reminder=reminder, state="waiting").update(state="cancelled")
        reminder.revision += 1
    else:
        reminder = Reminder(task=task)
    if rule:
        reminder.mode = mode
        reminder.notify_at = rule.get("notify_at")
        reminder.lead_min = rule.get("lead_min")
        reminder.grace_min = rule.get("grace_min")
    reminder.resume_on_reopen = enabled and task.status == "done"
    reminder.state = "pending" if enabled and task.status == "open" else "off"
    if reminder.state == "off":
        reminder.snoozed_until = None
    reminder.save()
    return reminder


def apply(owner, change, now):
    action = change["action"]
    values = change.get("fields", {})
    reminder = None
    moved = False
    if action == "create":
        task = Task(owner_id=owner, **values)
    else:
        task = Task.objects.for_owner(owner).select_related("reminder").filter(pk=change["task_id"]).first()
        if task is None:
            not_found()
        reminder = getattr(task, "reminder", None)
        if task.version != change["version"] or (reminder.revision if reminder else None) != change["revision"]:
            conflict()
        moved = any(key in values and values[key] != getattr(task, key) for key in ("planned_on", "start_time"))
        if action == "complete":
            if task.status != "open":
                invalid()
            values = {"status": "done", "completed_at": now}
        elif action == "reopen":
            if task.status != "done":
                invalid()
            values = {"status": "open", "completed_at": None}
        elif action == "delete":
            values = {"status": "deleted", "deleted_at": now}
        for key, value in values.items():
            setattr(task, key, value)

    if task.preferred_from and task.preferred_until and task.preferred_from >= task.preferred_until:
        invalid("希望時間帯の終了は開始より後にしてください。")
    if action == "create":
        task.save(force_insert=True)
    else:
        target = Task.objects.for_owner(owner).filter(pk=task.pk, version=task.version)
        task.version += 1
        if target.update(**values, version=task.version) != 1:
            conflict()
    reminder = update_reminder(task, reminder, change, moved)
    codes = {"create": "created", "update": "updated", "complete": "completed",
             "reopen": "reopened", "delete": "deleted"}
    return {
        "task_id": task.pk, "version": task.version, "result": codes[action],
        "revision": reminder.revision if reminder else None,
        "reminder_state": reminder.state if reminder else None,
    }


def commit(owner, data):
    operation_id = validation.envelope(data)
    canonical = json.dumps(data["changes"], sort_keys=True, separators=(",", ":"), allow_nan=False)
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    # SQLite の IMMEDIATE で書き込み権を確保してから再送と版を確認する。
    with transaction.atomic():
        receipts = OperationReceipt.objects.filter(owner_id=owner, operation_id=operation_id)
        prior = receipts.first()
        if prior:
            if prior.request_digest != digest:
                raise ApiError(409, "operation_mismatch", "操作IDが別の変更に使われています。")
            return prior
        results = []
        seen = set()
        now = timezone.now()
        for index, item in enumerate(data["changes"]):
            try:
                results.append(apply(owner, validation.change(item, seen), now))
            except ApiError as error:
                error.data["index"] = index
                raise
        return OperationReceipt.objects.create(
            owner_id=owner, operation_id=operation_id, request_digest=digest, result_json=results,
        )
