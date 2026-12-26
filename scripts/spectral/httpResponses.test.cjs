// Run from the repository root with the Spectral CLI and the OWASP ruleset installed.
const assert = require('node:assert/strict')
const { spawnSync } = require('node:child_process')
const path = require('node:path')
const test = require('node:test')

test('HTTP exceptions distinguish anonymous operations and survey data from real response maps', () => {
  const operation = { responses: { 200: { description: 'OK' } } }
  const survey = { type: 'object', properties: { responses: { type: 'object' } } }
  // Spectral follows request-body references while evaluating $.paths..responses.
  const submit = name => ({
    ...operation,
    requestBody: {
      content: { 'application/json': { schema: { $ref: '#/components/schemas/' + name } } },
    },
  })
  const spec = {
    openapi: '3.1.0',
    info: { title: 'HTTP exceptions', version: '1' },
    paths: {
      '/survey': { post: submit('SubmitResponse') },
      '/other': { post: submit('Other') },
      '/api/health': { get: operation, post: operation },
      '/api/v1/auth/logout': { post: operation },
      '/api/v1/auth/login': { post: operation },
      '/api/v1/diagrams/public/{slug}/gate': { get: operation },
      '/api/v1/diagrams/public/{slug}': { get: operation },
      '/api/v1/extensions/mcp-manifest': { get: operation },
    },
    components: { schemas: { SubmitResponse: survey, Other: survey } },
  }
  const findings = lint(spec)
  const paths = code => new Set(findings.filter(hit => hit.code === code).map(hit => hit.path.join('.')))
  const other = 'components.schemas.Other.properties.responses'
  assert.deepEqual(paths('owasp:api8:2023-define-error-responses-401'), new Set([
    other, 'paths./survey.post.responses', 'paths./other.post.responses',
    'paths./api/health.post.responses', 'paths./api/v1/auth/login.post.responses',
    'paths./api/v1/diagrams/public/{slug}.get.responses',
  ]))
  for (const code of [
    'owasp:api8:2023-define-error-responses-500',
    'owasp:api4:2023-rate-limit-responses-429',
  ]) {
    const hits = paths(code)
    assert.ok(hits.has(other))
    assert.ok(hits.has('paths./api/health.get.responses'))
    assert.ok(!hits.has('components.schemas.SubmitResponse.properties.responses'))
  }
  assert.ok(paths('owasp:api2:2023-read-restricted').has('paths./api/v1/extensions/mcp-manifest.get'))
})

function lint(spec) {
  const result = spawnSync(process.execPath, [
    require.resolve('@stoplight/spectral-cli'), 'lint', '-', '--stdin-filepath', 'docs/api/openapi.json',
    '--ruleset', '.spectral.yaml', '--format', 'json', '--quiet',
  ], {
    cwd: path.resolve(__dirname, '../..'),
    input: JSON.stringify(spec),
    encoding: 'utf8',
  })
  assert.ifError(result.error)
  assert.equal(result.status, 1, result.stderr)
  return JSON.parse(result.stdout)
}

test('validation warnings follow request inputs, including inherited parameters and references', () => {
  const ok = { description: 'OK' }
  const responses = { 200: ok }
  const parameter = { in: 'query', name: 'q', schema: { type: 'string' } }
  const body = { content: { 'application/json': { schema: { type: 'object' } } } }
  const spec = {
    openapi: '3.1.0',
    info: { title: 'Validation', version: '1' },
    paths: {
      '/api/health': { get: { responses }, post: { responses, requestBody: body } },
      '/shared': { parameters: [parameter], get: { responses }, delete: { responses } },
      '/header': { patch: { responses, parameters: [{ ...parameter, in: 'header' }] } },
      '/ref': { put: { responses, requestBody: { $ref: '#/components/requestBodies/Body' } } },
      '/empty': { post: { responses, parameters: [] } },
      '/items/{id}': { get: { responses } },
      '/handled': {
        get: { parameters: [parameter], responses: { ...responses, 400: ok } },
        put: { requestBody: body, responses: { ...responses, 422: ok } },
        patch: { requestBody: body, responses: { ...responses, '4XX': ok } },
        post: { requestBody: body, responses: { ...responses, 401: ok, 500: ok } },
      },
    },
    components: { requestBodies: { Body: body } },
  }
  const warnings = lint(spec).filter(hit => hit.code === 'owasp:api8:2023-define-error-validation')
  assert.ok(warnings.every(hit => hit.severity === 1))
  assert.deepEqual(warnings.map(hit => hit.path.join('.')).sort(), [
    'paths./api/health.post.responses', 'paths./handled.post.responses',
    'paths./header.patch.responses', 'paths./items/{id}.get.responses',
    'paths./ref.put.responses', 'paths./shared.delete.responses', 'paths./shared.get.responses',
  ])
})

// Exercise the function directly too: Spectral runs custom rules inside a VM.
test('a nested response map retains the upstream check even without a top-level input', () => {
  const validationResponse = require('./validationResponse')
  const item = { get: {}, post: { requestBody: {} } }
  const check = (method, responses, nested = []) => validationResponse(responses, {}, {
    path: ['paths', '/example', method, ...nested, 'responses'],
    documentInventory: { resolved: { paths: { '/example': item } } },
  })
  assert.equal(check('get', {}), undefined)
  assert.equal(check('get', {}, ['callbacks', 'event', 'url', 'post']).length, 1)
  assert.equal(check('post', { 422: {} }), undefined)
  assert.equal(check('post', { 401: {} }).length, 1)
})
