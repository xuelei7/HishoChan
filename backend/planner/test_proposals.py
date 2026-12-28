import json
from datetime import date, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TestCase

from .models import OperationReceipt, Reminder, Task, UserProfile

URL = "/api/v1/proposals/"
TODAY = date(2026, 12, 28)
EXAMPLE = "明日13時から面接。15分前に教えて。朝8時に犬の散歩もお願い"


class ProposalTests(TestCase):
    def setUp(self):
        self.chat = self.enterContext(patch("planner.integrations.ollama.urlopen"))
        self.enterContext(patch("planner.proposals.timezone.localdate", return_value=TODAY))

    def ask(self, text, *items, **options):
        if items:
            answer = {"items": [{"action": action, "subject": title} for action, title in items]}
            self.chat.return_value = self.response(answer)
        return self.client.post(URL, dict(text=text, **options), content_type="application/json")

    def response(self, answer):
        return BytesIO(json.dumps({"done": True, "message": {"content": json.dumps(answer)}}).encode())

    def test_multi_task_correct_then_confirm(self):
        proposal = self.ask(EXAMPLE, ("create", "面接"), ("create", "犬の散歩")).json()
        self.assertEqual(proposal["kind"], "proposal")
        self.assertIn("12:45", proposal["message"])
        changes = proposal["changes"]
        self.assertEqual(changes[0]["reminder"], {"mode": "before", "lead_min": 15})
        self.assertEqual(changes[1]["fields"]["planned_on"], "2026-12-29")
        revised = self.ask("うん、でも散歩は8時半に変更", ("update", "散歩"), draft=changes).json()
        self.assertEqual(revised["changes"][0], changes[0])
        self.assertEqual(revised["changes"][1]["fields"]["start_time"], "08:30")
        self.assertFalse(Task.objects.exists())
        self.assertFalse(Reminder.objects.exists())
        self.assertFalse(OperationReceipt.objects.exists())
        payload = dict(operation_id=str(uuid4()), confirmed=True, changes=revised["changes"])
        for _ in range(2):
            result = self.client.post("/api/v1/task-changes/", payload, content_type="application/json")
            self.assertEqual(result.status_code, 200)
        self.assertEqual(self.chat.call_count, 1)  # 定型の訂正と承認はモデルを再度呼ばない
        self.assertEqual(Task.objects.count(), 2)
        self.assertEqual(Reminder.objects.get().lead_min, 15)

    def test_followup_time_is_not_start_time(self):
        original = "明日買い物を通知して"
        answer = self.ask(original, ("create", "買い物")).json()
        self.assertEqual(answer["kind"], "question")
        self.assertNotIn("changes", answer)
        context = json.dumps({"day": TODAY.isoformat(), "text": original, "question": answer["message"]})
        change = self.ask("10時", ("create", "買い物"), context=context).json()["changes"][0]
        self.assertIsNone(change["fields"]["start_time"])
        self.assertEqual(change["reminder"]["notify_at"], "2026-12-29T01:00:00Z")
        self.assertFalse(Task.objects.exists())
        self.assertFalse(Reminder.objects.exists())

    def test_target_is_owner_and_version_scoped(self):
        other = UserProfile.objects.create()
        Task.objects.create(owner=other, planned_on=TODAY, title="秘密の予定")
        morning, _ = [Task.objects.create(owner_id=1, planned_on=TODAY, title="犬の散歩", start_time=t)
                      for t in ["08:00", "17:00"]]
        result = self.ask("散歩を8時半に変更", ("update", "散歩")).json()
        self.assertEqual(result["kind"], "question")
        context = json.dumps({"day": TODAY.isoformat(), "text": "散歩を8時半に変更"})
        draft = self.ask("朝のほう", ("update", "朝の散歩"), context=context).json()["changes"]
        self.assertEqual(draft, [{"action": "update", "task_id": morning.pk, "version": 1,
                                  "revision": None, "fields": {"start_time": "08:30"}}])
        self.ask("散歩の開始を9時にずらして", ("update", "散歩"), draft=draft)
        request = json.loads(self.chat.call_args.args[0].data)
        prompt = request["messages"][-1]["content"]
        self.assertIn("未確定", prompt)
        for private in ("task_id", "operation_id", "version", "revision", "秘密の予定", "17:00"):
            self.assertNotIn(private, prompt)
        Task.objects.filter(pk=morning.pk).update(version=2)
        self.assertEqual(self.ask("散歩を9時に変更", draft=draft).status_code, 409)
        answer = self.ask("今日の予定は？", ("schedule", "予定")).json()
        self.assertEqual(answer["kind"], "answer")
        self.assertNotIn("秘密の予定", answer["message"])
        self.assertIn("08:00", answer["message"])
        self.assertIn("17:00", answer["message"])

    def test_delete_and_complete_only_proposed_for_explicit_requests(self):
        task = Task.objects.create(owner_id=1, planned_on=TODAY + timedelta(days=1), title="面接")
        for text, action in [("明日の面接を削除して", "delete"), ("明日の面接は完了", "complete")]:
            change = self.ask(text, (action, "明日の面接")).json()["changes"][0]
            self.assertEqual(change["task_id"], task.pk)
            self.assertEqual(change["action"], action)
        for text in ["明日の面接は削除しないで", "「面接を削除」という資料を確認", "明日の面接"]:
            self.assertNotIn("changes", self.ask(text, ("delete", "面接")).json())
        task.refresh_from_db()
        self.assertEqual(task.status, "open")

    def test_invalid_date_time_and_deadline(self):
        for text in ("2月30日に提出", "今日25時に提出", "明日中に提出したい", "明日8時90分に提出"):
            result = self.ask(text, ("create", "提出")).json()
            self.assertEqual(result["kind"], "question")
            self.assertNotIn("changes", result)
        fields = self.ask("明日午後3時までに提出", ("create", "提出")).json()["changes"][0]["fields"]
        self.assertEqual(fields["deadline_at"], "2026-12-29T06:00:00Z")
        self.assertIsNone(fields["start_time"])

    def test_bad_input_and_csrf_never_call_ollama(self):
        for options in [{"owner_id": 1}, {"confirmed": True}, {"draft": []}, {"context": 123}]:
            self.assertEqual(self.ask("面接", **options).status_code, 400)
        self.assertEqual(self.ask("　").status_code, 400)
        self.client = Client(enforce_csrf_checks=True)
        self.assertEqual(self.ask("面接").status_code, 403)
        self.chat.assert_not_called()

    def test_corrupt_or_invented_output_is_not_accepted(self):
        good = {"action": "create", "subject": "面接"}
        for item in [{**good, "confirmed": True}, {**good, "task_id": 1}, {**good, "subject": "架空"}]:
            self.chat.return_value = self.response({"items": [item]})
            self.assertEqual(self.ask("面接").status_code, 503)
        self.chat.return_value = self.response({"items": [good]})
        self.assertEqual(self.ask(EXAMPLE).status_code, 503)
        self.chat.return_value = BytesIO(b'{"message":')
        self.assertEqual(self.ask("面接").status_code, 503)
        self.chat.side_effect = TimeoutError("秘密の入力")
        with self.assertLogs("planner.integrations.ollama", level="WARNING") as logs:
            result = self.ask("秘密の入力")
        self.assertEqual(result.json()["code"], "ai_unavailable")
        self.assertNotIn("秘密の入力", str(logs.output) + str(result.json()))
        self.assertFalse(Task.objects.exists())

    def test_normalized_dates_and_times(self):
        for text, start, day in [
            ("あした 午後 ３ 時 １５ 分に買い物", "15:15", "2026-12-29"),
            ("一月五日の午前十二時半に買い物", "00:30", "2027-01-05"),
            ("明日、正午に買い物", "12:00", "2026-12-29"),
            ("今日１８ ： ４５に買い物", "18:45", "2026-12-28"),
        ]:
            with self.subTest(text=text):
                change = self.ask(text, ("create", "買い物")).json()["changes"][0]
                self.assertEqual(change["fields"], {"title": "買い物", "planned_on": day, "start_time": start})
        for text in ("二月三十日に買い物", "明日二十五時に買い物", "今日123時に買い物",
                     "明日9:5に買い物", "明日8時に買い物を1時間90分", "今日10時30分前に買い物"):
            self.assertEqual(self.ask(text, ("create", "買い物")).json()["kind"], "question")

    def test_duration_and_shared_date(self):
        result = self.ask("明日9時から読書を一時間半、午後２時に掃除。1時間15分前に教えて",
                          ("create", "読書"), ("create", "掃除")).json()
        first, second = result["changes"]
        self.assertEqual(first["fields"]["duration_min"], 90)
        self.assertEqual(second["fields"]["planned_on"], "2026-12-29")
        self.assertNotIn("duration_min", second["fields"])
        self.assertEqual(second["reminder"], {"mode": "before", "lead_min": 75})
        result = self.ask("今日9時に掃除、明日10時に読書、11時に洗濯",
                          ("create", "掃除"), ("create", "読書"), ("create", "洗濯")).json()
        self.assertEqual(result["kind"], "question")

    def test_followup_distinguishes_original_start_from_replacement(self):
        morning, evening = [Task.objects.create(owner_id=1, title="散歩", planned_on=TODAY, start_time=t)
                            for t in ("08:00", "17:00")]
        context = json.dumps({"day": TODAY.isoformat(), "text": "散歩を六時半に変更"})
        for reply in ("夕方の方です。", "午後五時のほう", "１７：００の方でお願いします"):
            result = self.ask(reply, ("update", "散歩"), context=context).json()
            change, = result["changes"]
            self.assertEqual(change["task_id"], evening.pk)
            self.assertEqual(change["fields"], {"start_time": "06:30"})
        self.assertEqual(self.ask("午前九時の方", ("update", "散歩"), context=context).json()["kind"], "question")
        self.assertEqual(self.ask("朝", context="{").status_code, 422)
        delete = self.ask("夕方五時の散歩を削除して", ("delete", "散歩")).json()
        self.assertEqual(delete["changes"][0]["task_id"], evening.pk)
        self.assertEqual(self.ask("9時の散歩は完了", ("complete", "散歩")).json()["kind"], "question")
        self.assertEqual(self.ask("散歩を削除したくない").json()["kind"], "question")

    def test_time_only_correction_requires_one_draft(self):
        pair = self.ask(EXAMPLE, ("create", "面接"), ("create", "犬の散歩")).json()["changes"]
        self.chat.reset_mock()
        text = "うん、でも午後二時半に変更"
        self.assertEqual(self.ask(text, draft=pair).json()["kind"], "question")
        result = self.ask(text, draft=pair[:1]).json()
        self.assertIn("14:15", result["message"])
        self.assertEqual(result["changes"][0]["fields"]["start_time"], "14:30")
        notice = {"action": "create", "fields": {"planned_on": "2026-12-29", "title": "面接"},
                  "reminder": {"mode": "absolute", "notify_at": "2026-12-29T01:00:00Z"}}
        self.assertEqual(self.ask(text, draft=[notice]).json()["kind"], "question")
        self.chat.assert_not_called()
        self.assertFalse(Task.objects.exists())

    def test_schedule_uses_stored_notification_without_model(self):
        task = Task.objects.create(owner_id=1, title="面接", planned_on=TODAY, start_time="00:05")
        Reminder.objects.create(task=task, mode="before", lead_min=15)
        result = self.ask("今日の予定を教えてください").json()
        self.assertIn("通知 12/27 23:50", result["message"])
        Reminder.objects.update(state="off")
        self.assertNotIn("通知", self.ask("今日の予定は？").json()["message"])
        self.chat.assert_not_called()
