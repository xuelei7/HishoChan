"""日本語の原文から日時を読み取る。解釈が一意でなければ予定を作らない。"""

import re
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
DAY = re.compile(r"今日|明後日|あさって|明日|(?:\d{4}年)?\d{1,2}月\d{1,2}日|\d{4}-\d{2}-\d{2}")
CLOCK = re.compile(r"(午前|午後|朝|夕方|夜)?(\d{1,2})(?:時(?!間)(半|\d{1,2}分)?|[:：](\d{2}))")
BEFORE = re.compile(r"(\d+)(分|時間)前")
DURATION = re.compile(r"(\d+)(時間|分)(?!前|後)")
NOTICE = re.compile(r"通知|教えて|知らせ|リマインド")
DELETED = re.compile(r"削除|消して|取り消して|キャンセルして")
COMPLETED = re.compile(r"終わった|終えた|完了|済ませた|済んだ")
UPDATED = re.compile(r"変更|修正|ずらして|動かして|早めて|遅らせて|にして|やっぱり")


class Ask(Exception):
    pass


def split(text):
    if re.search(r"しない|しなくて|やめて|せず|しません|要らない|不要|じゃない|全部削除|すべて削除|消さない|してない|していない|なかった", text):
        raise Ask("変更したい予定と内容を一つずつ教えてください。")
    if re.search(r"来週|再来|来月|[月火水木金土日]曜|毎日|毎週|昨日|\d+日後|\d+分後|\d+時間後|\d+/\d+", text):
        raise Ask("日付を「明日」や「1月5日」のように、時刻は「10時」のように指定してください。")
    if re.search(r"中に(提出|完了|終)|までにしたい", text):
        raise Ask("期限ですか、それとも希望の時間帯ですか？ 日付と時刻も教えてください。")
    parts = []
    for part in re.split(r"[。！!\n]+|[、,，]\s*(?:あと[、,]?)?(?=(?:今日|明日|朝|午前|午後|夜|\d+時))|それから|そして", text):
        part = part.strip()
        if not part:
            continue
        if parts and (BEFORE.match(part) or re.match(r"^(?:通知|お知らせ|リマインド)は", part)):
            parts[-1] += "。" + part
        else:
            parts.append(part)
    if not parts or len(parts) > 6:
        raise Ask("一度に1〜6件の用事を入力してください。")
    return parts


def day_of(text, today):
    matches = DAY.findall(text)
    if len(matches) > 1:
        raise Ask("予定の日付を一つ指定してください。")
    if not matches:
        return None
    value = matches[0]
    offsets = {"今日": 0, "明日": 1, "明後日": 2, "あさって": 2}
    if value in offsets:
        return today + timedelta(days=offsets[value])
    try:
        if "-" in value:
            return date.fromisoformat(value)
        numbers = [int(n) for n in re.findall(r"\d+", value)]
        if len(numbers) == 3:
            return date(*numbers)
        year = today.year + (tuple(numbers) < (today.month, today.day))
        return date(year, *numbers)
    except ValueError:
        raise Ask("その日付は存在しません。日付を確認してください。") from None


def clock(match):
    part, hour, minute, colon = match.groups()
    hour = int(hour)
    minute = 30 if minute == "半" else int((minute or colon or "0").rstrip("分"))
    if part in ("午後", "夕方", "夜") and hour < 12:
        hour += 12
    elif part == "午前" and hour == 12:
        hour = 0
    if hour >= 24 or minute >= 60 or (part in ("朝", "午前") and hour > 12):
        raise Ask("時刻を0時00分から23時59分の間で教えてください。")
    return f"{hour:02d}:{minute:02d}"


def absolute(day, time):
    when = datetime.fromisoformat(f"{day}T{time}:00+09:00")
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def minutes(match):
    amount = int(match[1]) * (60 if match[2] == "時間" else 1)
    if not 1 <= amount <= 1440:
        raise Ask("時間を1分から24時間の間で教えてください。")
    return amount


def extract_times(text, day):
    times = list(CLOCK.finditer(text))
    before = BEFORE.search(text)
    notice = NOTICE.search(text)
    rule = None
    fields = {}
    if len(times) > 2 or (len(times) == 2 and (not notice or before)):
        raise Ask("用事ごとに開始時刻を一つ指定してください。")
    if before:
        rule = {"mode": "before", "lead_min": minutes(before)}
    elif notice:
        if not times:
            raise Ask("何時にお知らせしますか？")
        rule = {"mode": "absolute", "notify_at": absolute(day, clock(times.pop()))}
    if times:
        time = clock(times[0])
        if "まで" in text or "期限" in text or "締切" in text:
            fields["deadline_at"] = absolute(day, time)
        else:
            fields["start_time"] = time
    elif not rule and re.search(r"期限|締切|まで|午前中|午後に|時半|[一二三四五六七八九十]時", text):
        raise Ask("予定の時刻を「10時」のように数字で教えてください。")
    duration = DURATION.search(CLOCK.sub("", text))
    if duration:
        fields["duration_min"] = minutes(duration)
    return fields, rule
