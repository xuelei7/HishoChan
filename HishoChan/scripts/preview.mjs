// 画像を含むビルド結果を、オフラインで開ける1ファイルにまとめる。
import { readFileSync, writeFileSync } from 'node:fs'
const read = path => readFileSync('dist/' + path, 'utf8')
const html = read('index.html')
  .replace('<head>', '<head><!--' + readFileSync('node_modules/vue/LICENSE', 'utf8') + '-->')
  .replace(/<script [^>]*src="([^"]+)"><\/script>/, (_, path) =>
    '<script type="module">' + read(path) + '</script>')
  .replace(/<link rel="stylesheet" [^>]*href="([^"]+)">/, (_, path) =>
    '<style>' + read(path) + '</style>')
writeFileSync('dist/hisho-step1.html', html)
