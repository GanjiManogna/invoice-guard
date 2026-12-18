/* global process, console, crypto, fetch, document */
import { chromium } from 'playwright-core'
import assert from 'node:assert/strict'
import { readFile, mkdir } from 'node:fs/promises'
import { createHash } from 'node:crypto'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const output = path.join(root, 'docs/screenshots/phase9-manual')
await mkdir(output, { recursive: true })
const browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const base = process.env.INVOICEGUARD_BROWSER_URL || 'http://127.0.0.1:5173'
const shot = name => page.screenshot({ path: path.join(output, name + '.png') })
const visible = async locator => { await locator.waitFor({ state: 'visible' }); assert(await locator.isVisible()) }
const dialog = () => page.getByRole('dialog')
async function upload(name, layout = false) {
  const bytes = await readFile(path.join(root, 'sample_invoices', layout ? 'phase9_layouts' : 'phase6', name))
  await page.goto(base + '/upload')
  await page.locator('input[type=file]').setInputFiles({ name, mimeType: name.endsWith('.jpg') ? 'image/jpeg' : 'application/pdf', buffer: bytes })
  await page.getByRole('button', { name: 'Extract invoice' }).click()
  await page.waitForURL('**/invoices/*')
  if (page.viewportSize().width <= 800) await page.getByRole('button', { name: 'Document', exact: true }).click()
  await visible(page.getByText('Original document verified'))
  return createHash('sha256').update(bytes).digest('hex')
}
async function confirmAll() {
  for (const line of await page.locator('.line-item').all()) if (await line.getAttribute('open') === null) await line.locator('summary').click()
  for (const field of await page.locator('.field-review').all()) {
    const button = field.getByRole('button', { name: 'Confirm', exact: true })
    if (await button.count()) await button.click()
  }
}
async function saveValidate() {
  await page.getByRole('button', { name: 'Save & validate' }).click()
  await visible(page.getByText('Validation complete.'))
}
try {
  await upload('SYN-003.pdf')
  await visible(page.getByRole('heading', { name: 'Human review requirements' }))
  await page.getByRole('heading', { name: 'Human review requirements' }).scrollIntoViewIfNeeded()
  await shot('01-grouped-review')
  await page.locator('#field-tax_amount').getByRole('button', { name: 'Not applicable' }).click()
  assert(await dialog().getByRole('button', { name: 'Save field' }).isDisabled())
  await dialog().getByLabel('Reason this component does not apply').selectOption('Non-applicability confirmed with the supplier')
  assert(await dialog().getByRole('button', { name: 'Save field' }).isDisabled())
  await dialog().getByLabel('Supporting supplier details (required)').fill('Supplier confirmed in fictional correspondence')
  await shot('02-non-applicability-reason')
  await dialog().getByRole('button', { name: 'Cancel' }).click()
  await page.getByRole('button', { name: 'Discard draft' }).click()
  assert(await dialog().getByRole('button', { name: 'Discard draft' }).isDisabled())
  await dialog().getByLabel('Discard reason').selectOption('Other reason')
  assert(await dialog().getByRole('button', { name: 'Discard draft' }).isDisabled())
  await dialog().getByLabel('Custom explanation').fill('Fictional test reason')
  await shot('03-discard-reason')
  await dialog().getByRole('button', { name: 'Cancel' }).click()
  await upload('SYN-005.jpg')
  const image = page.getByRole('img', { name: 'Original invoice' })
  await visible(image)
  const originalUrl = await image.getAttribute('src')
  const hash = await page.evaluate(async url => [...new Uint8Array(await crypto.subtle.digest('SHA-256', await (await fetch(url)).arrayBuffer()))].map(x => x.toString(16).padStart(2, '0')).join(''), originalUrl)
  await shot('04-original-rotated-image')
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await shot('05-correctly-oriented-image')
  await page.getByRole('button', { name: 'Zoom in' }).click()
  await page.getByRole('button', { name: 'Fit to view' }).click()
  assert.equal(await image.getAttribute('src'), originalUrl)
  assert.equal(hash, createHash('sha256').update(await readFile(path.join(root, 'sample_invoices/phase6/SYN-005.jpg'))).digest('hex'))
  await page.getByRole('button', { name: 'Reset view' }).click()
  await page.locator('#field-vendor_name').getByRole('button', { name: 'Confirm' }).click()
  await visible(page.getByText(/Your review has changed/))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await page.getByText(/Your review has changed/).scrollIntoViewIfNeeded()
  await shot('06-stale-validation')
  await saveValidate()
  assert.equal(await page.getByText(/Your review has changed/).count(), 0)
  await upload('SYN-004.pdf')
  await confirmAll(); await saveValidate()
  await visible(page.locator('.finding strong').filter({ hasText: 'Incorrect line item amount' }))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await page.locator('.finding').first().scrollIntoViewIfNeeded()
  await shot('07-financial-discrepancy')
  await upload('SYN-001.pdf')
  await confirmAll(); await saveValidate()
  await page.getByRole('button', { name: 'Approve invoice' }).click()
  await dialog().getByRole('checkbox').check()
  await dialog().getByRole('button', { name: 'Confirm approval' }).click()
  await visible(page.getByText('Invoice approved. No payment was initiated.'))
  await upload('SYN-001.pdf')
  await confirmAll(); await saveValidate()
  await visible(page.locator('.finding strong').filter({ hasText: 'Invoice already approved' }))
  assert(await page.getByRole('button', { name: 'Approve invoice' }).isDisabled())
  await page.locator('.finding').first().scrollIntoViewIfNeeded()
  await shot('08-duplicate-blocked')
  for (const id of ['007', '008', '009']) {
    await upload('SYN-' + id + '.pdf', true)
    await visible(page.locator('.pdf-preview'))
    await page.waitForTimeout(1500)
    await shot('layout-' + id + '-preview')
    await confirmAll(); await saveValidate()
    assert(await page.getByRole('button', { name: 'Approve invoice' }).isEnabled())
  }
  await page.setViewportSize({ width: 390, height: 900 })
  await page.getByRole('button', { name: 'Review', exact: true }).click()
  await page.getByRole('heading', { name: 'Human review requirements' }).scrollIntoViewIfNeeded()
  const sizes = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
  assert(sizes[0] <= sizes[1])
  await shot('09-mobile-review')
  await upload('SYN-005.jpg')
  await visible(page.getByRole('button', { name: 'Rotate right' }))
  await page.getByRole('button', { name: 'Rotate right' }).click()
  await page.getByRole('button', { name: 'Rotate right' }).click()
  console.log('PASS structured reasons, image transforms and hash, stale checks, financial and duplicate blocking, three layout fixtures, mobile')
} finally {
  await browser.close()
}
