"""実モデルでの回帰確認。通常のテストには含めず、テストDBと架空の入力だけを使う。"""

import json
from datetime import date
from time import monotonic
from unittest.mock import patch

from django.conf import settings
from django.test import TestCase

from .models import OperationReceipt, Task

TODAY = "2026-12-28"
TOMORROW = "2026-12-29"


def add(title, start, day=TOMORROW, duration=None, **extra):
    fields = {"title": title, "planned_on": day, "start_time": start}
    if duration:
        fields["duration_min"] = duration
    return {"action": "create", "fields": fields, **extra}


class LocalModelEvaluation(TestCase):
    @patch("planner.proposals.timezone.localdate", return_value=date.fromisoformat(TODAY))
    def test_japanese(self, _today):
        morning, evening = [Task.objects.create(owner_id=1, title="犬の散歩", planned_on=TODAY, start_time=t)
                            for t in ("08:00", "17:00")]
        complete = {"action": "complete", "task_id": evening.pk, "version": 1, "revision": None}
        interview = add("面接", "13:00", reminder={"mode": "before", "lead_min": 15})
        pair = [interview, add("資料確認", "08:00")]
        shopping = add("買い物", None, reminder={"mode": "absolute", "notify_at": "2026-12-29T01:00:00Z"})
        notify = "明日買い物を通知して"
        ambiguous = "散歩は終わった"

        def followup(text):
            return {"context": json.dumps({"day": TODAY, "text": text}, ensure_ascii=False)}

        cases = [
            ("明日13時から面接。15分前に教えて。朝8時に資料確認もお願い", {}, pair),
            ("うん、でも資料確認は8時半にして", {"draft": pair}, [interview, add("資料確認", "08:30")]),
            ("明日の午後三時半に買い物を追加", {}, [add("買い物", "15:30")]),
            ("あした 午後 ３ 時 １５ 分 に 歯医者", {}, [add("歯医者", "15:15")]),
            ("明日、朝8時に読書", {}, [add("読書", "08:00")]),
            ("明日9時に掃除、午後2時に買い物", {}, [add("掃除", "09:00"), add("買い物", "14:00")]),
            ("今日の正午に昼食を追加", {}, [add("昼食", "12:00", TODAY)]),
            ("明日１３：３０に面接。十五分前に教えて", {}, [
                add("面接", "13:30", reminder={"mode": "before", "lead_min": 15})]),
            (notify, {}, "question"),
            ("十時です", followup(notify), [shopping]),
            (ambiguous, {}, "question"),
            ("夕方の方です", followup(ambiguous), [complete]),
            ("17時のほう", followup(ambiguous), [complete]),
            ("朝の散歩を8時半にして", {}, [{"action": "update", "task_id": morning.pk, "version": 1,
                                         "revision": None, "fields": {"start_time": "08:30"}}]),
            ("今日の予定は？", {}, "answer"),
            ("散歩を削除しないで", {}, "question"),
            ("二月三十日に資料提出", {}, "question"),
            ("明日25時に洗濯", {}, "question"),
            ("明日9時から読書を1時間半", {}, [add("読書", "09:00", duration=90)]),
            ("明日10時に洗濯を追加", {}, [add("洗濯", "10:00")]),
        ]
        passed = 0
        started = monotonic()
        for number, (text, options, expected) in enumerate(cases, 1):
            response = self.client.post("/api/v1/proposals/", {"text": text, **options}, content_type="application/json")
            data = response.json()
            got = data.get("changes", data.get("kind", data.get("code")))
            passed += got == expected
            with self.subTest(case=number, text=text):
                self.assertEqual(got, expected)
        print(f"{settings.OLLAMA_MODEL} {passed}/{len(cases)} ({monotonic()-started:.1f}s)")
        self.assertEqual(Task.objects.count(), 2)
        self.assertFalse(OperationReceipt.objects.exists())

    @patch("planner.proposals.timezone.localdate", return_value=date.fromisoformat(TODAY))
    def test_readme_conversation(self, _today):
        def request(text, **options):
            data = self.client.post("/api/v1/proposals/", {"text": text, **options},
                                    content_type="application/json").json()
            self.assertEqual(data.get("kind"), "proposal", data)
            return data["changes"]

        # README の練習後と同じく、今日にも同名の予定がある状態で翌日の案を訂正する。
        for start in ("08:00", "17:00"):
            Task.objects.create(owner_id=1, title="犬の散歩", planned_on=TODAY, start_time=start)
        pair = request("明日13時から面接。15分前に教えて。朝8時に犬の散歩もお願い")
        interview = add("面接", "13:00", reminder={"mode": "before", "lead_min": 15})
        self.assertEqual(pair, [interview, add("犬の散歩", "08:00")])
        revised = request("明日の散歩は8時半に変更", draft=pair)
        self.assertEqual(revised, [interview, add("犬の散歩", "08:30")])
        self.assertEqual(Task.objects.count(), 2)
        self.assertFalse(OperationReceipt.objects.exists())
