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


def active_rule(task):
    existing = getattr(task, "reminder", None)
    if existing and existing.state != "off":
        return {"mode": existing.mode, "lead_min": existing.lead_min,
                "notify_at": existing.notify_at.isoformat() if existing.notify_at else None}


def notification(current, rule):
    if rule:
        if rule["mode"] == "absolute":
            at = local(rule["notify_at"])
        else:
            if not current.get("start_time"):
                raise ja.Ask(f'「{current["title"]}」の開始時刻は何時ですか？')
            at = local(ja.absolute(current["planned_on"], current["start_time"]))
            at -= timedelta(minutes=rule.get("lead_min") or 0)
        return "　通知 " + at.strftime("%H:%M" if at.date().isoformat() == current["planned_on"] else "%m/%d %H:%M")
    return ""


def schedule(tasks, day):
    lines = []
    for task in tasks.on_day(day).select_related("reminder"):
        fields = base(task)
        detail = "（完了）" if task.status == "done" else notification(fields, active_rule(task))
        lines.append(describe(fields) + detail)
    return {"kind": "answer", "message": "\n".join(lines) or f"{day}の予定はありません。"}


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
            rule = active_rule(task)
        label = {"create": "追加", "update": "変更", "complete": "完了", "delete": "削除"}[action]
        message = label + "　"
        if action == "update":
            message += describe(previous) + " → "
        message += describe(current)
        if patch.get("duration_min"):
            message += f'（{patch["duration_min"]}分）'
        if patch.get("deadline_at"):
            message += "　期限 " + local(patch["deadline_at"]).strftime("%m/%d %H:%M")
        message += notification(current, rule)
        rows.append((current, message))
    return rows


def locate(subject, text, tasks, day, draft, rows, target_time):
    # 「朝の散歩」の「朝」は対象の絞り込みに使い、変更後の時刻とは区別する。
    period = re.search(r"(朝|午前|午後|夕方|夜)の", text)
    name = re.sub(r"^(朝|午前|午後|夕方|夜)の", "", subject).strip()
    if not name or name in ("予定", "全部", "すべて", "これ", "それ"):
        raise ja.Ask("どの予定ですか？ 件名を教えてください。")

    def matches(fields):
        if name not in fields["title"]:
            return False
        if target_time and fields.get("start_time") != target_time:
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


def make_change(text, item, day, tasks, draft, rows, target_time):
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
        if action in ("delete", "complete") and (time := ja.CLOCK.search(text)):
            if len(ja.CLOCK.findall(text)) > 1 or (target_time and target_time != ja.clock(time)):
                raise ja.Ask("対象の予定の時刻を一つ指定してください。")
            target_time = ja.clock(time)
        change, current = locate(subject, text, tasks, day, draft, rows, target_time)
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


def respond(text, draft, today, tasks, target_time=None):
    parts = ja.split(text)
    days = [ja.day_of(part, today) for part in parts]
    rows = preview(draft, tasks)
    if len(parts) == 1 and ja.SCHEDULE.fullmatch(text):
        return schedule(tasks, days[0] or today)

    # 定型の訂正では、モデルが件名に日時まで含めてしまうのを避ける。
    correction = ja.CORRECTION.fullmatch(text) if draft and len(parts) == 1 else None
    if correction and not correction["title"]:
        if (len(draft) != 1 or draft[0]["action"] not in ("create", "update")
                or (days[0] and str(days[0]) != rows[0][0]["planned_on"])):
            raise ja.Ask("時刻を変える予定の件名と変更後の時刻を教えてください。")
        if not rows[0][0].get("start_time"):
            raise ja.Ask("開始時刻・期限・通知のどれを変えますか？ 件名と一緒に教えてください。")
        time = ja.clock(ja.CLOCK.fullmatch(correction["time"]))
        draft[0].setdefault("fields", {})["start_time"] = time
        return proposal(draft, tasks)
    if correction and any(correction["title"] in fields["title"] for fields, _ in rows):
        items = [{"action": "update", "subject": correction["title"]}]
    else:
        items = ollama.extract(parts, [message for _, message in rows])
    if len(parts) == 1 and items[0]["action"] == "schedule" and not ja.NOTICE.search(text):
        return schedule(tasks, days[0] or today)
    for part, day, item in zip(parts, days, items):
        if not day and any(days):
            if (not days[0] or len(set(days) - {None}) != 1
                    or not ("も" in part or ja.CLOCK.match(part))):
                raise ja.Ask("それぞれの用事の日付を教えてください。")
            day = days[0]
        make_change(part, item, day or today, tasks, draft, rows, target_time)
    return proposal(draft, tasks)


def proposal(draft, tasks):
    if len(draft) > 12:
        raise ja.Ask("いったん今の案を確定するか、取り消してください。")
    lines = [message for _, message in preview(draft, tasks)]
    return {"kind": "proposal", "message": "\n".join(lines), "changes": draft}


def followup(text, encoded, today):
    """直前の質問に対する短い返答だけを元の依頼と結び付ける。"""
    try:
        context = json.loads(encoded)
    except (ValueError, RecursionError):
        validation.invalid()
    if (not isinstance(context, dict) or not isinstance(context.get("text"), str)
            or not 0 < len(context["text"].strip()) <= 500):
        validation.invalid()
    if context.get("day") != today.isoformat():
        return None, None
    target_time = None
    original = ja.normalize(context["text"])
    short = re.sub(r"(?:です|でお願いします)?[。！!]*$", "", text).strip()
    choice = re.sub(r"の(?:ほう|方)$", "", short)
    if re.fullmatch(ja.PERIOD, choice):
        text = choice + "の" + original
    elif match := ja.CLOCK.fullmatch(choice):
        if len(ja.split(original)) != 1:
            raise ja.Ask("補足する用事を日付・件名と一緒に教えてください。")
        if choice != short or ja.DELETED.search(original) or ja.COMPLETED.search(original):
            target_time = ja.clock(match)
            text = original
        elif not ja.CLOCK.search(original):
            text = original.rstrip("。") + " " + choice
        else:
            raise ja.Ask("元の時刻には「のほう」を付けるか、件名と新しい時刻を教えてください。")
    return text, target_time


def propose(owner, data):
    if (not isinstance(data, dict) or data.keys() - {"text", "draft", "context"}
            or not isinstance(data.get("text"), str) or not 0 < len(data["text"].strip()) <= 500
            or not isinstance(data.get("draft", []), list) or not 0 < len(data.get("draft", [None])) <= 12
            or not isinstance(data.get("context", ""), str) or len(data.get("context", "")) > 2000):
        raise ApiError(400, "bad_request", "入力と変更案を確認してください。")
    today = timezone.localdate()
    try:
        text = ja.normalize(data["text"])
        target_time = None
        if "context" in data:
            text, target_time = followup(text, data["context"], today)
            if text is None:
                return {"kind": "answer", "message": "日付が変わりました。日付を指定してもう一度入力してください。"}
        if re.search(r"[「『\"“].*?(削除|消して|完了|変更).*?[」』\"”]", text):
            raise ja.Ask("引用の中の指示は実行できません。用事の件名と日時を教えてください。")
        return respond(text, data.get("draft", []), today, Task.objects.for_owner(owner), target_time)
    except ja.Ask as question:
        return {"kind": "question", "message": str(question)}
