import { chromium } from 'playwright-core'
import { preview } from 'vite'
import assert from 'node:assert/strict'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import { readFileSync } from 'node:fs'
const server = await preview({ preview: { host: '127.0.0.1', port: 4188, strictPort: true } })
const b = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome' })
try {
  const p = await b.newPage()
  p.setDefaultTimeout(7000)
  const errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  const home = 'http://127.0.0.1:4188/'
  const button = (name) => p.getByRole('button', { name, exact: true })
  const close = () => button('Close').click()
  await p.goto(home)
  await p.locator('.draft').waitFor()
  for (const [width, height] of [
    [1440, 920],
    [1280, 720],
    [1051, 740],
    [841, 800],
    [768, 1024],
    [390, 844],
    [320, 650],
  ]) {
    await p.setViewportSize({ width, height })
    assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), String(width))
    if ([1440, 390].includes(width))
      await p.screenshot({ path: 'test-results/' + width + '.png', fullPage: true })
  }
  await p.getByLabel('Select finding').selectOption('1')
  assert.equal(await p.locator('.detail .badge').innerText(), 'Aligned')
  await button('Open navigation').click()
  await button('Live jobs').click()
  await p.getByRole('heading', { name: 'Live cloud jobs' }).waitFor()
  await p.getByPlaceholder('Paste client bearer token').waitFor()
  await close()
  await button('Open navigation').click()
  await button('Model comparison').click()
  assert.equal(await p.locator('.choice').count(), 9)
  await close()
  await p.setViewportSize({ width: 1366, height: 768 })
  await p.getByLabel('Filter findings').selectOption('review')
  await p.locator('.warning').waitFor()
  assert.equal(await p.locator('.draft').count(), 0)
  await p.getByLabel('Filter findings').selectOption('gap')
  await p.locator('.quote.rule button').click()
  assert.match(await p.locator('.paper').innerText(), /5 years/)
  await close()
  await button('Inspect data').click()
  await p.locator('dialog').getByText('Verification', { exact: true }).click()
  assert.match(await p.locator('pre').innerText(), /flags/)
  await close()
  await button('Replay demo').click()
  await p.getByRole('status').first().waitFor()
  await p.locator('.draft').waitFor()
  const download = p.waitForEvent('download')
  await button('Export JSON').click()
  const path = await (await download).path()
  assert.equal(JSON.parse(readFileSync(path, 'utf8')).findings.length, 6)
  await button('Open report').click()
  await p
    .locator('input')
    .setInputFiles({ name: 'invalid.json', mimeType: 'application/json', buffer: Buffer.from('{}') })
  await p.getByRole('alert').waitFor()
  const requests = []
  p.on('request', (req) => requests.push(req.url()))
  await p
    .locator('input')
    .setInputFiles({ name: 'sample.json', mimeType: 'application/json', buffer: readFileSync(path) })
  await p.getByText('Local report', { exact: true }).waitFor()
  assert.deepEqual(requests, [])
  await button('Demo analyses').click()
  await p.locator('.choice').last().click()
  assert.match(await p.locator('.meta').innerText(), /Gemini/)
  await p.goto(pathToFileURL(resolve('test-results/SuitsAI.html')).href)
  await p.locator('.draft').waitFor()
  assert.equal(await p.title(), 'SuitsAI · Compliance workspace')
  assert.equal(await p.locator('.brand img').evaluate((el) => el.naturalWidth > 0), true)
  assert.deepEqual(errors, [])
  console.log('Browser checks passed, including portable HTML.')
} finally {
  await b.close()
  await server.close()
}
