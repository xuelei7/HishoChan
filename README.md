# 秘書ちゃん（HishoChan）

声で伝えた用事を整理し、本人が確認した予定を記録して、必要なときに声をかけるパーソナルアシスタントを目指しています。

現在の Vue 版では、ホームと予定タブで用事の追加・編集・完了・削除ができます。日付や完了状態で絞り込み、現在と次の予定を確認できます。散歩の時刻変更と洗濯の追加をまとめて提案し、承認してから反映する操作も試せます。

Phase 4.5 でホームに日本語の入力欄を追加しました。Ollama で用件を読み取り、Django が日付、時刻、対象の予定を確認して案を作ります。**確定した予定は SQLite に保存され、再読み込みや再起動後も残ります。** 未確定の案は画面内だけに保持します。音声と実際の通知は今後実装します。

## Docker で起動する

Docker と Docker Compose が必要です。Node.js 24 と npm はコンテナ内で動きます。VS Code と ChatGPT の Codex では、`compose.yaml` と `docs/` があるリポジトリのルートを開いてください。以下のコマンドはすべてルートで実行します。

### Docker の起動

このプロジェクト用の Colima 環境を使う Mac では、再起動後などに次を実行します。

~~~sh
colima start hishochan
~~~

別の Mac で初めて専用の Colima 環境を作る場合は、Docker CLI、Compose、Colima を用意し、初回だけ `colima start hishochan --ssh-config=false --mount "$PWD:w"` を実行します。専用環境の共有先はこのフォルダです。Docker Desktop を使う場合はアプリを起動すれば準備完了です。

### Vue と Django の起動

~~~sh
docker compose up -d --build
docker compose ps
docker compose logs -f frontend
~~~

Vite のログに `ready` が出たら [http://127.0.0.1:5173/](http://127.0.0.1:5173/) を開きます。ログ表示は Ctrl+C で抜けられます。コンテナはそのまま動きます。

Vite は `/api/` へのリクエストを Django に転送します。前の版からコンテナを起動したまま更新した場合は、`docker compose restart backend` で新しいマイグレーションを適用してください。今日の予定が空なら、ホームの「練習用の4件を追加」で散歩の変更を試せます。「最新に更新」で保存済みの予定を読み直せます。

- 初回はイメージと依存パッケージを取得するため、インターネット接続が必要です。
- `HishoChan/src/` を編集すると、Vite が変更を検知してブラウザに反映します。ポート 5173 はこの PC のループバックアドレスに限定しています。
- 起動時に `npm ci` がロックファイルから依存関係を復元します。`node_modules` と npm のキャッシュには Docker の名前付きボリュームを使います。ロックファイルを更新したら `docker compose restart frontend` で再インストールできます。

### 日本語で予定を相談する

初回はローカル AI 用コンテナを起動し、モデルを取得します。起動済みの環境を更新する場合も、次のコマンドをルートで実行します。

~~~sh
docker compose --profile ai up -d --build
docker compose exec ollama ollama pull qwen3:0.6b
docker compose exec ollama ollama list
~~~

モデルは約522 MBで、専用ボリューム `ollama_data` に残ります。次回からは `docker compose --profile ai up -d` で起動できます。Ollama のポートはホストに公開していません。通常の `docker compose up -d` では AI を新たに起動せず、手動の予定管理だけでも使えます。

ホームに「明日13時から面接。15分前に教えて。朝8時に犬の散歩もお願い」と入力して送信します。「散歩は8時半に変更」と続け、日付、件名、時刻、通知時刻を確認して「2件を確定」を押します。翌日の予定は「予定」→「翌日」で確認できます。

既定の接続先は `OLLAMA_URL=http://ollama:11434`、モデルは `OLLAMA_MODEL=qwen3:0.6b`、応答待ち時間は `OLLAMA_TIMEOUT=45`（秒）です。ルートの `.env` で変更した場合は、再度 `docker compose --profile ai up -d` を実行してください。別のモデルは同じ名前で事前に取得します。接続先にはローカルの Ollama を指定してください。外部 AI への自動切り替えはありません。

解析に失敗したときは、入力を残したまま再試行または手動追加ができます。`docker compose --profile ai ps` と `docker compose exec ollama ollama list` で起動状態とモデル名を確認してください。

### Django と SQLite の確認

`backend` は Python 3.13 と Django 5.2 を使います。起動時に未適用のマイグレーションを実行し、初回にデモ用の利用者を1人作成します。予定は空の状態から始まります。認証は未実装なので、ローカル環境で架空データを使ってください。

[接続確認用の画面](http://127.0.0.1:8000/health/) に `{"status": "ok"}` と出れば、Django から予定テーブルを読み取れています。ポート 8000 はこの PC のループバックアドレスに限定しています。起動しない場合は `docker compose logs backend` を確認します。

SQLite の保存先は名前付きボリューム `planner_data` 上の `/data/planner.sqlite3` です。通常の `docker compose down` やコンテナの再作成後も残ります。`docker compose down -v` は DB を含むボリュームを削除するため、データを残す場合は使わないでください。

モデル変更時は、通常は読み取り専用のソースのうちマイグレーションの出力先だけを書き込み可能にします。生成した差分を確認してから適用します。設計検証用の SQL を重ねて実行する必要はありません。

~~~sh
docker compose run --rm --no-deps -v ./backend/planner/migrations:/app/planner/migrations:rw backend python manage.py makemigrations planner
docker compose exec backend python manage.py migrate
~~~

### 動作確認と停止

| 目的 | コマンド |
|---|---|
| 起動状態の確認 | `docker compose ps` |
| Django のシステムチェック | `docker compose exec backend python manage.py check` |
| DB の適用状況 | `docker compose exec backend python manage.py showmigrations planner` |
| モデルとマイグレーションの整合性 | `docker compose exec backend python manage.py makemigrations --check --dry-run` |
| Django のテスト（独立したテスト DB） | `docker compose exec backend python manage.py test` |
| Vue の単体テスト | `docker compose exec frontend npm test` |
| 型チェック | `docker compose exec frontend npm run check` |
| 型チェックとビルド | `docker compose exec frontend npm run build` |
| ビルド後にオフライン用 HTML を生成 | `docker compose exec frontend node scripts/preview.mjs` |
| Vue、Django、Ollama の停止・コンテナ削除 | `docker compose --profile ai down` |
| 専用の Colima 仮想マシンも停止 | `colima stop hishochan` |

生成した HTML は `HishoChan/dist/hisho-step1.html` に出力されます。画面の操作例とコードの読み方は [試作版のガイド](HishoChan/README.md) にまとめています。

## プロジェクトの構成

| 場所 | 内容 |
|---|---|
| [docs/00-project-vision.md](docs/00-project-vision.md) | 開発の目的と想定する使い方 |
| [docs/](docs/) | 要件定義書と[開発ロードマップ](docs/RoadMap.md) |
| [docs/02-basic-design/](docs/02-basic-design/) | 利用の流れ、画面、音声会話、通知の設計 |
| [docs/03-detailed-design/01-tech-stack.md](docs/03-detailed-design/01-tech-stack.md) | 現在の開発環境と初版の技術構成案 |
| [システムアーキテクチャ設計](docs/03-detailed-design/02-system-architecture.md) | 初版の構成案、予定の承認と保存、通知の配信と障害時の復旧 |
| [データベース設計・ER図](docs/03-detailed-design/03-database-design.md) | タスク単位の管理、通知条件と配信記録、二重登録を防ぐ制約と[検証用SQL](docs/03-detailed-design/03-schema.sql) |
| [API設計](docs/03-detailed-design/04-api-design.md) | VueとDjangoの通信例、承認・再送・通知の扱いと[OpenAPI仕様](docs/03-detailed-design/04-openapi.yaml) |
| [フロントエンド詳細設計](docs/03-detailed-design/05-frontend-design.md) | Vueの画面構成、タスクと変更案の共有、API通信、音声と通知への対応 |
| [バックエンド詳細設計](docs/03-detailed-design/06-backend-design.md) | Djangoの構成、タスクの一括保存、通知予約の作成と配信、障害時の復旧 |
| [AIエージェント設計](docs/03-detailed-design/07-ai-agent-design.md) | 日本語からのタスク抽出、追加質問と訂正、承認の境界、[抽出結果のJSON Schema](docs/03-detailed-design/07-extraction.schema.json) |
| [HishoChan/src/](HishoChan/src/) | Vue 3 と TypeScript のソースコード |
| [HishoChan/tests/](HishoChan/tests/) | 予定変更の単体テスト |
| [backend/planner/](backend/planner/) | Django のモデル、マイグレーション、予定 API、一括保存、テスト |
| [compose.yaml](compose.yaml) | Vue・Django の起動設定と SQLite の保存先 |
| [AGENTS.md](AGENTS.md) | Codex 向けの作業方針と検証手順 |
