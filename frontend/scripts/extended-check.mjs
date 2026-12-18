/* global process, console, crypto, fetch, document, URL */
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
import { readFile, mkdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const shots = path.join(root, 'docs/screenshots/extended-verification')
await mkdir(shots, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const base = process.env.INVOICEGUARD_BROWSER_URL || 'http://127.0.0.1:5173'
const shot = name => page.screenshot({ path: path.join(shots, name + '.png') })
const visible = async locator => { await locator.waitFor({ state: 'visible' }); assert(await locator.isVisible()) }
const dialog = () => page.getByRole('dialog')
async function upload(id) {
  const n = Number(id)
  const ext = [2, 14, 20].includes(n) ? 'png' : n === 5 ? 'jpg' : 'pdf'
  const folder = n <= 6 ? 'phase6' : n <= 9 ? 'phase9_layouts' : 'extended_verification'
  const name = 'SYN-' + String(n).padStart(3, '0') + '.' + ext
  const bytes = await readFile(path.join(root, 'sample_invoices', folder, name))
  await page.goto(base + '/upload')
  await page.locator('input[type=file]').setInputFiles({ name, buffer: bytes,
    mimeType: ext === 'pdf' ? 'application/pdf' : ext === 'jpg' ? 'image/jpeg' : 'image/png' })
  await page.getByRole('button', { name: 'Extract invoice' }).click()
  await page.waitForURL('**/invoices/*')
  await visible(page.getByRole('heading', { name: 'Review progress' }))
  return createHash('sha256').update(bytes).digest('hex')
}
async function confirmAll() {
  for (const line of await page.locator('.line-item').all()) if (await line.getAttribute('open') === null) await line.locator('summary').click()
  for (const field of await page.locator('.field-review').all()) {
    const button = field.getByRole('button', { name: 'Confirm', exact: true })
    if (await button.count()) await button.click()
  }
}
async function validate() {
  await page.getByRole('button', { name: 'Save & validate' }).click()
  await visible(page.getByText('Validation complete.'))
}
async function record() {
  const id = new URL(page.url()).pathname.split('/').at(-1)
  return (await page.request.get(base + '/api/invoices/' + id)).json()
}
try {
  await upload(3)
  const before = await record()
  await page.getByRole('button', { name: 'Discard draft' }).click()
  const reason = dialog().getByLabel('Discard reason')
  assert.equal(await reason.inputValue(), '')
  assert.equal(await reason.locator('option').count(), 9)
  await reason.selectOption('Other reason')
  assert(await dialog().getByRole('button', { name: 'Discard draft' }).isDisabled())
  await dialog().getByLabel('Custom explanation').fill('Fictional explanation')
  await dialog().getByLabel('Additional notes (optional)').fill('Reviewed locally')
  await shot('01-discard-reason')
  await dialog().getByRole('button', { name: 'Cancel' }).click()
  const after = await record()
  assert.equal(after.version, before.version)
  assert.equal(after.status, 'draft')
  for (const [id, label] of [['tax_amount', 'Tax'], ['discount_amount', 'Discount'], ['additional_charges', 'Additional charges']]) {
    await page.locator('#field-' + id).getByRole('button', { name: 'Not applicable' }).click()
    assert(await dialog().getByRole('option', { name: label + ' explicitly marked as not applicable' }).count())
    await dialog().getByLabel('Reason this component does not apply').selectOption('Non-applicability confirmed with the supplier')
    assert(await dialog().getByRole('button', { name: 'Save field' }).isDisabled())
    await dialog().getByLabel('Supporting supplier details (required)').fill('Fictional supplier confirmation')
    assert(await dialog().getByRole('button', { name: 'Save field' }).isEnabled())
    if (id === 'tax_amount') await shot('02-tax-reason')
    await dialog().getByRole('button', { name: 'Cancel' }).click()
  }
  await visible(page.getByRole('heading', { name: 'Human review requirements' }))
  await page.getByRole('button', { name: 'Tax', exact: true }).click()
  assert.equal(await page.evaluate(() => document.activeElement?.id), 'field-tax_amount')
  await page.locator('#field-vendor_name').getByRole('button', { name: 'Confirm' }).click()
  await visible(page.getByText(/Your review has changed/))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await visible(page.getByText(/Last saved validation/).first())
  await shot('03-stale-review')
  await validate()
  assert.equal(await page.getByText(/Your review has changed/).count(), 0)
  const hash = await upload(5)
  const image = page.getByRole('img', { name: 'Original invoice' })
  await visible(image)
  const source = await image.getAttribute('src')
  await page.getByRole('button', { name: 'Rotate left' }).click()
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await page.getByRole('button', { name: 'Zoom in' }).click()
  await page.getByRole('button', { name: 'Zoom out' }).click()
  await page.getByRole('button', { name: 'Fit to view' }).click()
  assert.equal(await image.getAttribute('src'), source)
  const displayedHash = await page.evaluate(async url => [...new Uint8Array(await crypto.subtle.digest('SHA-256', await (await fetch(url)).arrayBuffer()))].map(x => x.toString(16).padStart(2, '0')).join(''), source)
  assert.equal(displayedHash, hash)
  await shot('04-rotated-preview')
  await page.getByRole('button', { name: 'Reset view' }).click()
  assert.match(await image.getAttribute('style'), /rotate\(0deg\)/)
  await upload(11)
  await confirmAll(); await validate()
  await visible(page.locator('.finding strong').filter({ hasText: 'Invoice total does not match' }))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await page.locator('.finding').first().scrollIntoViewIfNeeded()
  await shot('05-total-mismatch')
  await upload(1)
  await confirmAll(); await validate()
  await page.getByRole('button', { name: 'Approve invoice' }).click()
  await visible(dialog().getByText(/I verified that the original is an invoice/))
  await dialog().getByRole('checkbox').check()
  await dialog().getByRole('button', { name: 'Confirm approval' }).click()
  await visible(page.getByText('Invoice approved. No payment was initiated.'))
  await upload(13)
  await confirmAll(); await validate()
  await visible(page.locator('.finding strong').filter({ hasText: 'Matching invoice already approved' }))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await page.locator('.finding').first().scrollIntoViewIfNeeded()
  await shot('06-identity-blocked')
  await page.setViewportSize({ width: 390, height: 900 })
  await page.getByRole('button', { name: 'Review', exact: true }).click()
  const widths = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
  assert(widths[0] <= widths[1])
  await shot('07-mobile-review')
  await page.getByRole('button', { name: 'Document', exact: true }).click()
  await visible(page.locator('.pdf-preview'))
  await page.setViewportSize({ width: 1440, height: 900 })
  for (let n = 10; n <= 20; n++) {
    await upload(n)
    const preview = [14, 20].includes(n) ? page.getByRole('img', { name: 'Original invoice' }) : page.locator('.pdf-preview')
    await visible(preview)
    if ([14, 20].includes(n)) assert(await preview.evaluate(img => img.complete && img.naturalWidth > 0))
    await page.waitForTimeout(1000)
    await shot('fixture-' + String(n).padStart(3, '0'))
  }
  console.log('PASS extended UI checks with mocked extraction and isolated SQLite')
} finally {
  await browser.close()
}
