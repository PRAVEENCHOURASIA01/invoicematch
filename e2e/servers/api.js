import { execFileSync, spawn } from 'node:child_process'
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const port = process.argv[2] ?? '8151'
const root = resolve(import.meta.dirname, '../..')
const folder = mkdtempSync(join(tmpdir(), 'invoicematch-e2e-'))
const config = join(folder, 'config')
cpSync(join(root, 'config'), config, { recursive: true })

const limits = join(config, 'limits.toml')
const raised = readFileSync(limits, 'utf-8')
  .replace(/^per_workspace = .*$/m, 'per_workspace = 5000')
  .replace(/^new_workspaces_per_address = .*$/m, 'new_workspaces_per_address = 1000')
  .replace(/^new_workspaces_per_day = .*$/m, 'new_workspaces_per_day = 1000')
writeFileSync(limits, raised)

const options = {
  cwd: join(root, 'backend'),
  env: { ...process.env, CONFIG_FOLDER: config, DATABASE_URL: `sqlite:///${join(folder, 'test.db')}` },
}
execFileSync('uv', ['run', 'alembic', 'upgrade', 'head'], options)
const command = ['run', 'uvicorn', '--factory', 'invoicematch.api.app:create_app', '--port', port]
const server = spawn('uv', [...command, '--log-level', 'warning'], { ...options, stdio: 'inherit' })
server.on('exit', (code) => process.exit(code ?? 0))
for (const signal of ['SIGTERM', 'SIGINT']) process.on(signal, () => server.kill('SIGTERM'))
