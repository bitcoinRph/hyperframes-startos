import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, rmSync, symlinkSync } from 'node:fs'
import { mkdtemp, symlink, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { buildRenderArgs } from '../src/jobs.ts'
import { frontmatterDescription } from '../src/skills.ts'
import { assertAllowedCli, assertPathsInside, parseJsonOutput } from '../src/util/cli.ts'
import { assertProjectName, resolveInside } from '../src/util/paths.ts'

test('project names are constrained', () => {
  assert.equal(assertProjectName('my-video_2'), 'my-video_2')
  for (const bad of ['', '-x', 'A', 'a b', '../x', 'a'.repeat(65)]) {
    assert.throws(() => assertProjectName(bad), new RegExp('project name'))
  }
})

test('resolveInside refuses escapes, lexical and via symlink', async () => {
  const root = await mkdtemp(join(tmpdir(), 'hf-root-'))
  const outside = await mkdtemp(join(tmpdir(), 'hf-outside-'))
  await writeFile(join(outside, 'secret.txt'), 'x')
  await symlink(outside, join(root, 'link'))
  assert.equal(await resolveInside(root, 'index.html'), join(root, 'index.html'))
  assert.equal(await resolveInside(root, 'a/b/../c.txt'), join(root, 'a/c.txt'))
  await assert.rejects(resolveInside(root, '../x'), /escapes/)
  // A leading slash is treated as project-relative, so REST paths like /files/index.html work.
  assert.equal(await resolveInside(root, '/etc/passwd'), join(root, 'etc/passwd'))
  await assert.rejects(resolveInside(root, 'link/secret.txt'), /outside/)
})

test('render args are validated and quoted-free', () => {
  const { args, output, isDir } = buildRenderArgs(
    { project: 'demo', format: 'webm', fps: '30000/1001', quality: 'delivery', outputName: 'final', variables: { title: 'Q4' } },
    '/p/demo',
  )
  assert.equal(output, 'renders/final.webm')
  assert.equal(isDir, false)
  assert.deepEqual(args.slice(0, 2), ['render', '/p/demo'])
  assert.ok(args.includes('--variables'))
  assert.throws(() => buildRenderArgs({ project: 'demo', outputName: '../x' }, '/p'), /outputName/)
  assert.throws(() => buildRenderArgs({ project: 'demo', fps: '30; rm -rf' }, '/p'), /fps/)
  assert.throws(() => buildRenderArgs({ project: 'demo', extraArgs: ['--docker'] }, '/p'), /not allowed/)
  const seq = buildRenderArgs({ project: 'demo', format: 'png-sequence', outputName: 'frames' }, '/p')
  assert.equal(seq.output, 'renders/frames')
  assert.equal(seq.isDir, true)
})

test('run_cli allowlist blocks hosted and interactive commands', () => {
  assertAllowedCli(['timeline', '--json'])
  assertAllowedCli(['audio', '--json'])
  assertAllowedCli(['measure', 'probe', 'ref.mp4', '--json'])
  assertAllowedCli(['diff', 'original.mp4', 'renders/final.mp4', '--json'])
  assertAllowedCli(['memory', '--json'])
  assertAllowedCli(['templates', 'list'])
  for (const cmd of ['publish', 'cloud', 'auth', 'preview', 'init', 'feedback', 'telemetry', 'catch-up', 'share', 'billing', 'update']) {
    assert.throws(() => assertAllowedCli([cmd]), /not available/)
  }
  assert.throws(() => assertAllowedCli(['render', '--docker']), /--docker/)
})

test('run_cli keeps every path inside the working directory and refuses symlinks', () => {
  const root = mkdtempSync(join(tmpdir(), 'hf-cli-paths-'))
  const projects = join(root, 'projects')
  const cwd = join(projects, 'demo')
  const state = join(root, 'state')
  mkdirSync(cwd, { recursive: true })
  mkdirSync(state)
  try {
    assertPathsInside(['snapshot', '.', '--elements', 'elements.json', '--json'], cwd)
    assertPathsInside(['render', join(cwd, 'compositions/intro.html'), `-o${join(cwd, 'renders/a.mp4')}`], cwd)
    assertPathsInside(['render', '--variables', '{"title":"a/b"}', '--vp9-cpu-used=-8', '--'], cwd)
    assertPathsInside(['lint', join(projects, 'other')], projects)
    for (const args of [
      ['snapshot', '--elements', join(state, 'store.json')],
      ['snapshot', `--elements=${join(state, 'store.json')}`],
      ['snapshot', '../other'],
      ['render', `-o${join(projects, 'other/x.mp4')}`],
      ['render', `-o=${join(root, 'home/x.mp4')}`],
      ['render', `--frames-cache-dir=${join(cwd, '../cache')}`],
      ['add', 'logo', '--dir', projects],
      ['clean', '..'],
      ['lint', join(projects, 'demo2')],
    ]) {
      assert.throws(() => assertPathsInside(args, cwd), /inside|leave/, args.join(' '))
    }
    symlinkSync(state, join(cwd, 'linked'))
    symlinkSync(join(state, 'not-yet-created'), join(cwd, 'dangling'))
    for (const rel of ['linked/store.json', 'dangling', `--elements=${join(cwd, 'linked/store.json')}`]) {
      assert.throws(() => assertPathsInside(['snapshot', '--elements', rel], cwd), /symlink/, rel)
    }
    symlinkSync(state, join(projects, 'alias'))
    assert.throws(() => assertPathsInside(['snapshot', '--elements', 'x.json'], join(projects, 'alias')), /symlink/)
    // snapshot output may delete an in-project directory; generic run_cli still refuses it.
    for (const args of [['snapshot', '--output', 'snaps'], ['snapshot', '-o', 'snaps'], ['snapshot', '-osnaps'], ['snapshot', '--out=snaps'], ['snapshot', '--output-dir', 'snaps']]) {
      assert.throws(() => assertAllowedCli(args), /snapshot tool/, args.join(' '))
    }
    assertAllowedCli(['snapshot', 'compositions/intro.html', '--elements', 'elements.json', '--json'])
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})

test('run_cli upgrade cannot replace the pinned CLI', () => {
  assertAllowedCli(['upgrade', '--check'])
  assertAllowedCli(['upgrade', '--check', '--json'])
  assertAllowedCli(['upgrade', '--project'])
  assertAllowedCli(['upgrade', '--project', '--json'])
  assert.throws(() => assertAllowedCli(['upgrade']), /upgrade --check/)
  assert.throws(() => assertAllowedCli(['upgrade', '--yes']), /--yes/)
  assert.throws(() => assertAllowedCli(['upgrade', '-y']), /-y/)
  assert.throws(() => assertAllowedCli(['upgrade', '--check', '--yes']), /--yes/)
  assert.throws(() => assertAllowedCli(['upgrade', '--project', '/data']), /\/data/)
})

test('parseJsonOutput finds the trailing JSON document', () => {
  assert.deepEqual(parseJsonOutput('progress 1\nprogress 2\n{"ok":true}\n'), { ok: true })
  assert.equal(parseJsonOutput('no json here'), null)
})

test('skill descriptions are read from folded, literal and plain frontmatter', () => {
  const plain = '---\nname: a\ndescription: One line.\n---\n# A'
  const folded = '---\nname: b\ndescription: >\n  Two\n  lines.\n---\n# B'
  const literal = '---\nversion: 3.2.0 # x\nname: c\ndescription: |\n  Literal block,\n  second line.\nargument-hint: "[x]"\n---\n# C'
  assert.equal(frontmatterDescription(plain), 'One line.')
  assert.equal(frontmatterDescription(folded), 'Two lines.')
  assert.equal(frontmatterDescription(literal), 'Literal block, second line.')
  assert.equal(frontmatterDescription('# no frontmatter'), '')
})
