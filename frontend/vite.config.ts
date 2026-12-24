import { readFileSync } from 'node:fs'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

type Hosting = { headers: { headers: { key: string; value: string }[] }[] }

const api = process.env.API_URL || 'http://127.0.0.1:8000'

function hostedHeaders(): Record<string, string> {
  const hosting: Hosting = JSON.parse(readFileSync(new URL('../vercel.json', import.meta.url), 'utf-8'))
  return Object.fromEntries(hosting.headers.flatMap((rule) => rule.headers.map(({ key, value }) => [key, value])))
}

export default defineConfig(({ isPreview }) => ({
  plugins: [react(), tailwindcss()],
  server: { proxy: { '/api': api } },
  preview: isPreview ? { headers: hostedHeaders() } : {},
}))
