# 秘書ちゃん｜最初のコードレビュー

**今回の確認点は「提案しただけで元の予定が変わらないか」です。**

## 1. 画面で試す

[ルートの起動手順](../README.md) に沿って Docker で Vue を起動し、[開発画面](http://127.0.0.1:5173/) を開きます。同梱の `hisho-step1.html` はインストール不要で Chrome から直接開ける固定版です。

1. 「散歩を8:30にして」を押す。予定表の「8:00 → 8:30」が未確定になっているか確認する。
2. 「8:00のまま」を押す。時刻が8:00に戻ることを確認する。
3. もう一度変更を提案して「8:30で確定」を押す。8:30だけが残ることを確認する。

面接の通知表示はどの段階でも12:45です。開発・面接は比較用の固定データです。実際の通知、音声、AI、サーバー保存はまだありません。再読み込みで初期状態に戻ります。

## 2. 最初に読むコード

まず [src/useWalk.ts](src/useWalk.ts) だけ開きます。`ref` はVueが変更を追跡するための入れ物で、TypeScriptの処理からは `.value` で中身を読み書きします。

| ボタン | 呼ばれる関数 | confirmed（確定） | draft（案） |
|---|---|---|---|
| 散歩を8:30にして | propose | 8:00 | 8:30 |
| 8:00のまま | reject | 8:00 | null |
| 再提案後、8:30で確定 | accept | 8:30 | null |

レビューの問いは「もし propose の中で confirmed も書き換えたら、却下したとき何時になる？」です。

余裕があれば [src/HomeView.vue](src/HomeView.vue) を開いて、親が同じ時刻を会話欄と予定表に渡す部分を探してください。Vueのテンプレート内で `:draft` は `:draft="draft"` の省略形です。

## 3. 自分でコードを変更する場合

Docker で Vue を起動したまま、[src/HomeView.vue](src/HomeView.vue) の `nextTime` を `'8:45'` に変えて保存すると、開発画面のボタン、会話、予定表が一緒に変わるか試せます。同梱の HTML は自動更新されません。

## 4. テストと再ビルド

`compose.yaml` があるリポジトリのルートで、起動中のコンテナに対して実行します。

```sh
docker compose exec frontend npm test
docker compose exec frontend npm run build
docker compose exec frontend node scripts/preview.mjs
```

最後のコマンドで `HishoChan/dist/hisho-step1.html` が生成されます。オフラインで開けるよう秘書鳥の画像を埋め込むため、ビルド時にファイルサイズの警告が出ます。
