import { detail, expect, openSample, test } from './office.ts'

test('a clerk works through the queue with the keyboard', async ({ page }) => {
  await openSample(page, '/exceptions')
  const list = page.getByRole('navigation', { name: 'Exceptions' }).getByRole('link')
  await expect(list).toHaveCount(68)
  const first = await detail(page).getAttribute('aria-label')

  await page.keyboard.press('j')
  await expect(list.nth(1)).toHaveAttribute('aria-current', 'true')
  await expect(detail(page)).not.toHaveAttribute('aria-label', first ?? '')
  await page.keyboard.press('k')
  await expect(detail(page)).toHaveAttribute('aria-label', first ?? '')

  await page.keyboard.press('r')
  const reason = page.getByLabel('Why is this invoice rejected?')
  await expect(reason).toBeFocused()
  await page.keyboard.type('Already paid, a jar was broken')
  await page.keyboard.press('Enter')
  await expect(page.getByText(/^Invoice .+ rejected\.$/)).toBeVisible()
  await expect(list).toHaveCount(67)
  await expect(list.first()).toHaveAttribute('aria-current', 'true')
  await expect(page.getByRole('link', { name: 'Exceptions 67' })).toBeVisible()

  await expect(detail(page)).toBeVisible()
  await page.keyboard.press('a')
  await page.getByRole('button', { name: 'Checked with the supplier' }).click()
  await page.keyboard.press('Enter')
  await expect(list).toHaveCount(66)

  await page.goto('/log?who=person')
  await expect(page.getByRole('row', { name: /You Invoice rejected/ })).toContainText('a jar was broken')
  await expect(page.getByRole('row', { name: /You Invoice approved/ })).toContainText('Checked with the supplier')
})

test('a decision needs a reason and can be cancelled', async ({ page }) => {
  await openSample(page, '/exceptions')
  await expect(detail(page)).toBeVisible()
  await page.keyboard.press('a')
  await page.keyboard.press('Enter')
  await expect(page.getByLabel('Why can this invoice be paid?')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Approve invoice' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Exceptions 68' })).toBeVisible()
})

test('a decision can be changed later', async ({ page }) => {
  await openSample(page, '/exceptions')
  await page.getByRole('button', { name: 'Approve invoice' }).click()
  await page.getByLabel('Why can this invoice be paid?').fill('Agreed by phone')
  await page.keyboard.press('Enter')
  await page.getByRole('link', { name: 'Open it again' }).click()
  await expect(page.getByText('Your decision:')).toContainText('Approved')
  await page.getByRole('button', { name: 'Change to rejected' }).click()
  await page.getByLabel('Why is this invoice rejected?').fill('It was the wrong invoice')
  await page.keyboard.press('Enter')
  await expect(page.getByText('Your decision:')).toContainText('Rejected')
})

test('shortcuts are listed and do nothing while a dialog is open', async ({ page }) => {
  await openSample(page, '/exceptions')
  await expect(detail(page)).toBeVisible()
  await page.keyboard.press('?')
  const dialog = page.getByRole('dialog', { name: 'Keyboard shortcuts' })
  await expect(dialog).toBeVisible()
  await page.keyboard.press('r')
  await expect(page.getByLabel('Why is this invoice rejected?')).toBeHidden()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
})

test('the message is copied only after approval, and an edit needs a new approval', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write'])
  await openSample(page, '/exceptions?type=duplicate_invoice')
  await expect(page.getByText('Standard text')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Copy message' })).toBeHidden()
  await page.getByRole('button', { name: 'Approve message' }).click()
  await page.getByRole('button', { name: 'Copy message' }).click()
  await expect(page.getByRole('button', { name: 'Copied' })).toBeVisible()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toContain('We already have invoice')

  await page.keyboard.press('e')
  await page.getByRole('textbox', { name: 'Message' }).fill('Please send a credit note.')
  await page.getByRole('button', { name: 'Save message' }).click()
  await expect(page.getByText('Edited by you')).toBeVisible()
  await expect(page.getByText('Please send a credit note.')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Cop/ })).toBeHidden()
  await expect(page.getByRole('button', { name: 'Approve message' })).toBeVisible()
})

test('source rows are shown side by side and nothing is claimed that was not compared', async ({ page }) => {
  await openSample(page, '/exceptions?type=quantity_mismatch')
  const rows = page.getByRole('table', { name: 'Ordered, received and invoiced, side by side' })
  for (const name of ['Ordered', 'Received', 'This invoice', 'Other invoices']) {
    await expect(rows.getByRole('columnheader', { name, exact: true })).toBeVisible()
  }
  await page.getByText(/^Original rows/).click()
  await expect(page.getByText(/^Purchase orders: purchasing_documents\.csv, row \d+$/)).toBeVisible()

  await page.goto('/exceptions?type=duplicate_invoice')
  await expect(rows.getByText('Not compared').first()).toBeVisible()
  await expect(rows.getByText('No receipt')).toBeHidden()
  await page.goto('/exceptions?type=missing_goods_receipt')
  await expect(rows.getByText('No receipt').first()).toBeVisible()
})

test('a finished queue says so', async ({ page }) => {
  await openSample(page)
  const open = await (await page.request.get('/api/results?review_status=open&limit=200')).json()
  for (const { id } of open) {
    const data = { decision: 'rejected', reason: 'Cleared for the test' }
    expect((await page.request.post(`/api/results/${id}/review`, { data })).status()).toBe(200)
  }
  await page.goto('/exceptions')
  await expect(page.getByRole('heading', { name: 'No open exceptions' })).toBeVisible()
})
