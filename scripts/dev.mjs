import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(fileURLToPath(new URL('.', import.meta.url)), '..')
const target = process.argv[2]
const windows = process.platform === 'win32'
let command
let args

if (target === 'backend') {
  const python = resolve(root, windows ? 'backend/.venv/Scripts/python.exe' : 'backend/.venv/bin/python')
  if (!existsSync(python)) {
    console.error('Backend virtual environment is missing. Run npm.cmd run setup first.')
    process.exit(1)
  }
  command = python
  args = [
    '-m', 'uvicorn', 'app.main:app', '--app-dir', 'backend',
    '--host', process.env.MOSHI_HOST ?? '127.0.0.1',
    '--port', process.env.MOSHI_PORT ?? '8000', '--reload',
  ]
} else if (target === 'frontend') {
  command = windows ? 'npm.cmd' : 'npm'
  args = ['--prefix', 'frontend', 'run', 'dev', '--', '--host', '127.0.0.1', '--port', '5173']
} else {
  console.error('Expected target "backend" or "frontend".')
  process.exit(2)
}

const child = spawn(command, args, { cwd: root, stdio: 'inherit', shell: windows })
const stop = () => child.kill('SIGINT')
process.on('SIGINT', stop)
process.on('SIGTERM', stop)
child.on('error', (error) => {
  console.error(`Could not start ${target}: ${error.message}`)
  process.exitCode = 1
})
child.on('exit', (code, signal) => {
  process.exitCode = code ?? (signal ? 1 : 0)
})
