# 秘書ちゃんの開発ガイド

このファイルはリポジトリ全体に適用する。日本語でやり取りし、変更の理由と動作の確かめ方を簡潔に説明する。

## 作業を始めるとき

- ルートは `compose.yaml` と `docs/` がある階層。Vue アプリはその下の `HishoChan/` にある。
- `git status --short` で作業中の変更を確認し、依頼に関係のない編集やファイル移動を維持する。
- 仕様を変更するときは `docs/01-requirements.md` と、対象機能に対応する `docs/02-basic-design/` の資料を読む。技術選定は `docs/03-detailed-design/01-tech-stack.md` を参照する。
- 現在は Vue 3 と TypeScript の試作段階。Django、SQLite、Ollama、音声、実際の通知は将来の計画として扱う。

## 実装の方針

- 本人が承認するまで、変更案（`draft`）と確定済みの予定（`confirmed`）を分ける。却下時は案だけを消し、確定の二重操作でも予定を維持する。
- 予定変更のロジックは `HishoChan/src/useWalk.ts` に置く。`HomeView.vue` から会話欄と予定表に同じ状態を渡す。
- 画面の文言は日本語に統一する。操作ボタンのラベルや読み上げ用の情報を保つ。
- 同梱の `HishoChan/hisho-step1.html` は過去のビルド結果。変更はソースに行い、配布用 HTML が必要なときは README の手順で再生成する。

## 開発と検証

リポジトリのルートから Docker Compose を使う。Node.js と npm は `frontend` コンテナ内で実行する。

- 起動状況を `docker compose ps` で確認する。停止中なら `docker compose up -d` で起動し、`docker compose logs frontend` で Vite の起動を確認する。
- 依存関係を追加するときは `docker compose exec frontend npm install <パッケージ名>` を使い、`package.json` と `package-lock.json` の差分を確認する。
- コードの変更後は `docker compose exec frontend npm test` と `docker compose exec frontend npm run check` を実行する。ビルドに影響する変更では `docker compose exec frontend npm run build` も実行する。
- 予定変更の振る舞いを変えたら `HishoChan/tests/walk.test.mjs` を更新する。画面変更は http://127.0.0.1:5173/ で提案・却下・再提案・確定を試し、会話欄と予定表の一致を確認する。
- Compose の設定変更後は `docker compose config --quiet` と実際の起動で確認する。完了時は検証結果と未確認の点を伝える。
