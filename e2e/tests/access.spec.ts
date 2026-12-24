import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'
import { addFile, expect, openSample, startEmpty, test } from './office.ts'

const PAGES = {
  overview: ['/', 'Open exceptions by type'],
  files: ['/files', 'Purchase Register.xlsx'],
  exceptions: ['/exceptions', 'Rows side by side'],
  invoices: ['/invoices', 'In GSTR-2B as'],
  log: ['/log', 'Invoice waiting for GSTR-2B'],
} as const

async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).analyze()
  expect(violations.map(({ id, nodes }) => `${id}: ${nodes[0]?.html}`)).toEqual([])
}

async function expectNoSidewaysScroll(page: Page) {
  const widths = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
  expect(widths[0]).toBeLessThanOrEqual(widths[1] ?? 0)
}

for (const colorScheme of ['light', 'dark'] as const) {
  test.describe(`in ${colorScheme} mode`, () => {
    test.use({ colorScheme })

    test('the start page is accessible', async ({ page }) => {
      await page.goto('/')
      await expect(page.getByRole('button', { name: 'Load sample data' })).toBeVisible()
      await expectAccessible(page)
    })

    for (const [name, [path, text]] of Object.entries(PAGES)) {
      test(`the ${name} page is accessible`, async ({ page }) => {
        await openSample(page, path)
        await expect(page.getByText(text).first()).toBeVisible()
        await expectAccessible(page)
      })
    }

    test('the mapping page is accessible', async ({ page }) => {
      await startEmpty(page)
      await addFile(page, 'invoice')
      await expect(page.getByRole('button', { name: 'Approve columns' })).toBeVisible()
      await expectAccessible(page)
    })
  })
}

test.describe('on a phone', () => {
  test.use({ viewport: { width: 375, height: 812 } })

  test('no page scrolls sideways', async ({ page }) => {
    await openSample(page)
    for (const [path, text] of Object.values(PAGES)) {
      if (path === '/exceptions') continue
      await page.goto(path)
      await expect(page.getByText(text).first()).toBeVisible()
      await expectNoSidewaysScroll(page)
    }
  })

  test('the queue shows the list first and then one invoice', async ({ page }) => {
    await openSample(page, '/exceptions')
    const list = page.getByRole('navigation', { name: 'Exceptions' })
    await list.getByRole('link').nth(2).click()
    await expect(page.getByRole('article')).toBeVisible()
    await expect(list).toBeHidden()
    await expectNoSidewaysScroll(page)
    await page.getByRole('link', { name: '← All exceptions' }).click()
    await expect(list).toBeVisible()
  })
})

test('the page is served with the security headers of the live site', async ({ page }) => {
  const headers = (await page.goto('/'))?.headers() ?? {}
  expect(headers['content-security-policy']).toContain("default-src 'self'")
  expect(headers['x-content-type-options']).toBe('nosniff')
})
