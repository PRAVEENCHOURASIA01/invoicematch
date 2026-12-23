import type { Page } from '@playwright/test'
import { test as base, expect } from '@playwright/test'

export const test = base.extend<{ quietConsole: void }>({
  quietConsole: [
    async ({ page }, use) => {
      const problems: string[] = []
      page.on('pageerror', (error) => problems.push(error.message))
      page.on('console', (message) => {
        const isRefusedRequest = message.text().startsWith('Failed to load resource')
        if (message.type() === 'error' && !isRefusedRequest) problems.push(message.text())
      })
      await use()
      expect(problems).toEqual([])
    },
    { auto: true },
  ],
})

export { expect }

const GSTIN = '27ZZZAA0000A1Z5'

export const FILES = {
  purchase_order: `PO Number,Supplier GSTIN,Item Code,Quantity,Unit Price,GST Rate
PO-1,${GSTIN},A,100,250,18
PO-2,${GSTIN},B,10,100,18
`,
  goods_receipt: `GRN Number,PO Number,Item Code,Quantity
GRN-1,PO-1,A,100
GRN-2,PO-2,B,10
`,
  invoice: `Voucher Number,Supplier GSTIN,Supplier Name,Invoice Number,Invoice Date,PO Number,Place of Supply,Mystery Code,Quantity,Unit Price,Taxable Value,GST Rate,IGST,CGST,SGST,Invoice Total
V-1,${GSTIN},<img src=x onerror=alert(1)>,INV/001,10/06/2026,PO-1,27,A,100,250,25000.00,18,0,2250.00,2250.00,29500.00
V-2,${GSTIN},Demo Supplier,INV/002,25/06/2026,PO-2,27,B,10,120,1200.00,18,0,108.00,108.00,1416.00
V-3,${GSTIN},Demo Supplier,INV/003,12/06/2026,PO-2,27,,10,100,1000.00,18,0,90.00,90.00,1180.00
`,
  gstr2b: `Return Period,Supplier GSTIN,Invoice Number,Invoice Date,Taxable Value,IGST,CGST,SGST,Reverse Charge,ITC Available
06/2026,${GSTIN},INV/001,10/06/2026,25000.00,0,2250.00,2250.00,N,Y
06/2026,${GSTIN},INV/002,25/06/2026,1200.00,0,108.00,108.00,N,Y
`,
}

const PANELS = {
  purchase_order: 'Purchase orders',
  goods_receipt: 'Goods receipts',
  invoice: 'Invoices',
  gstr2b: 'GSTR-2B',
}

export type Kind = keyof typeof FILES

export async function openSample(page: Page, path = '/') {
  expect((await page.request.post('/api/workspace')).status()).toBe(201)
  expect((await page.request.post('/api/sample')).status()).toBe(201)
  await page.goto(path)
}

export async function startEmpty(page: Page) {
  await page.goto('/')
  await page.getByRole('button', { name: 'Use my own files' }).click()
  await expect(page.getByRole('heading', { name: 'Files', exact: true })).toBeVisible()
}

export async function addFile(page: Page, kind: Kind, content = FILES[kind], source = 'Demo ERP') {
  await page.goto('/files')
  await page.getByRole('button', { name: `Add file to ${PANELS[kind]}` }).click()
  await page.getByLabel('Which system is it from?').fill(source)
  const file = { name: `${kind}.csv`, mimeType: 'text/csv', buffer: Buffer.from(content) }
  await page.getByLabel('CSV or XLSX file').setInputFiles(file)
  await page.getByRole('button', { name: 'Add file', exact: true }).click()
}

export async function approveColumns(page: Page) {
  await page.getByRole('button', { name: 'Approve columns' }).click()
  await expect(page.getByText(/^Columns approved\./)).toBeVisible()
}

export async function loadOwnFiles(page: Page) {
  await startEmpty(page)
  for (const kind of ['purchase_order', 'goods_receipt', 'gstr2b'] as const) {
    await addFile(page, kind)
    await approveColumns(page)
  }
  await addFile(page, 'invoice')
  await page.getByRole('combobox', { name: 'Item code' }).selectOption('Mystery Code')
  await approveColumns(page)
}

export async function checkInvoices(page: Page) {
  await page.goto('/files')
  await page.getByRole('button', { name: 'Check invoices' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
}

export function detail(page: Page) {
  return page.getByRole('article')
}

export function paise(amount: string): bigint {
  return BigInt(amount.replaceAll(/[^\d]/g, ''))
}
