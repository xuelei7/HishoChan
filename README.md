# 秘書ちゃん（HishoChan）

日本語で伝えた用事を整理し、本人が確認した内容を予定表に保存するローカルWebアプリです。家事や仕事を並行しているときに、複数の用事を一度に伝え、必要な部分だけ訂正できます。

## 実装範囲（Phase 4.6・会話と音声の改善版）

| 機能 | 確認できること |
|---|---|
| 予定管理 | 追加・編集・削除、完了と未完了の切り替え、日付や状態による絞り込み |
| 日本語の会話 | 漢数字・全角の日時、複数の用事、同名の予定の絞り込み、確定前の訂正・却下 |
| 音声 | マイク入力、聞き取りが曖昧な場合の送信保留、文字での訂正、日本語の読み上げ、停止・消音 |
| 保存 | 承認した変更だけを一括保存。再送による二重登録や別タブからの上書きを防止 |
| 通知 | 通知時刻の計算・表示・保存まで。時刻に応じた自動配信、段階的な通知、Web Push は未実装 |

[実装状況と設計資料の索引](docs/README.md)で、利用できる機能と今後の計画を確認できます。認証は未実装で、デモ用の利用者を共有します。ローカル環境で架空の予定を使ってください。

## 起動方法

Docker と Docker Compose を用意し、`compose.yaml` のあるフォルダで実行します。初回はイメージや依存パッケージの取得にインターネット接続が必要です。ホストへの Node.js、Python、Ollama の個別インストールは不要です。

### 基本機能を試す

~~~sh
docker compose up -d --build
docker compose ps
docker compose logs frontend
~~~

ログに `ready` が表示され、`backend` が `healthy` になったら [ホーム](http://127.0.0.1:5173/) を開きます。Vite が `/api/` へのリクエストを Django に転送します。

1. 今日の予定が空の状態で「練習用の4件を追加」を押し、保存を承認します。
2. 「散歩を8:30にして」を押すと、朝の散歩だけに変更案が出ます。「8:00のまま」を押すと案だけが消えます。
3. もう一度提案し、「9:30に洗濯も追加」→「2件を確定」を押します。
4. ページを再読み込みします。朝の散歩が8:30、洗濯が9:30、夕方の散歩が17:00で、確定件数が5件なら成功です。

この操作には AI モデルの取得は不要です。自由な文章や音声で相談する場合は、続けて次の手順を実行してください。

### 日本語で予定を相談する

初回はローカル AI 用コンテナを起動し、モデルを取得します。起動済みの環境を更新する場合も、次のコマンドをルートで実行します。

~~~sh
docker compose --profile ai up -d --build
docker compose exec ollama ollama pull qwen3:0.6b
docker compose exec ollama ollama list
~~~

モデルは約522 MBで、専用ボリューム `ollama_data` に残ります。次回からは `docker compose --profile ai up -d` で起動できます。Ollama のポートはホストに公開していません。通常の `docker compose up -d` では AI を新たに起動せず、手動の予定管理だけでも使えます。

ホームに「明日13時から面接。15分前に教えて。朝8時に犬の散歩もお願い」と入力して送信します。「明日の散歩は8時半に変更」と続け、日付、件名、時刻、通知時刻を確認して「2件を確定」を押します。翌日の予定は「予定」→「翌日」で確認できます。

「明日の午後三時半に買い物を追加」や「明日9時に掃除、午後2時に買い物」も試せます。確定済みの予定と通知時刻は「明日の予定は？」で確認できます。この定型の照会にはモデルを使いません。

既定の接続先は `OLLAMA_URL=http://ollama:11434`、モデルは `OLLAMA_MODEL=qwen3:0.6b`、応答待ち時間は `OLLAMA_TIMEOUT=45`（秒）です。ルートの `.env` で変更した場合は、再度 `docker compose --profile ai up -d` を実行してください。別のモデルは同じ名前で事前に取得します。接続先にはローカルの Ollama を指定してください。外部 AI への自動切り替えはありません。

解析に失敗したときは、入力を残したまま再試行または手動追加ができます。`docker compose --profile ai ps` と `docker compose exec ollama ollama list` で起動状態とモデル名を確認してください。

### 音声で相談する

AI を起動したら、ホームの「マイク開始」で聞き取りを始めます。画面に出た案を確認し、「聞き取り中」に戻ったら「確定して」と話すと保存できます。文字入力で作った案も、マイクを開始して「これで確定」と話せます。訂正は「散歩は8時半に変更」のように伝えます。聞き取りが不確かな場合は自動送信を止めます。入力欄の内容を確認し、必要なら直してから「送信」を押してください。「読み上げ」だけならマイクは起動しません。[音声の操作ガイド](HishoChan/README.md#音声で予定を相談する)に停止、消音、文字への切り替えをまとめています。

音声機能には Web Speech API を使います。ブラウザによっては[音声認識のため外部サービスに音声が送信されます](https://developer.mozilla.org/ja/docs/Web/API/SpeechRecognition)。アプリから Django に送るのは認識後の文字と必要な文脈です。アプリは生音声を保存しません。音声入力を使えない場合は同じ欄に文字で入力できます。

macOS 26.5.1 の Codex 内蔵ブラウザで日本語の読み上げ、途中停止、消音、設定復元を確認しました。内蔵ブラウザのバージョンは未確認です。マイクからの実音声の認識は未検証で、認識イベント、マイク権限拒否、無音時の処理は自動テストで検証しています。

## 処理の流れ

- **Vue 3 と TypeScript** でホームと予定タブの状態を共有します。[useWalk.ts](HishoChan/src/useWalk.ts) で確認中の案と確定済みの予定を分けます。
- **Django と Ollama** で文章を解析します。[提案処理](backend/planner/proposals.py) が件名と日時を照合し、変更案または質問を返します。この時点では予定を書き込みません。
- **Django と SQLite** で承認後の変更を記録します。[保存処理](backend/planner/changes.py) が操作IDと予定の版を確認し、複数の変更をまとめて反映します。

## テスト・ビルド・停止

| 目的 | コマンド |
|---|---|
| 起動状態の確認 | `docker compose ps` |
| Django のシステムチェック | `docker compose exec backend python manage.py check` |
| DB の適用状況 | `docker compose exec backend python manage.py showmigrations planner` |
| モデルとマイグレーションの整合性 | `docker compose exec backend python manage.py makemigrations --check --dry-run` |
| Django のテスト（独立したテスト DB） | `docker compose exec backend python manage.py test` |
| 日本語20例の回帰テスト（Ollama 起動・モデル取得後） | `docker compose exec backend python manage.py test planner.evaluate_ai` |
| Vue の単体テスト | `docker compose exec frontend npm test` |
| 型チェック | `docker compose exec frontend npm run check` |
| 型チェックとビルド | `docker compose exec frontend npm run build` |
| オフライン用 HTML を生成 | `docker compose exec frontend node scripts/preview.mjs` |
| Vue、Django、Ollama の停止・コンテナ削除 | `docker compose --profile ai down` |
| 専用の Colima 仮想マシンも停止 | `colima stop hishochan` |

生成した HTML は `HishoChan/dist/hisho-step1.html` に出力されます。この HTML では DB 保存、AI への相談、マイク入力は使えません。画面の操作例とコードの読み方は [操作ガイド](HishoChan/README.md) にまとめています。

## プロジェクトの構成

| 場所 | 内容 |
|---|---|
| [docs/README.md](docs/README.md) | 実装状況、テストの範囲、資料の読み分け |
| [docs/00-project-vision.md](docs/00-project-vision.md) | 開発の目的と想定する使い方 |
| [要件定義書](docs/01-Requirements.md) | MVPの範囲、受け入れ基準と[開発ロードマップ](docs/RoadMap.md) |
| [docs/02-basic-design/](docs/02-basic-design/) | 利用の流れ、画面、音声会話、通知の設計 |
| [docs/03-detailed-design/01-tech-stack.md](docs/03-detailed-design/01-tech-stack.md) | 現在の開発環境と初版の技術構成案 |
| [システムアーキテクチャ設計](docs/03-detailed-design/02-system-architecture.md) | 初版の構成案、予定の承認と保存、通知の配信と障害時の復旧 |
| [データベース設計・ER図](docs/03-detailed-design/03-database-design.md) | タスク単位の管理、通知条件と配信記録、二重登録を防ぐ制約と[検証用SQL](docs/03-detailed-design/03-schema.sql) |
| [API設計](docs/03-detailed-design/04-api-design.md) | VueとDjangoの通信例、承認・再送・通知の扱いと[現行のOpenAPI仕様](docs/03-detailed-design/04-openapi.yaml) |
| [フロントエンド詳細設計](docs/03-detailed-design/05-frontend-design.md) | Vueの画面構成、タスクと変更案の共有、API通信、音声と通知への対応 |
| [バックエンド詳細設計](docs/03-detailed-design/06-backend-design.md) | Djangoの構成、タスクの一括保存、通知予約の作成と配信、障害時の復旧 |
| [AIエージェント設計](docs/03-detailed-design/07-ai-agent-design.md) | 日本語からのタスク抽出、追加質問と訂正、承認の境界、[抽出結果のJSON Schema](docs/03-detailed-design/07-extraction.schema.json) |
| [HishoChan/src/](HishoChan/src/) | Vue 3 と TypeScript のソースコード |
| [HishoChan/tests/](HishoChan/tests/) | 予定変更の単体テスト |
| [backend/planner/](backend/planner/) | Django のモデル、マイグレーション、予定 API、一括保存、テスト |
| [compose.yaml](compose.yaml) | Vue・Django・Ollama の起動設定とデータ保存先 |

## 開発環境の補足

### Django と SQLite の確認

`backend` は Python 3.13 と Django 5.2 を使います。起動時に未適用のマイグレーションを実行し、初回にデモ用の利用者を1人作成します。予定は空の状態から始まります。認証は未実装なので、ローカル環境で架空データを使ってください。

[接続確認用の画面](http://127.0.0.1:8000/health/) に `{"status": "ok"}` と出れば、Django から予定テーブルを読み取れています。ポート 8000 はこの PC のループバックアドレスに限定しています。起動しない場合は `docker compose logs backend` を確認します。

SQLite の保存先は名前付きボリューム `planner_data` 上の `/data/planner.sqlite3` です。通常の `docker compose down` やコンテナの再作成後も残ります。`docker compose down -v` は DB を含むボリュームを削除するため、データを残す場合は使わないでください。

モデル変更時は、通常は読み取り専用のソースのうちマイグレーションの出力先だけを書き込み可能にします。生成した差分を確認してから適用します。設計検証用の SQL を重ねて実行する必要はありません。

~~~sh
docker compose run --rm --no-deps -v ./backend/planner/migrations:/app/planner/migrations:rw backend python manage.py makemigrations planner
docker compose exec backend python manage.py migrate
~~~

### Mac で Colima を使う場合

このプロジェクト用の Colima 環境を使う Mac では、再起動後などに次を実行します。

~~~sh
colima start hishochan
~~~

別の Mac で初めて専用の Colima 環境を作る場合は、Docker CLI、Compose、Colima を用意し、初回だけ `colima start hishochan --ssh-config=false --mount "$PWD:w"` を実行します。専用環境の共有先はこのフォルダです。Docker Desktop を使う場合はアプリを起動すれば準備完了です。
