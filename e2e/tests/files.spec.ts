import { readFile } from 'node:fs/promises'
import { FILES, addFile, approveColumns, checkInvoices, detail, expect, loadOwnFiles, startEmpty, test } from './office.ts'

test('own files are mapped, approved, checked and exported', async ({ page }) => {
  await loadOwnFiles(page)
  await expect(page.getByText('2 rows can be used and 1 row set aside.')).toBeVisible()
  await page.getByRole('link', { name: 'Set aside (1)' }).click()
  await expect(page.getByRole('row').filter({ hasText: 'V-3' })).toContainText('Item code')
  await expect(page.getByRole('row')).toHaveCount(2)

  await checkInvoices(page)
  await expect(page.getByText('1 row in Invoices')).toBeVisible()
  await expect(page.getByRole('row', { name: /^Cleared automatically/ })).toContainText('1')
  await page.goto('/exceptions')
  await expect(detail(page)).toContainText('Item B was invoiced at ₹120.00 each.')
  await expect(detail(page)).toContainText('₹236.00')
  await page.keyboard.press('a')
  await page.keyboard.type('New price list from June')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'No open exceptions' })).toBeVisible()

  await page.goto('/')
  const saving = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export approved' }).click()
  const saved = await saving
  expect(saved.suggestedFilename()).toBe('invoicematch-approved.csv')
  const text = await readFile(await saved.path(), 'utf-8')
  expect(text).toContain('INV/001')
  expect(text).toContain('INV/002')
  expect(text).not.toContain('INV/003')
})

test('nothing can be approved while a required column is open', async ({ page }) => {
  await startEmpty(page)
  await addFile(page, 'invoice')
  const approve = page.getByRole('button', { name: 'Approve columns' })
  await expect(approve).toBeDisabled()
  await expect(page.getByText('Choose a column for: Item code.')).toBeVisible()
  await page.getByRole('combobox', { name: 'Item code' }).selectOption('Quantity')
  await expect(page.getByText('The column "Quantity" is used for two fields.')).toBeVisible()
  await page.getByRole('combobox', { name: 'Item code' }).selectOption('Mystery Code')
  await expect(approve).toBeEnabled()
  await page.getByRole('combobox', { name: 'Invoice date' }).selectOption('')
  await page.getByRole('combobox', { name: 'Invoice date' }).selectOption('Invoice Date')
  await expect(page.getByText('You changed a date column, so check the format.')).toBeVisible()
  await expect(approve).toBeDisabled()
  await page.getByRole('combobox', { name: 'Date format' }).selectOption('DD/MM/YYYY')
  await expect(approve).toBeEnabled()
})

test('approved columns are remembered for the same system', async ({ page }) => {
  await startEmpty(page)
  await addFile(page, 'invoice')
  await page.getByRole('combobox', { name: 'Item code' }).selectOption('Mystery Code')
  await approveColumns(page)
  await addFile(page, 'invoice', FILES.invoice.replaceAll('V-', 'W-'))
  await expect(page.getByRole('combobox', { name: 'Item code' })).toHaveValue('Mystery Code')
  await expect(page.getByText('Approved before').first()).toBeVisible()
})

test('text from a file is shown as text and never runs', async ({ page }) => {
  let alerts = 0
  page.on('dialog', (dialog) => {
    alerts += 1
    void dialog.dismiss()
  })
  await loadOwnFiles(page)
  await expect(page.getByRole('cell', { name: '<img src=x onerror=alert(1)>' })).toBeVisible()
  await checkInvoices(page)
  await page.goto('/invoices')
  await expect(page.getByRole('cell', { name: '<img src=x onerror=alert(1)>' })).toBeVisible()
  expect(alerts).toBe(0)
})

test('results are marked old when files change', async ({ page }) => {
  await loadOwnFiles(page)
  await checkInvoices(page)
  await page.goto('/files')
  await page.getByRole('button', { name: 'Remove goods_receipt.csv' }).click()
  await page.getByRole('button', { name: 'Remove file' }).click()
  await expect(page.getByText('Not loaded: Goods receipts.')).toBeVisible()
  await page.getByRole('link', { name: 'Overview' }).click()
  await expect(page.getByText('The data changed after this check.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Export approved' })).toBeDisabled()
  await page.goto('/exceptions')
  await page.getByRole('button', { name: 'Approve invoice' }).click()
  await page.getByLabel('Why can this invoice be paid?').fill('Trying with old data')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('alert')).toBeVisible()
  await page.getByRole('button', { name: 'Check again' }).click()
  await expect(page.getByText('The data changed after this check.')).toBeHidden()
  await expect(page.getByRole('link', { name: 'Exceptions 2' })).toBeVisible()
})

test('files that cannot be read are refused with a reason', async ({ page }) => {
  await startEmpty(page)
  await addFile(page, 'invoice', '')
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(page).toHaveURL(/\/files$/)
  await addFile(page, 'invoice', 'a'.repeat(2_200_000))
  await expect(page.getByRole('alert')).toContainText('2 MB')
})
