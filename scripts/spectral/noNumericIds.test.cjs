// Run from the repository root with the local Spectral CLI and OWASP ruleset installed:
// node --test scripts/spectral/noNumericIds.test.cjs
const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const path = require('node:path')
const test = require('node:test')

test('no-numeric-ids checks numeric alternatives without rejecting nullable identifiers', () => {
  const uuid = { type: 'string', format: 'uuid' }
  const integer = { type: 'integer' }
  const optional = schema => ({ anyOf: [schema, { type: 'null' }] })
  const array = items => ({ type: 'array', items })
  const fields = {
    id: integer,
    ownerId: optional(integer),
    'parent-id': { anyOf: [uuid, integer] },
    actor_id: optional(uuid),
    group_id: optional({ type: 'string' }),
    card_id: optional(array({ type: 'string' })),
    link_id: optional(array(integer)),
    nested_id: optional({ anyOf: [uuid, { type: 'number' }] }),
    union_id: { type: ['integer', 'null'] },
    user_id: uuid,
    limit: integer,
  }
  const parameters = Object.entries(fields).map(([name, schema]) => ({ name, in: 'query', schema }))
  const spec = {
    openapi: '3.1.0',
    info: { title: 'Identifier checks', version: '1' },
    paths: { '/lookup': { get: { parameters, responses: { 200: { description: 'OK' } } } } },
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
  const hits = JSON.parse(result.stdout).filter(item => item.code === 'owasp:api1:2023-no-numeric-ids')
  assert.ok(hits.every(item => item.severity === 0))
  assert.deepEqual(hits.map(item => parameters[item.path[4]].name).sort(),
    ['id', 'link_id', 'nested_id', 'ownerId', 'parent-id', 'union_id'])
})
