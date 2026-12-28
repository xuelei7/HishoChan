# 秘書ちゃん（HishoChan）

声で伝えた用事を整理し、本人が確認した予定を記録して、必要なときに声をかけるパーソナルアシスタントを目指しています。

現在の Vue 版では、きなこちゃんの散歩を 8:00 から 8:30 に変更する操作を試せます。提案だけでは元の予定が変わらず、承認すると会話と予定表が同時に更新されます。再読み込みで初期状態に戻ります。音声、AI、通知の送信、データ保存は今後の実装です。

## Docker で起動する

Docker と Docker Compose が必要です。Node.js 24 と npm はコンテナ内で動きます。VS Code と ChatGPT の Codex では、`compose.yaml` と `docs/` があるリポジトリのルートを開いてください。以下のコマンドはすべてルートで実行します。

### Docker の起動

このプロジェクト用の Colima 環境を使う Mac では、再起動後などに次を実行します。

~~~sh
colima start hishochan
~~~

別の Mac で初めて専用の Colima 環境を作る場合は、Docker CLI、Compose、Colima を用意し、初回だけ `colima start hishochan --ssh-config=false --mount "$PWD:w"` を実行します。専用環境の共有先はこのフォルダです。Docker Desktop を使う場合はアプリを起動すれば準備完了です。

### Vue の起動

~~~sh
docker compose up -d
docker compose logs -f frontend
~~~

Vite のログに `ready` が出たら [http://127.0.0.1:5173/](http://127.0.0.1:5173/) を開きます。ログ表示は Ctrl+C で抜けられます。コンテナはそのまま動きます。

- 初回はイメージと依存パッケージを取得するため、インターネット接続が必要です。
- `HishoChan/src/` を編集すると、Vite が変更を検知してブラウザに反映します。ポート 5173 はこの PC のループバックアドレスに限定しています。
- 起動時に `npm ci` がロックファイルから依存関係を復元します。`node_modules` と npm のキャッシュには Docker の名前付きボリュームを使います。ロックファイルを更新したら `docker compose restart frontend` で再インストールできます。

### 動作確認と停止

| 目的 | コマンド |
|---|---|
| 起動状態の確認 | `docker compose ps` |
| 単体テスト | `docker compose exec frontend npm test` |
| 型チェック | `docker compose exec frontend npm run check` |
| 型チェックとビルド | `docker compose exec frontend npm run build` |
| ビルド後にオフライン用 HTML を生成 | `docker compose exec frontend node scripts/preview.mjs` |
| Vue の停止とコンテナの削除 | `docker compose down` |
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
| [compose.yaml](compose.yaml) | Vue 開発コンテナの起動設定 |
| [AGENTS.md](AGENTS.md) | Codex 向けの作業方針と検証手順 |
