// Run from the repository root with the Spectral CLI and the OWASP ruleset installed.
const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const path = require('node:path')
const test = require('node:test')

test('string-limit accepts positive byte limits only for binary files', () => {
  const file = { type: 'string', format: 'binary' }
  const properties = {
    bounded: { ...file, 'x-maxBytes': 2000 },
    missing: file,
    zero: { ...file, 'x-maxBytes': 0 },
    negative: { ...file, 'x-maxBytes': -1 },
    decimal: { ...file, 'x-maxBytes': 0.1 },
    text: { type: 'string', 'x-maxBytes': 500 },
    plain: { type: 'string' },
    nullable: { type: ['string', 'null'] },
    limited: { type: 'string', maxLength: 30 },
    choice: { type: 'string', enum: ['a', 'b'] },
    fixed: { type: 'string', const: 'ok' },
  }
  const spec = {
    openapi: '3.1.0',
    info: { title: 'Byte limits', version: '1' },
    paths: {},
    components: { schemas: { Payload: { type: 'object', properties } } },
  }
  const result = spawnSync(process.execPath, [
    require.resolve('@stoplight/spectral-cli'), 'lint', '-', '--ruleset', '.spectral.yaml',
    '--format', 'json', '--quiet',
  ], {
    cwd: path.resolve(__dirname, '../..'),
    input: JSON.stringify(spec),
    encoding: 'utf8',
  })
  assert.ifError(result.error)
  assert.equal(result.status, 1, result.stderr)
  const hits = JSON.parse(result.stdout).filter(item => item.code === 'owasp:api4:2023-string-limit')
  assert.ok(hits.every(item => item.severity === 0))
  assert.deepEqual(hits.map(item => item.path.at(-1)).sort(),
    ['decimal', 'missing', 'negative', 'nullable', 'plain', 'text', 'zero'])
})
