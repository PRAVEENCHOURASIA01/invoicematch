import { expect, openSample, paise, test } from './office.ts'

test('one click shows checked sample invoices without signing up', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('The sample data is simulated.')).toBeVisible()
  await page.getByRole('button', { name: 'Load sample data' }).click()
  await expect(page.getByRole('heading', { name: 'Money at risk in open exceptions' })).toBeVisible()
  await expect(page.getByRole('row', { name: /^Invoices checked/ })).toContainText('239')
  await expect(page.getByText('Demo with simulated data. Not tax advice.')).toBeVisible()
})

test('every number of open exceptions opens exactly those invoices', async ({ page }) => {
  await openSample(page)
  const table = page.getByRole('region', { name: 'Open exceptions by type' })
  await expect(table.getByRole('row')).toHaveCount(9)
  for (const row of await table.getByRole('row').filter({ has: page.getByRole('link') }).all()) {
    const [name, amount] = await row.getByRole('link').allTextContents()
    await row.getByRole('link', { name: amount, exact: true }).click()
    const list = page.getByRole('navigation', { name: 'Exceptions' })
    await expect(list.getByRole('link')).toHaveCount(Number(amount))
    await expect(list.getByText(name ?? '')).toHaveCount(Number(amount))
    await page.goBack()
    await expect(table).toBeVisible()
  }
})

test('every invoice total on the overview opens exactly those invoices', async ({ page }) => {
  await openSample(page)
  const region = page.getByRole('region', { name: 'Invoices', exact: true })
  for (const name of ['Invoices checked', 'Cleared automatically', 'Needed review', 'Waiting for GSTR-2B']) {
    const link = region.getByRole('row', { name: new RegExp(`^${name}`) }).getByRole('link')
    const total = await link.textContent()
    await link.click()
    await expect(page.getByText(new RegExp(`^Showing \\d+ of ${total}`))).toBeVisible()
    const more = page.getByRole('button', { name: 'Show more' })
    while (await more.isVisible()) {
      const shown = await page.getByRole('row').count()
      await more.click()
      await expect.poll(() => page.getByRole('row').count()).toBeGreaterThan(shown)
    }
    await expect(page.getByRole('row')).toHaveCount(Number(total) + 1)
    await page.goBack()
    await expect(region).toBeVisible()
  }
})

test('money by type adds up to the headline amounts', async ({ page }) => {
  await openSample(page)
  const table = page.getByRole('region', { name: 'Open exceptions by type' })
  const headline = page.getByRole('region', { name: 'Money at risk in open exceptions' }).getByRole('link')
  await expect(headline).toHaveCount(2)
  const [overpayment, credit] = await headline.allTextContents()
  for (const [column, expected] of [[2, overpayment], [3, credit]] as const) {
    const cells = await table.locator(`tbody tr td:nth-child(${column + 1})`).allTextContents()
    const sum = cells.map(paise).reduce((total, part) => total + part, 0n)
    expect(sum).toBe(paise(expected ?? ''))
  }
})

test('exceptions are sorted by the money at risk', async ({ page }) => {
  await openSample(page, '/exceptions')
  const amounts = page.getByRole('navigation', { name: 'Exceptions' }).locator('.amount')
  await expect(amounts).toHaveCount(68)
  const found = (await amounts.allTextContents()).map(paise)
  expect(found).toEqual(found.toSorted((one, other) => (one > other ? -1 : 1)))
})
