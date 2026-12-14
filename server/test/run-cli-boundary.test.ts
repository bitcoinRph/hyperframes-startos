import assert from 'node:assert/strict'
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

// This test deliberately demonstrates the old TOCTOU with the unsandboxed
// low-level runner, then checks that neither generic transport reaches it.
test('a child can follow a swapped link after admission; generic REST/MCP refuse execution', async () => {
  const root = mkdtempSync(join(tmpdir(), 'hf-cli-race-'))
  const projects = join(root, 'projects')
  const project = join(projects, 'demo')
  const outside = join(root, 'state')
  const cli = join(root, 'fake-cli')
  mkdirSync(project, { recursive: true })
  mkdirSync(outside)
  mkdirSync(join(project, 'link'))
  writeFileSync(join(project, 'index.html'), '<html></html>')
  writeFileSync(join(outside, 'victim'), 'UNCHANGED')
  writeFileSync(cli, `#!/usr/bin/env node
const fs = require('node:fs');
const path = require('node:path');
if (process.argv[2] !== 'probe') {
  fs.writeFileSync(path.join(process.cwd(), 'spawned'), 'yes');
  process.exit(0);
}
process.stdout.write('READY\\n');
const deadline = Date.now() + 3000;
const timer = setInterval(() => {
  if (fs.existsSync(path.join(process.cwd(), 'release'))) {
    clearInterval(timer);
    fs.writeFileSync(path.join(process.cwd(), 'link', 'victim'), 'MUTATED');
    process.stdout.write('WROTE\\n');
  } else if (Date.now() > deadline) { clearInterval(timer); process.exit(2); }
}, 5);
`, { mode: 0o700 })
  process.env.HF_API_KEY = 'local-test-only'
  process.env.HYPERFRAMES_PROJECTS_DIR = projects
  process.env.HF_CLI = cli
  try {
    const { assertPathsInside, runCli } = await import('../src/util/cli.ts')
    const { createApp } = await import('../src/api.ts')
    const app = createApp()
    const headers = { Authorization: 'Bearer local-test-only', 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }

    assertPathsInside(['render', 'link/victim'], project)
    let released = false
    const result = await runCli(['probe'], { cwd: project, timeoutMs: 5000, onOutput(text) {
      if (released || !text.includes('READY')) return
      released = true
      renameSync(join(project, 'link'), join(project, 'original-link'))
      symlinkSync(outside, join(project, 'link'))
      writeFileSync(join(project, 'release'), 'go')
    } })
    assert.equal(result.exitCode, 0, result.stderr)
    assert.equal(readFileSync(join(outside, 'victim'), 'utf8'), 'MUTATED', 'real child followed the post-check swap')
    writeFileSync(join(outside, 'victim'), 'UNCHANGED')

    // Swap continuously while both real transports are invoked. The generic
    // admission must reject before any child, regardless of the observed link.
    let swapping = true
    let swaps = 0
    const swapper = (async () => {
      while (swapping) {
        if (existsSync(join(project, 'link'))) unlinkSync(join(project, 'link'))
        symlinkSync(outside, join(project, 'link'))
        swaps++
        await new Promise(resolve => setImmediate(resolve))
      }
    })()
    try {
      for (let i = 0; i < 12; i++) {
        const args = i % 2 === 0 ? ['render', 'index.html'] : ['render', 'link/victim']
        const rest = await app.request('/api/v1/cli', { method: 'POST', headers, body: JSON.stringify({ project: 'demo', args }) })
        assert.equal(rest.status, 400)
        const mcp = await app.request('/mcp', { method: 'POST', headers,
          body: JSON.stringify({ jsonrpc: '2.0', id: i, method: 'tools/call', params: { name: 'run_cli', arguments: { project: 'demo', args } } }) })
        assert.equal(mcp.status, 200)
        assert.equal((await mcp.json() as any).result.isError, true)
      }
    } finally {
      swapping = false
      await swapper
    }
    assert.ok(swaps > 0)
    process.env.HF_RUN_CLI_UNSAFE = '1'
    try {
      const rootRequest = await app.request('/api/v1/cli', { method: 'POST', headers,
        body: JSON.stringify({ args: ['info', '--json'] }) })
      assert.equal(rootRequest.status, 400)
      assert.match(await rootRequest.text(), /run_cli is disabled/)
    } finally {
      delete process.env.HF_RUN_CLI_UNSAFE
    }
    assert.equal(existsSync(join(project, 'spawned')), false)
    assert.equal(readFileSync(join(outside, 'victim'), 'utf8'), 'UNCHANGED')
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})
