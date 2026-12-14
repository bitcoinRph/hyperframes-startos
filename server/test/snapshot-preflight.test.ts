import assert from 'node:assert/strict'
import { mkdtempSync, mkdirSync, rmSync, symlinkSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
import { snapshotConsentArgs } from '../src/ops.ts'
import { assertAllowedCli, assertPathsInside } from '../src/util/cli.ts'

// Keep the old consent/path-preflight cases even while generic execution is
// held. These checks are useful defense in depth, not a filesystem sandbox.
test('snapshot consent normalization preserves all former valid cases', () => {
  for (const [input, value] of [
    [[], 'false'], [['--describe', 'true'], 'true'], [['--describe=true'], 'true'],
    [['--describe', 'false'], 'false'], [['--describe=false'], 'false'],
    [['--describe', 'Is the logo visible?'], 'Is the logo visible?'],
    [['--describe=Is the logo visible?'], 'Is the logo visible?'],
    [['--elements', 'elements.json'], 'false'], [['compositions/intro.html'], 'false'],
  ] as [string[], string][]) {
    const args = snapshotConsentArgs(['snapshot', '--json', ...input])
    assert.deepEqual(args.slice(-2), ['--describe', value], input.join(' '))
  }
})

test('snapshot consent and path preflight retain the prior refusal table', () => {
  const root = mkdtempSync(join(tmpdir(), 'hf-snapshot-preflight-'))
  const project = join(root, 'projects', 'demo')
  const outside = join(root, 'state')
  mkdirSync(project, { recursive: true })
  mkdirSync(outside)
  symlinkSync(outside, join(project, 'escape'))
  try {
    for (const input of [
      ['--describe'], ['--describe='], ['--describe', '--json'], ['--describe', ' '],
      ['--describe', 'true', '--describe=false'], ['--describe=false', '--describe', 'true'],
      ['--describe=false', '--describe=false'], ['--no-describe'], ['--no-describe=true'],
      ['--', '--describe=true'], ['--zoom', '--describe=true'], ['--zoom'],
      ['--zoom', '--no-end'], ['-o'], ['--zoom-scale'],
      ['--elements'], ['--elements', '--describe=true'], ['--out'], ['--output-dir'],
    ]) {
      assert.throws(() => snapshotConsentArgs(['snapshot', '--json', ...input]), undefined, input.join(' '))
    }
    for (const input of [
      ['snapshot', '--elements', outside], ['snapshot', `--elements=${outside}`],
      ['snapshot', '--elements', '../state'], ['snapshot', '--output', 'snaps'],
      ['snapshot', '--output', outside], ['snapshot', `--output=${outside}`],
      ['snapshot', `-o=${outside}`], ['snapshot', `-o${outside}`],
      ['snapshot', join(root, 'outside.html')], ['snapshot', '../outside.html'],
      ['render', `--output=${outside}`], ['render', '-o', outside], ['render', `-o${outside}`],
      ['render', '--variables-file', outside], ['render', '--frames-cache-dir=../cache'],
      ['add', 'logo', '--dir', root], ['add', 'logo', '--dir=../other'],
      ['lint', root], ['clean', '..'], ['measure', 'probe', join(root, 'fake-cli')],
      ['render', 'escape/victim'],
    ]) {
      assert.throws(() => { assertAllowedCli(input); assertPathsInside(input, project) }, undefined, input.join(' '))
    }
    for (const input of [
      ['render', '--output', 'renders/out.mp4'], ['render', `-o${join(project, 'renders/out.mp4')}`],
      ['add', 'logo', '--dir', project, '--force'], ['lint', 'compositions/intro.html'], ['clean', '--dry-run'],
    ]) {
      assert.doesNotThrow(() => { assertAllowedCli(input); assertPathsInside(input, project) }, input.join(' '))
    }
  } finally {
    rmSync(root, { recursive: true, force: true })
  }
})
