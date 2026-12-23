import { WITH_LLM } from './addresses.ts'
import { addFile, approveColumns, expect, openSample, startEmpty, test } from './office.ts'

test.describe('with an LLM', () => {
  test.use({ baseURL: WITH_LLM })

  test('a suggested column is labelled and still needs approval', async ({ page }) => {
    await startEmpty(page)
    await addFile(page, 'invoice')
    await expect(page.getByRole('combobox', { name: 'Item code' })).toHaveValue('Mystery Code')
    await expect(page.getByText('suggested by an LLM (pretend-model)')).toBeVisible()
    await expect(page.getByRole('row', { name: /^Item code/ })).toContainText('The header sounds like an item code.')
    await approveColumns(page)
  })

  test('a written message is labelled and must be approved', async ({ page }) => {
    await openSample(page, '/exceptions?type=duplicate_invoice')
    await page.getByRole('button', { name: 'Write with LLM' }).click()
    await expect(page.getByText('Written by LLM (pretend-model)')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Approve message' })).toBeVisible()
    await expect(page.getByRole('button', { name: 'Copy message' })).toBeHidden()
  })

  test('invented text is refused and the standard reason stays', async ({ page }) => {
    await openSample(page, '/exceptions?type=duplicate_invoice')
    await page.getByRole('button', { name: 'Reword with LLM' }).click()
    await expect(page.getByRole('alert')).toContainText('The standard reasons above still apply.')
    await expect(page.getByText('9999')).toBeHidden()
    await expect(page.getByText('This looks like a second copy of invoice').first()).toBeVisible()
  })
})

test('without an LLM no LLM button is offered', async ({ page }) => {
  await openSample(page, '/exceptions')
  await expect(page.getByText('Standard text')).toBeVisible()
  await expect(page.getByRole('button', { name: /LLM/ })).toHaveCount(0)
})
