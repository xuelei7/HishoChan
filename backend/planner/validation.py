"""APIの値を検証し、日本の予定日・時刻とUTCの絶対日時を区別する。"""

import re
from datetime import date, datetime, time
from uuid import UUID


class ApiError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.data = {"code": code, "message": message}


def invalid(message="変更内容を確認してください。"):
    raise ApiError(422, "invalid_change", message)


def parse_date(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    invalid("日付を確認してください。")


def instant(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    invalid("日時を確認してください。")


def integer(value, minimum=1, maximum=2147483647):
    if type(value) is not int or not minimum <= value <= maximum:
        invalid("数値の範囲を確認してください。")
    return value


def fields(data):
    if not isinstance(data, dict) or not data:
        invalid()
    result = {}
    for key, value in data.items():
        if key == "title":
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                invalid("件名を入力してください。")
            value = value.strip()
        elif key == "planned_on":
            value = parse_date(value)
        elif key == "is_fixed":
            if type(value) is not bool:
                invalid()
        elif key == "start_time":
            if value is not None:
                if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
                    invalid("開始時刻を確認してください。")
                value = time.fromisoformat(value)
        elif key in ("preferred_from", "preferred_until", "deadline_at"):
            if value is not None:
                value = instant(value)
        elif key in ("duration_min", "remaining_min", "importance"):
            if value is not None:
                integer(value, 0 if key == "remaining_min" else 1, 3 if key == "importance" else 2147483647)
        else:
            invalid()
        result[key] = value
    return result


def rule(data):
    if not isinstance(data, dict):
        invalid()
    mode = data.get("mode")
    if mode == "start" and data.keys() <= {"mode", "grace_min"}:
        if "grace_min" in data:
            integer(data["grace_min"])
    elif mode == "before" and data.keys() == {"mode", "lead_min"}:
        integer(data["lead_min"])
    elif mode == "absolute" and data.keys() == {"mode", "notify_at"}:
        data = {**data, "notify_at": instant(data["notify_at"])}
    else:
        invalid("通知条件を確認してください。")
    return data


def envelope(data):
    if (isinstance(data, dict) and data.keys() == {"operation_id", "confirmed", "changes"}
            and data["confirmed"] is True and isinstance(data["changes"], list) and data["changes"]
            and isinstance(data["operation_id"], str)):
        try:
            key = UUID(data["operation_id"])
            if str(key) == data["operation_id"].lower():
                return key
        except ValueError:
            pass
    raise ApiError(400, "bad_request", "操作ID、承認と変更内容を確認してください。")


def change(data, seen):
    if not isinstance(data, dict):
        invalid()
    action = data.get("action")
    if action not in ("create", "update", "complete", "reopen", "delete"):
        invalid()
    required = {"action", "fields"} if action == "create" else {"action", "task_id", "version", "revision"}
    optional = {"fields", "reminder"} if action in ("create", "update") else set()
    if not required <= data.keys() <= required | optional:
        invalid()
    if action == "update" and not optional.intersection(data):
        invalid()
    if action != "create":
        target = integer(data["task_id"], maximum=2**53 - 1)
        if target in seen:
            invalid("同じ予定を二重に変更できません。")
        seen.add(target)
        integer(data["version"])
        if data["revision"] is not None:
            integer(data["revision"])
    parsed = dict(data)
    if "fields" in data:
        parsed["fields"] = fields(data["fields"])
        if action == "create" and not {"title", "planned_on"} <= parsed["fields"].keys():
            invalid("件名と日付は必須です。")
    if "reminder" in data and (data["reminder"] is not None or action == "create"):
        parsed["reminder"] = rule(data["reminder"])
    return parsed
