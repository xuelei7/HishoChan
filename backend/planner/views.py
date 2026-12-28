import json
from functools import wraps

from django.db import DatabaseError
from django.db.models import OuterRef, Subquery
from django.http import HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from . import changes, proposals, validation
from .models import Delivery, OperationReceipt, PushSubscription, Task, UserProfile
from .validation import ApiError

# 認証導入まではローカルのデモ用利用者に限定する。
DEMO_OWNER = 1
PROPOSAL_MAX_BYTES = 32 * 1024


@require_safe
def health(request):
    """起動確認。タスクの内容や件数は応答に含めない。"""
    try:
        Task.objects.exists()
    except DatabaseError:
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})


def json_body(request, *, max_bytes=None):
    if request.content_type != "application/json":
        raise ApiError(400, "bad_request", "JSON形式で送信してください。")
    if max_bytes is not None and len(request.body) > max_bytes:
        raise ApiError(400, "bad_request", "入力形式または文字数を確認してください。")
    try:
        return json.loads(request.body)
    except (ValueError, RecursionError):
        raise ApiError(400, "bad_request", "入力形式を確認してください。") from None


def api(view):
    @never_cache
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            if "owner_id" in request.GET:
                raise ApiError(400, "bad_request", "利用者は指定できません。")
            data = view(request, *args, **kwargs)
            if data is None:
                return HttpResponse(status=204)
            return JsonResponse(data, safe=not isinstance(data, list))
        except ApiError as error:
            return JsonResponse(error.data, status=error.status)
        except DatabaseError:
            return JsonResponse({"code": "unavailable", "message": "データベースに接続できません。"}, status=503)
    return wrapped


@require_http_methods(["GET", "PUT"])
@ensure_csrf_cookie
@api
def settings(request):
    profiles = UserProfile.objects.filter(pk=DEMO_OWNER)
    if request.method == "GET":
        profile = profiles.first()
        if not profile:
            changes.not_found()
        return {
            "focus_mode": profile.focus_mode, "muted": profile.muted,
            "subscribed": PushSubscription.objects.filter(owner_id=DEMO_OWNER).exists(),
        }
    data = json_body(request)
    if (not isinstance(data, dict) or data.keys() != {"muted", "focus_mode"}
            or any(type(value) is not bool for value in data.values())):
        raise ApiError(400, "bad_request", "消音と集中モードの設定を確認してください。")
    if profiles.update(**data) != 1:
        changes.not_found()


def utc(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z") if value else None


def task_data(task):
    fields = {
        "title": task.title, "planned_on": task.planned_on.isoformat(),
        "start_time": task.start_time.strftime("%H:%M") if task.start_time else None,
        "is_fixed": task.is_fixed, "preferred_from": utc(task.preferred_from),
        "preferred_until": utc(task.preferred_until), "deadline_at": utc(task.deadline_at),
        "duration_min": task.duration_min, "remaining_min": task.remaining_min, "importance": task.importance,
    }
    item = getattr(task, "reminder", None)
    reminder = None
    if item:
        rule = {"mode": item.mode}
        if item.lead_min:
            rule["lead_min"] = item.lead_min
        if item.grace_min:
            rule["grace_min"] = item.grace_min
        if item.notify_at:
            rule["notify_at"] = utc(item.notify_at)
        reminder = {
            "revision": item.revision, "state": item.state, "rule": rule,
            "snoozed_until": utc(item.snoozed_until), "next_due_at": utc(task.next_due),
            "resume_on_reopen": item.resume_on_reopen,
        }
    return {"task_id": task.pk, "version": task.version, "fields": fields, "status": task.status,
            "completed_at": utc(task.completed_at), "reminder": reminder}


def visible_tasks():
    waiting = Delivery.objects.filter(
        reminder_id=OuterRef("pk"), revision=OuterRef("reminder__revision"),
        state="waiting", reminder__state="ready", reminder__task__status="open",
    ).order_by("due_at")
    return Task.objects.for_owner(DEMO_OWNER).select_related("reminder").annotate(
        next_due=Subquery(waiting.values("due_at")[:1])
    )


@require_safe
@ensure_csrf_cookie
@api
def tasks(request):
    status = request.GET.get("status", "all")
    if status not in ("open", "done", "all") or "date" not in request.GET:
        raise ApiError(400, "bad_request", "日付と状態を確認してください。")
    rows = visible_tasks().on_day(validation.parse_date(request.GET["date"]))
    if status != "all":
        rows = rows.filter(status=status)
    return [task_data(row) for row in rows]


@require_safe
@api
def task_detail(request, task_id):
    if task_id > 2**53 - 1:
        changes.not_found()
    task = visible_tasks().filter(pk=task_id).first()
    if task is None:
        changes.not_found()
    return task_data(task)


def receipt_data(receipt):
    return {"operation_id": str(receipt.operation_id), "results": receipt.result_json}


@require_safe
@api
def operation(request, operation_id):
    receipt = OperationReceipt.objects.filter(owner_id=DEMO_OWNER, operation_id=operation_id).first()
    if not receipt:
        changes.not_found()
    return receipt_data(receipt)


@require_POST
@api
def proposal(request):
    data = json_body(request, max_bytes=PROPOSAL_MAX_BYTES)
    try:
        return proposals.propose(DEMO_OWNER, data)
    except (ValueError, RecursionError, OverflowError):
        raise ApiError(400, "bad_request", "入力形式を確認してください。") from None


@require_POST
@api
def task_changes(request):
    data = json_body(request)
    try:
        return receipt_data(changes.commit(DEMO_OWNER, data))
    except (ValueError, RecursionError):
        raise ApiError(400, "bad_request", "入力形式を確認してください。") from None


def csrf_failure(request, reason=""):
    return JsonResponse(
        {"code": "forbidden", "message": "送信元を確認できません。予定を再取得してください。"},
        status=403,
    )
