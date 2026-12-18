/* global process */
import { chromium } from 'playwright-core'
import { mkdir, writeFile } from 'node:fs/promises'
import { execFileSync } from 'node:child_process'
import path from 'node:path'

const out = path.resolve('../docs/screenshots/phase10b-security')
await mkdir(out, { recursive: true })
const report = { checks: [], provider_requests: 0 }
let stage = 'launch'
const browser = await chromium.launch({ executablePath: process.env.EDGE_PATH ||
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, ignoreHTTPSErrors: true })
const shot = name => page.screenshot({ path: path.join(out, name + '.png') })
const check = name => report.checks.push(name)
async function signIn() {
  await page.getByLabel('Demo access code').fill(process.env.DEMO_ACCESS_CODE)
  await page.getByRole('button', { name: 'Access InvoiceGuard' }).click()
  await page.getByRole('button', { name: 'Log out' }).waitFor()
}
async function example(name) {
  await page.getByRole('link', { name: 'Upload invoice' }).first().click()
  await page.getByRole('button', { name, exact: true }).click()
  await page.getByText('Original document verified').waitFor()
  await page.getByText('Prepared synthetic example.', { exact: false }).waitFor()
}
try {
  stage = 'access'
  await page.goto(process.env.IG_BROWSER_URL)
  await page.getByLabel('Demo access code').waitFor()
  await shot('01-access')
  await page.getByLabel('Demo access code').fill('invalid-test-code')
  await page.getByRole('button', { name: 'Access InvoiceGuard' }).click()
  await page.getByRole('alert').getByText('The demo access code is incorrect.').waitFor()
  check('invalid access code rejected')
  await signIn(); check('valid code opens workspace')
  stage = 'valid review'
  await example('Valid invoice')
  await shot('02-prepared-review')
  for (const button of await page.locator('.field-review .field-actions').getByRole('button', { name: 'Confirm', exact: true }).all()) {
    await button.click()
  }
  for (const section of await page.locator('.line-item').all()) {
    await section.locator('summary').click()
    for (const button of await section.getByRole('button', { name: 'Confirm', exact: true }).all()) await button.click()
  }
  await page.getByRole('button', { name: 'Save & validate' }).click()
  await page.getByText('Validation complete.').waitFor()
  await page.getByRole('button', { name: 'Approve invoice' }).click()
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Confirm approval' }).click()
  await page.getByText('Invoice approved. No payment was initiated.').waitFor()
  await shot('07-approved')
  check('prepared valid invoice reviewed, validated and approved')
  stage = 'duplicate'
  await example('Duplicate invoice')
  await page.getByText('Invoice already approved', { exact: false }).first().waitFor()
  await page.getByText('Invoice already approved', { exact: false }).first().scrollIntoViewIfNeeded()
  await shot('03-duplicate')
  check('duplicate blocked within workspace')
  stage = 'financial'
  await example('Incorrect calculation')
  await page.getByText('Incorrect line item amount', { exact: false }).first().waitFor()
  await page.getByText('Incorrect line item amount', { exact: false }).first().scrollIntoViewIfNeeded()
  await shot('04-discrepancy')
  check('financial discrepancy displayed')
  stage = 'missing'
  await example('Missing information')
  await page.getByText('Approval readiness', { exact: true }).scrollIntoViewIfNeeded()
  await shot('05-missing')
  check('missing information example displayed')
  stage = 'logout'
  await page.getByRole('button', { name: 'Log out' }).click()
  await page.getByLabel('Demo access code').waitFor()
  check('logout returns to access screen')
  stage = 'expiry'
  await signIn()
  execFileSync(process.env.IG_TEST_PYTHON, ['-c',
    "import os,sqlite3; c=sqlite3.connect(os.environ['IG_TEST_DB']); c.execute('UPDATE demo_sessions SET expires_at=0'); c.commit(); c.close()"],
    { stdio: 'ignore' })
  await page.getByRole('link', { name: 'All invoices' }).first().click()
  await page.getByText('Your session has expired. Please sign in again.').waitFor()
  await shot('06-expired')
  check('expired server session returns to access screen')
} catch (error) {
  report.failed_stage = stage
  if (!['access', 'expiry'].includes(stage)) report.error = String(error.message).slice(0, 600)
  process.exitCode = 1
} finally {
  await writeFile(path.join(out, 'report.json'), JSON.stringify(report, null, 2))
  await browser.close()
}
