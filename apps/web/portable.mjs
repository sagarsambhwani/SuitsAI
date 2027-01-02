import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
const read = (file) => readFileSync('dist/' + file, 'utf8')
const inline = (file, mime) =>
  'data:' + mime + ';base64,' + readFileSync('dist/' + file).toString('base64')
const index = read('index.html')
const brain = inline('brain.png', 'image/png')
const css = read(index.match(/href="\/(assets\/[^"]+\.css)"/)[1]).replace(
  /url\(\/(assets\/[^)]+\.woff2)\)/g,
  (_, file) => 'url(' + inline(file, 'font/woff2') + ')',
)
const app = read(index.match(/src="\/(assets\/[^"]+\.js)"/)[1])
  .replaceAll('./brain.png', brain)
  .replace(/<\/script/gi, '<\\/script')
const samples = read('examples.json').replaceAll('<', '\\u003c')
const html = index
  .replace('./brain.png', brain)
  .replace(/<script type="module"[^>]+><\/script>/, '')
  .replace(/<link rel="stylesheet"[^>]+>/, () => '<style>' + css + '</style>')
  .replace(
    '</body>',
    () =>
      '<script type="application/json" id="bundled">' +
      samples +
      '</script><script type="module">' +
      app +
      '</script></body>',
  )
mkdirSync('test-results', { recursive: true })
writeFileSync('test-results/VoyagerAI.html', html)
