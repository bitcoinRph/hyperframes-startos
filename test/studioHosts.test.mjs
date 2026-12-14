import assert from 'node:assert/strict'
import { test } from 'node:test'
import { allowedStudioHosts } from '../startos/studioHosts.ts'

test('keeps ordinary Studio hosts and deduplicates them', () => {
  assert.deepEqual(
    allowedStudioHosts([
      'http://studio@10.0.3.1:54072',
      'https://studio@detached-windows.local:52985',
      'http://studio@10.0.3.1:54072',
      'https://studio@[::1]:52985',
    ]),
    ['10.0.3.1', 'detached-windows.local', '[::1]'],
  )
})

test('skips only scoped IPv6 link-local URLs that Node cannot parse', () => {
  assert.deepEqual(
    allowedStudioHosts([
      'http://studio@[fe80::1266:6aff:fe00:0%3]:54072',
      'https://studio@[fe80::3e2c:90ca:e5eb:f910%2]:52985',
      'http://studio@startos.internal:54072',
    ]),
    ['startos.internal'],
  )
})

test('rejects malformed or injected host entries instead of widening allowlist', () => {
  for (const input of [
    'http://studio@[fe80::1%3]@evil.test:54072',
    'http://studio@[fe80::1%3]:54072/extra',
    'http://studio@[2001:db8::1%3]:54072',
    'javascript:alert(1)',
    'http://studio@[fe80::1%25z]:54072',
  ]) {
    assert.throws(() => allowedStudioHosts([input]), { name: 'TypeError' }, input)
  }
})

test('does not drop an ordinary global IPv6 address', () => {
  assert.deepEqual(allowedStudioHosts(['http://studio@[2001:db8::1]:54072']), ['[2001:db8::1]'])
})
