"""変更案専用の読取処理。確定用の操作IDや保存結果は扱わない。"""

import json
import re
from datetime import datetime, timedelta

from django.utils import timezone

from . import japanese as ja, validation
from .integrations import ollama
from .models import Task
from .validation import ApiError

SUPPORTED = {"title", "planned_on", "start_time", "duration_min", "deadline_at"}


def base(task):
    return {"title": task.title, "planned_on": task.planned_on.isoformat(),
            "start_time": task.start_time.strftime("%H:%M") if task.start_time else None}


def describe(fields):
    return f'{fields["planned_on"]} {fields.get("start_time") or "時刻未定"}　{fields["title"]}'


def local(value):
    return datetime.fromisoformat(value).astimezone(ja.JST)


def preview(changes, tasks):
    """全件を保存APIと同じ形式で検証し、実際に送信する値から案を作る。"""
    seen = set()
    rows = []
    for change in changes:
        validation.change(change, seen)
        action = change["action"]
        patch = change.get("fields", {})
        if patch.keys() - SUPPORTED or action == "reopen":
            validation.invalid()
        task = None
        previous = {}
        if action != "create":
            task = tasks.filter(pk=change["task_id"]).select_related("reminder").first()
            if not task or task.status != "open" or task.version != change["version"] or (
                getattr(getattr(task, "reminder", None), "revision", None) != change["revision"]
            ):
                raise ApiError(409, "version_conflict", "予定が変わりました。案を取り消して最新の予定を確認してください。")
            previous = base(task)
        current = {**previous, **patch}
        rule = change.get("reminder")
        if rule is None and "reminder" in change:
            validation.invalid()
        if not rule and task and action == "update":
            existing = getattr(task, "reminder", None)
            if existing and existing.state != "off":
                rule = {"mode": existing.mode, "lead_min": existing.lead_min,
                        "notify_at": existing.notify_at.isoformat() if existing.notify_at else None}
        label = {"create": "追加", "update": "変更", "complete": "完了", "delete": "削除"}[action]
        message = label + "　"
        if action == "update":
            message += describe(previous) + " → "
        message += describe(current)
        if patch.get("duration_min"):
            message += f'（{patch["duration_min"]}分）'
        if patch.get("deadline_at"):
            message += "　期限 " + local(patch["deadline_at"]).strftime("%m/%d %H:%M")
        if rule:
            if rule["mode"] == "absolute":
                at = local(rule["notify_at"])
            else:
                if not current.get("start_time"):
                    raise ja.Ask(f'「{current["title"]}」の開始時刻は何時ですか？')
                at = local(ja.absolute(current["planned_on"], current["start_time"]))
                at -= timedelta(minutes=rule.get("lead_min") or 0)
            message += "　通知 " + at.strftime("%H:%M" if at.date().isoformat() == current["planned_on"] else "%m/%d %H:%M")
        rows.append((current, message))
    return rows


def locate(subject, text, tasks, day, draft, rows):
    # 「朝の散歩」の「朝」は対象の絞り込みに使い、変更後の時刻とは区別する。
    period = re.search(r"(朝|午前|午後|夕方|夜)の", text)
    name = re.sub(r"^(朝|午前|午後|夕方|夜)の", "", subject).strip()
    if not name or name in ("予定", "全部", "すべて", "これ", "それ"):
        raise ja.Ask("どの予定ですか？ 件名を教えてください。")

    def matches(fields):
        if name not in fields["title"]:
            return False
        if not period:
            return True
        start = fields.get("start_time")
        return start and (start < "12:00") == (period[1] in ("朝", "午前"))

    candidates = [(change, fields) for change, (fields, _) in zip(draft, rows)
                  if matches(fields) and (not ja.DAY.search(text) or fields["planned_on"] == str(day))]
    keys = {item.get("task_id") for item in draft}
    for task in tasks.filter(status="open", title__contains=name).on_day(day).select_related("reminder"):
        fields = base(task)
        if task.pk not in keys and matches(fields):
            candidates.append(({"task_id": task.pk, "version": task.version,
                                "revision": getattr(getattr(task, "reminder", None), "revision", None)}, fields))
    if not candidates:
        raise ja.Ask(f'「{name}」が見つかりません。対象の日付と件名を教えてください。')
    if len(candidates) > 1:
        options = "、".join(describe(fields) for _, fields in candidates[:5])
        raise ja.Ask(f"{options} のどの予定ですか？")
    return candidates[0]


def make_change(text, item, day, tasks, draft, rows):
    subject = item["subject"].strip()
    prefix = ja.DAY.match(subject)
    if prefix:
        subject = subject[prefix.end():].removeprefix("の").strip()
    action = item["action"]
    if not subject or subject not in text or ja.CLOCK.search(subject) or ja.DAY.search(subject):
        raise ja.Ask("用事の件名を教えてください。")
    # モデルの分類だけでは既存の予定を完了・削除させない。
    if ja.DELETED.search(text) and ja.COMPLETED.search(text):
        raise ja.Ask("完了と削除のどちらにしますか？")
    if ja.DELETED.search(text):
        action = "delete"
    elif ja.COMPLETED.search(text):
        action = "complete"
    elif action in ("delete", "complete", "clarify", "schedule"):
        raise ja.Ask("どの予定をどうしたいか、もう少し詳しく教えてください。")
    elif ja.UPDATED.search(text) or (draft and any(subject in fields["title"] for fields, _ in rows)):
        action = "update"
    elif "追加" in text or (ja.CLOCK.match(ja.DAY.sub("", text)) and not draft):
        action = "create"
    if action != "create":
        change, current = locate(subject, text, tasks, day, draft, rows)
        if action in ("delete", "complete"):
            if "action" in change:
                raise ja.Ask("その予定は提案中です。先に案を確定するか、取り消してください。")
            draft.append({**change, "action": action})
            return
        if change.get("action") in ("delete", "complete"):
            raise ja.Ask("今の案を取り消してから、変更を依頼してください。")
        if "action" not in change:
            change["action"] = "update"
            draft.append(change)
        day = current["planned_on"]
    else:
        change = {"action": "create", "fields": {"title": subject, "planned_on": str(day), "start_time": None}}
        draft.append(change)
    fields, reminder = ja.extract_times(text, day)
    if action == "update" and not fields and not reminder:
        raise ja.Ask("変更後の時刻を教えてください。")
    if fields:
        change.setdefault("fields", {}).update(fields)
    if reminder:
        change["reminder"] = reminder


def respond(text, draft, today, tasks):
    parts = ja.split(text)
    days = [ja.day_of(part, today) for part in parts]
    rows = preview(draft, tasks)
    items = ollama.extract(parts, [message for _, message in rows])
    if len(parts) == 1 and (re.search(r"予定(は|を教え|を確認|を見せ)|^おはよう", text)
                            or (items[0]["action"] == "schedule" and not ja.NOTICE.search(text))):
        day = days[0] or today
        lines = [describe(base(task)) + ("（完了）" if task.status == "done" else "") for task in tasks.on_day(day)]
        return {"kind": "answer", "message": "\n".join(lines) or f"{day}の予定はありません。"}
    for part, day, item in zip(parts, days, items):
        if not day and any(days):
            if len(set(days) - {None}) != 1 or "も" not in part:
                raise ja.Ask("それぞれの用事の日付を教えてください。")
            day = next(d for d in days if d)
        make_change(part, item, day or today, tasks, draft, rows)
    if len(draft) > 12:
        raise ja.Ask("いったん今の案を確定するか、取り消してください。")
    lines = [message for _, message in preview(draft, tasks)]
    return {"kind": "proposal", "message": "\n".join(lines), "changes": draft}


def propose(owner, data):
    if (not isinstance(data, dict) or data.keys() - {"text", "draft", "context"}
            or not isinstance(data.get("text"), str) or not 0 < len(data["text"].strip()) <= 500
            or not isinstance(data.get("draft", []), list) or not 0 < len(data.get("draft", [None])) <= 12
            or not isinstance(data.get("context", ""), str) or len(data.get("context", "")) > 2000):
        raise ApiError(400, "bad_request", "入力と変更案を確認してください。")
    text = data["text"].strip()
    today = timezone.localdate()
    try:
        if "context" in data:
            context = json.loads(data["context"])
            if not isinstance(context, dict) or not isinstance(context.get("text"), str):
                validation.invalid()
            if context.get("day") != today.isoformat():
                return {"kind": "answer", "message": "日付が変わりました。日付を指定してもう一度入力してください。"}
            original = context["text"]
            if re.fullmatch(r"(朝|夕方|夜|午前|午後)(のほう|の方)?", text):
                text = text[:2].split("の")[0] + "の" + original
            elif ja.CLOCK.fullmatch(text) and not ja.CLOCK.search(original):
                text = original.rstrip("。") + " " + text
        if re.search(r"[「『\"“].*?(削除|消して|完了|変更).*?[」』\"”]", text):
            raise ja.Ask("引用の中の指示は実行できません。用事の件名と日時を教えてください。")
        return respond(text, data.get("draft", []), today, Task.objects.for_owner(owner))
    except ja.Ask as question:
        return {"kind": "question", "message": str(question)}
