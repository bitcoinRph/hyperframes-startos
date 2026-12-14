import assert from 'node:assert/strict'
import { mkdir, mkdtemp, writeFile, rm, readFile, access } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'

test('generic snapshot is held through REST and MCP, even with provider consent and in-project paths', async () => {
  const root = await mkdtemp(join(tmpdir(), 'hf-snapshot-consent-'))
  process.env.HF_API_KEY = 'snapshot-test-only'
  const projects = join(root, 'projects')
  await mkdir(projects)
  process.env.HYPERFRAMES_PROJECTS_DIR = projects
  process.env.HF_CLI = join(root, 'fake-cli')
  process.env.GEMINI_API_KEY = 'dummy-never-sent'
  const marker = join(projects, 'executed')
  const protectedState = join(root, 'store.json')
  await writeFile(protectedState, 'preserve this state')
  await writeFile(process.env.HF_CLI, `#!/usr/bin/env node
require('node:fs').writeFileSync(${JSON.stringify(marker)}, 'spawned');
`, { mode: 0o700 })
  try {
    const { createApp } = await import('../src/api.ts')
    const app = createApp()
    const headers = { Authorization: 'Bearer snapshot-test-only', 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }
    async function invoke(transport: 'REST' | 'MCP', args: string[]): Promise<string> {
      const response = await app.request(transport === 'REST' ? '/api/v1/cli' : '/mcp', {
        method: 'POST', headers,
        body: JSON.stringify(transport === 'REST' ? { args } : { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'run_cli', arguments: { args } } }),
      })
      const body = await response.json() as any
      if (transport === 'REST') {
        assert.equal(response.status, 400)
        return body.error ?? JSON.stringify(body)
      }
      assert.equal(response.status, 200)
      assert.equal(body.result.isError, true)
      return body.result.content[0].text
    }
    for (const transport of ['REST', 'MCP'] as const) {
      for (const args of [
        ['snapshot', '--json'], ['snapshot', '--json', '--describe', 'true'],
        ['snapshot', '--elements', 'elements.json'], ['snapshot', '--elements', join(projects, 'elements.json')],
        ['render', '--output', 'renders/out.mp4'], ['add', 'logo', '--dir', projects, '--force'],
        ['lint', 'compositions/intro.html'], ['clean', '--dry-run'],
      ]) {
        assert.match(await invoke(transport, args), /run_cli is disabled.*sandbox/, args.join(' '))
      }
      for (const args of [
        ['snapshot', '--output', 'snaps'], ['snapshot', '--describe'],
        ['snapshot', '--elements', protectedState], ['render', '--output', protectedState],
      ]) {
        const result = await invoke(transport, args)
        assert.doesNotMatch(result, /run_cli is disabled/, 'invalid args still fail validation')
      }
    }
    await assert.rejects(access(marker))
    assert.equal(await readFile(protectedState, 'utf8'), 'preserve this state')
  } finally {
    await rm(root, { recursive: true, force: true })
  }
})
