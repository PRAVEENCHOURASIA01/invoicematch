import { expect, openSample, startEmpty, test } from './office.ts'

test('a server error is explained and can be retried', async ({ page }) => {
  await openSample(page)
  await page.route('**/api/dashboard', (route) => route.fulfill({ status: 500, body: 'broken' }))
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('Something went wrong on the server.')
  await page.unroute('**/api/dashboard')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible()
})

test('a lost connection is explained and can be retried', async ({ page }) => {
  await openSample(page, '/log')
  await expect(page.getByRole('table')).toBeVisible()
  await page.route('**/api/results*', (route) => route.abort())
  await page.getByRole('link', { name: 'Invoices', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('The server could not be reached.')
  await page.unroute('**/api/results*')
  await page.getByRole('button', { name: 'Try again' }).click()
  await expect(page.getByRole('table')).toBeVisible()
})

test('a new workspace offers the next step on every page', async ({ page }) => {
  await startEmpty(page)
  for (const path of ['/', '/exceptions', '/invoices']) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: 'Nothing has been checked yet' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Go to files' })).toBeVisible()
  }
  await page.getByRole('button', { name: 'Load sample data' }).click()
  await expect(page.getByRole('table')).toBeVisible()
})

test('loading is announced', async ({ page }) => {
  await openSample(page)
  const { promise: held, resolve: release } = Promise.withResolvers<void>()
  await page.route('**/api/results*', async (route) => {
    await held
    await route.continue()
  })
  await page.goto('/invoices')
  await expect(page.getByRole('status', { name: 'Loading' })).toBeVisible()
  release()
  await expect(page.getByRole('table')).toBeVisible()
})

test('unknown addresses are explained', async ({ page }) => {
  await openSample(page, '/nothing-here')
  await expect(page.getByRole('heading', { name: 'This page does not exist' })).toBeVisible()
  await page.goto('/invoices/999999')
  await expect(page.getByRole('alert')).toBeVisible()
})
