# 秘書ちゃんの実装状況と設計資料

[起動方法](../README.md) ｜ [画面と音声の操作例](../HishoChan/README.md) ｜ [開発ロードマップ](RoadMap.md)

## Phase 4.6 で使える機能

現在はローカルで架空の予定を扱う試作版。認証はなく、同じ環境のブラウザはデモ用の利用者を共有する。予定の日付と時刻は日本時間で扱う。

| 項目 | 現在の動作 | 未実装・未確認 |
|---|---|---|
| 予定 | ホームと予定タブで追加・訂正・削除、完了・未完了を管理。承認した変更だけ SQLite に保存 | 自動での空き時間探し、繰り返し、独立した設定画面 |
| 会話 | 定型的な予定照会と案の時刻訂正は Django が処理。自由な文章には Ollama を使用。複数件の提案、直前の質問への補足に対応 | 複数往復の長い文脈、週単位の指定、あらゆる言い回しへの対応 |
| 音声 | Web Speech API による日本語の認識・読み上げ。曖昧な結果は入力欄で確認。消音設定は保存 | 実マイクでの聞き取り率は未測定。ブラウザにより音声が外部で処理される場合がある |
| 通知 | 通知条件を保存し、時刻を計算・表示 | 自動配信、集中モードによる制御、延期、Web Push |
| 配布用 HTML | 練習用データを使う画面デモ。再読み込みで初期化 | DB 保存と AI・音声での相談は Web 版で確認する |

## 会話の回帰テスト

[AI の起動とモデル取得](../README.md#日本語で予定を相談する)後、ルートで実行する。

```sh
docker compose exec backend python manage.py test planner.evaluate_ai
```

[評価用の例文と期待値](../backend/planner/evaluate_ai.py)は基準日を2026年12月28日に固定し、専用のテスト DB で使用する。提案は変更内容全体、質問と回答は応答種別を比較する。モデルだけでなく、日時処理や対象の照合を含む提案 API の検証である。

| 評価対象 | 結果 |
|---|---|
| `qwen3:0.6b`（`7df6b6e09427`）を使う固定20例 | 改善前 9/20、改善後 20/20 |
| README の連続操作（20例の集計外） | 今日の同名予定を残し、明日の2件のうち散歩だけを8:30に訂正することを確認 |

この20例は改善のために使用した例文で、未知の発話に対する正答率やマイクの認識率を表さない。モデルや実行環境によって結果は変わり得る。

[通常のテストとビルド](../README.md#テストビルド停止)は Ollama や実マイクがなくても実行できる。[音声テスト](../HishoChan/tests/speech.test.mjs)では途中結果、候補間の不一致、権限拒否、無音、遅れて届く結果、訂正と承認を再現する。実機では[音声操作](../HishoChan/README.md#音声で予定を相談する)に沿い、架空の用事で認識文字、読み上げ、訂正後の保存結果を照合する。

## 資料の読み方

- [構想](00-project-vision.md)と[要件定義](01-Requirements.md)は初版の目標と受け入れ条件を示す。必須要件のうち未実装のものもある。
- 基本設計では[利用の流れ](02-basic-design/01-user-flow.md)、[画面遷移](02-basic-design/02-screen-transitions.md)、[画面案とPDF](02-basic-design/03-wireframes.md)、[音声会話](02-basic-design/04-voice-flow.md)、[通知計画](02-basic-design/05-notifications.md)を扱う。
- 詳細設計は[技術構成](03-detailed-design/01-tech-stack.md)、[システム構成](03-detailed-design/02-system-architecture.md)、[データベース](03-detailed-design/03-database-design.md)、[API](03-detailed-design/04-api-design.md)、[Vue](03-detailed-design/05-frontend-design.md)、[Django](03-detailed-design/06-backend-design.md)、[AI](03-detailed-design/07-ai-agent-design.md)に分かれる。
- 実装に対応するのは[現行 OpenAPI](03-detailed-design/04-openapi.yaml)と[モデル出力形式](03-detailed-design/07-extraction.schema.json)。[通知 API 案](03-detailed-design/04-notifications-planned.yaml)と[拡張した出力形式案](03-detailed-design/07-extraction-planned.schema.json)は将来の検討用。
