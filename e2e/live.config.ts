import { defineConfig, devices } from '@playwright/test'
import { WITHOUT_LLM } from './tests/addresses.ts'

export default defineConfig({
  testDir: 'tests',
  grep: /one click|with the keyboard|own files are mapped|two visitors|delete everything/,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: {
    ...devices['Desktop Chrome'],
    viewport: { width: 1360, height: 850 },
    baseURL: WITHOUT_LLM,
    screenshot: 'only-on-failure',
  },
})
