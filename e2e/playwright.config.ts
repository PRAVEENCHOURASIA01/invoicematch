import { defineConfig, devices } from '@playwright/test'
import { WITHOUT_LLM, WITH_LLM } from './tests/addresses.ts'

const API = 'http://127.0.0.1:8151'
const API_WITH_LLM = 'http://127.0.0.1:8152'
const LLM = 'http://127.0.0.1:11551'

const web = (address: string, api: string) => ({
  command: `npx vite preview --bypass-lock --host 127.0.0.1 --strictPort --port ${new URL(address).port}`,
  cwd: '../frontend',
  env: { API_URL: api },
  url: address,
})

const api = (address: string, env: Record<string, string>) => ({
  command: `node servers/api.js ${new URL(address).port}`,
  env: { COOKIE_SECURE: 'false', ...env },
  url: `${address}/openapi.json`,
})

const onGitHub = Boolean(process.env.CI)

export default defineConfig({
  testDir: 'tests',
  fullyParallel: true,
  forbidOnly: onGitHub,
  workers: onGitHub ? 2 : 4,
  timeout: onGitHub ? 60_000 : 20_000,
  expect: { timeout: onGitHub ? 15_000 : 4_000 },
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    ...devices['Desktop Chrome'],
    viewport: { width: 1360, height: 850 },
    baseURL: WITHOUT_LLM,
    actionTimeout: onGitHub ? 15_000 : 5_000,
    trace: 'retain-on-failure',
  },
  webServer: [
    { command: 'node servers/llm.js 11551', url: LLM },
    api(API, { LLM_PROVIDER: 'off' }),
    api(API_WITH_LLM, { LLM_PROVIDER: 'ollama', LLM_MODEL: 'pretend-model', OLLAMA_URL: LLM }),
    web(WITHOUT_LLM, API),
    web(WITH_LLM, API_WITH_LLM),
  ],
})
