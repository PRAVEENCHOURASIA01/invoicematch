import { WITHOUT_LLM } from './addresses.ts'
import { expect, openSample, test } from './office.ts'

test('two visitors never see each other’s data', async ({ page, browser }) => {
  await openSample(page, '/invoices')
  await page.getByRole('link', { name: 'KE-0129' }).click()
  await expect(page.getByRole('article')).toBeVisible()
  const address = page.url()

  const other = await browser.newContext({ baseURL: WITHOUT_LLM })
  const visitor = await other.newPage()
  await visitor.goto(address)
  await expect(visitor.getByRole('button', { name: 'Load sample data' })).toBeVisible()
  await visitor.getByRole('button', { name: 'Use my own files' }).click()
  await expect(visitor.getByRole('heading', { name: 'Files' })).toBeVisible()
  await visitor.goto(address)
  await expect(visitor.getByRole('alert')).toBeVisible()
  await expect(visitor.getByRole('article')).toBeHidden()
  await other.close()
})

test('an ended workspace leads back to the start', async ({ page, context }) => {
  await openSample(page)
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await context.clearCookies()
  await page.getByRole('link', { name: 'Invoices', exact: true }).click()
  await expect(page.getByText('Your last workspace has ended and its data was deleted.')).toBeVisible()
  await page.getByRole('button', { name: 'Load sample data' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
})

test('a visitor can delete everything', async ({ page }) => {
  await openSample(page)
  await page.getByRole('button', { name: 'Delete my data' }).click()
  await page.getByRole('button', { name: 'Keep my data' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
  await page.getByRole('button', { name: 'Delete my data' }).click()
  await page.getByRole('button', { name: 'Delete everything' }).click()
  await expect(page.getByRole('button', { name: 'Load sample data' })).toBeVisible()
  expect((await page.request.get('/api/dashboard')).status()).toBe(401)
})
