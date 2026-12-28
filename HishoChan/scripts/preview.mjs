// 通常のWebビルドは画像を別ファイルに保ち、オフライン配布時だけ画像を埋め込む。
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { build } from 'vite'

const { output } = await build({
  build: { write: false, assetsInlineLimit: () => true },
})
const read = name => {
  const file = output.find(item => item.fileName === name.replace(/^\.\//, ''))
  if (!file) throw new Error('ビルド結果に ' + name + ' がありません。')
  return file.type === 'chunk' ? file.code : file.source
}
const license = readFileSync('node_modules/vue/LICENSE', 'utf8')
const html = read('index.html')
  .replace('<head>', () => '<head><!--' + license + '-->')
  .replace(/<script [^>]*src="([^"]+)"><\/script>/, (_, path) =>
    '<script type="module">' + read(path) + '</script>')
  .replace(/<link rel="stylesheet" [^>]*href="([^"]+)">/, (_, path) =>
    '<style>' + read(path) + '</style>')

mkdirSync('dist', { recursive: true })
writeFileSync('dist/hisho-step1.html', html)
