/* global process */
import { chromium } from 'playwright-core'
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'

// Called once by the budgeted runner. No retry or automatic approval.
const out = process.env.PHASE10A_OUTPUT
const root = path.resolve('..')
const folder = path.join(root, 'sample_invoices/phase9_layouts')
const expected = JSON.parse(await readFile(path.join(folder, 'SYN-007.json'), 'utf8')).expected
const bytes = await readFile(path.join(folder, 'SYN-007.pdf'))
const browser = await chromium.launch({ executablePath: process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
let report = { fixture: 'SYN-007', upload_http_status: null, review_saved: false, approved: false }
const numeric = new Set(['subtotal', 'tax_amount', 'discount_amount', 'additional_charges', 'total_amount', 'quantity', 'unit_price', 'amount'])
const equal = (key, a, b) => a == null || b == null ? a === b : numeric.has(key) ? Number(a) === Number(b) : a === b
try {
  let record
  if (process.env.PHASE10A_REVIEW_ONLY === '1') {
    const previous = JSON.parse(await readFile(path.join(out, 'browser-replay-seed.json'), 'utf8'))
    report = { fixture: 'SYN-007', invoice_id: previous.invoice_id, recovery: 'captured_normalized_response_replay',
      review_saved: false, approved: false }
    await page.goto('http://127.0.0.1:15174/invoices/' + report.invoice_id)
    await page.getByLabel('Reselect original').setInputFiles({ name: 'SYN-007.pdf', mimeType: 'application/pdf', buffer: bytes })
    await page.getByText('Original document verified').waitFor()
    record = await (await page.request.get('http://127.0.0.1:15174/api/invoices/' + report.invoice_id)).json()
  } else {
    await page.goto('http://127.0.0.1:15174/upload')
    await page.locator('input[type=file]').setInputFiles({ name: 'SYN-007.pdf', mimeType: 'application/pdf', buffer: bytes })
    const responsePromise = page.waitForResponse(r => r.url().endsWith('/api/invoices/extract') && r.request().method() === 'POST', { timeout: 300000 })
    await page.getByRole('button', { name: 'Extract invoice' }).click()
    const response = await responsePromise
    report.upload_http_status = response.status()
    if (response.status() !== 201) {
      report.invoice_id = (await response.json()).invoice_id
      throw new Error('upload_failed')
    }
    record = await response.json()
    report.invoice_id = record.id
    await page.waitForURL('**/invoices/*')
    await page.getByText('Original document verified').waitFor()
  }
  await page.screenshot({ path: path.join(out, 'SYN-007-review-before.png') })
  let confirmed = 0
  const original = record.original_extraction
  for (const [key, wanted] of Object.entries(expected)) {
    if (key === 'line_items') continue
    const field = original[key]
    if (field?.status === 'extracted' && equal(key, field.value, wanted)) {
      await page.locator('#field-' + key).getByRole('button', { name: 'Confirm', exact: true }).click()
      confirmed++
    }
  }
  for (let i = 0; i < expected.line_items.length; i++) {
    const item = original.line_items.items[i]
    if (!item) continue
    const section = page.locator('.line-item').nth(i)
    await section.locator(':scope > summary').click()
    for (const [key, wanted] of Object.entries(expected.line_items[i])) {
      if (item[key]?.status === 'extracted' && equal(key, item[key].value, wanted)) {
        await page.locator('#item-' + item.line_item_id + '-' + key).getByRole('button', { name: 'Confirm', exact: true }).click()
        confirmed++
      }
    }
  }
  report.fields_confirmed_against_ground_truth = confirmed
  await page.getByRole('button', { name: 'Save & validate' }).click()
  await page.getByText('Validation complete.').waitFor({ timeout: 60000 })
  report.review_saved = true
  const detail = await (await page.request.get('http://127.0.0.1:15174/api/invoices/' + record.id)).json()
  report.readiness = detail.readiness.status
  report.can_approve = detail.readiness.can_approve
  await page.screenshot({ path: path.join(out, 'SYN-007-review-after.png') })
} catch {
  report.error = 'browser_workflow_incomplete'
  try { await page.screenshot({ path: path.join(out, process.env.PHASE10A_REVIEW_ONLY === '1' ? 'SYN-007-replay-stop.png' : 'SYN-007-browser-stop.png') }) } catch { /* no page */ }
  process.exitCode = 1
} finally {
  await writeFile(path.join(out, process.env.PHASE10A_REVIEW_ONLY === '1' ? 'browser-replay-report.json' : 'browser-report.json'), JSON.stringify(report, null, 2))
  await browser.close()
}
