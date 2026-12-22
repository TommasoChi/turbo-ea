const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const { execFileSync, spawnSync } = require('node:child_process')

const script = path.join(__dirname, 'git-guards.cjs')
const zero = '0'.repeat(40)
const term = 'ExamplePrivateName'
function repo(t) {
  const cwd = fs.mkdtempSync(path.join(os.tmpdir(), 'tea guard '))
  t.after(() => fs.rmSync(cwd, { force: true, recursive: true }))
  const env = { ...process.env, GIT_CONFIG_NOSYSTEM: '1', GIT_CONFIG_GLOBAL: path.join(cwd, 'empty.config') }
  for (const key of ['GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE']) delete env[key]
  const git = (...args) => execFileSync('git', args, { cwd, env, encoding: 'utf8' }).trim()
  git('init', '-q', '-b', 'main')
  git('config', 'user.name', 'Test')
  git('config', 'user.email', 'test@example.invalid')
  const terms = path.join(cwd, '.git', 'turbo-ea-private-terms.txt')
  fs.writeFileSync(terms, '\uFEFF' + term + '\r\nother.literal\n')
  const write = (name, value) => fs.writeFileSync(path.join(cwd, name), value)
  const run = (event, arg = '', input = '') => spawnSync(process.execPath, [script, event, arg],
    { cwd, env, input, encoding: 'utf8' })
  write('message', 'normal message')
  return { git, run, write, terms, cwd, env }
}
function blocked(result, reason) {
  assert.equal(result.status, 1, result.stderr)
  assert.match(result.stderr, reason)
  assert.ok(!result.stderr.toLowerCase().includes(term.toLowerCase()))
}
function allowed(result) {
  assert.equal(result.status, 0, result.stderr)
}

test('primary checkout blocks commits even on a feature branch', t => {
  const { git, run } = repo(t)
  git('switch', '-q', '-c', 'feat/test')
  blocked(run('primary'), /primary checkout/)
})

test('only new staged lines and paths are scanned, including a partial stage', t => {
  const { git, run, write } = repo(t)
  write('a.md', term + '\nold\n')
  git('add', 'a.md')
  git('commit', '-qm', 'historical')
  write('a.md', term + '\nnew\n')
  git('add', 'a.md')
  write('a.md', 'prefix' + term.toUpperCase() + 'suffix')
  allowed(run('staged'))
  git('add', 'a.md')
  write('a.md', 'now clean')
  blocked(run('staged'), /private term/i)
  git('add', 'a.md')
  allowed(run('staged'))
  write(term + '.md', '')
  git('add', term + '.md')
  blocked(run('staged'), /private term/i)
})

test('block messages and branch names without printing the term', t => {
  const { write, run, git } = repo(t)
  write('message', 'Title\n\n' + term.toLowerCase())
  blocked(run('commit-msg', 'message'), /private term/i)
  write('message', 'otherXliteral')
  allowed(run('commit-msg', 'message'))
  git('switch', '-q', '-c', 'feat/' + term)
  blocked(run('staged'), /private term/i)
})

test('empty or missing private list fails closed', t => {
  const { terms, run } = repo(t)
  fs.writeFileSync(terms, ' \n')
  blocked(run('staged'), /private terms file/i)
  fs.unlinkSync(terms)
  blocked(run('staged'), /private terms file/i)
})

test('pre-push detects an intermediate commit even after cleanup, and checks all refs', t => {
  const { git, run, write } = repo(t)
  const commit = (text, message) => {
    write('a.md', text)
    git('add', 'a.md')
    git('commit', '-qm', message)
    return git('rev-parse', 'HEAD')
  }
  const base = commit(term, 'already published')
  git('update-ref', 'refs/remotes/origin/main', base)
  const clean = commit('clean', 'clean up')
  const update = (id, name = 'feature', old = zero) => 'refs/heads/feature ' + id + ' refs/heads/' + name + ' ' + old + '\n'
  allowed(run('pre-push', 'origin', update(clean)))
  blocked(run('pre-push', 'origin', update(clean, term)), /private term/i)
  const bad = commit(term, 'bad')
  const end = commit('clean', 'remove')
  blocked(run('pre-push', 'origin', update(clean) + update(end, 'second', clean)), /private term/i)
  allowed(run('pre-push', 'origin', update(end, 'second', bad)))
  allowed(run('pre-push', 'origin', '(delete) ' + zero + ' refs/heads/feature ' + end + '\n'))
})

test('pre-push catches commit messages and annotated tags', t => {
  const { git, run } = repo(t)
  git('commit', '--allow-empty', '-qm', 'initial')
  const base = git('rev-parse', 'HEAD')
  git('update-ref', 'refs/remotes/origin/main', base)
  git('tag', '-a', 'v1', '-m', term)
  const tag = git('rev-parse', 'v1')
  blocked(run('pre-push', 'origin', 'refs/tags/v1 ' + tag + ' refs/tags/v1 ' + zero + '\n'), /private term/i)
  git('commit', '--allow-empty', '-qm', term)
  blocked(run('pre-push', 'origin', 'refs/heads/main ' + git('rev-parse', 'HEAD') + ' refs/heads/main ' + base + '\n'), /private term/i)
})

test('install locally without changing existing hooks and protect a real commit', t => {
  const { git, run, cwd, env } = repo(t)
  git('config', 'core.hooksPath', 'legacy')
  fs.mkdirSync(path.join(cwd, 'legacy'))
  fs.writeFileSync(path.join(cwd, 'legacy/pre-commit'), '#!/bin/sh\necho keep\n', { mode: 0o755 })
  const install = run('--install')
  if (spawnSync('git', ['hook', 'list', 'pre-commit'], { cwd, env }).status !== 0) {
    blocked(install, /Git 2\.54/)
    return
  }
  allowed(install)
  allowed(run('--install'))
  assert.equal(git('config', 'core.hooksPath'), 'legacy')
  assert.match(git('hook', 'list', 'pre-commit'), /hookdir/)
  const commit = spawnSync('git', ['commit', '--allow-empty', '-m', 'test'], { cwd, env, encoding: 'utf8' })
  assert.notEqual(commit.status, 0)
  assert.match(commit.stderr, /primary checkout/)
})

test('install refuses an unrelated file or a shared guard without overwriting it', t => {
  const { cwd, run } = repo(t)
  const guard = path.join(cwd, '.git', 'turbo-ea-guards.cjs')
  fs.writeFileSync(guard, 'unrelated')
  const result = run('--install')
  if (/Git 2\.54/.test(result.stderr)) return
  blocked(result, /another installation/)
  assert.equal(fs.readFileSync(guard, 'utf8'), 'unrelated')
  const old = '// Turbo EA local Git guards. Old version'
  fs.writeFileSync(guard, old)
  const copy = path.join(cwd, 'shared.cjs')
  fs.linkSync(guard, copy)
  blocked(run('--install'), /another installation/)
  assert.equal(fs.readFileSync(copy, 'utf8'), old)
  fs.unlinkSync(copy)
  allowed(run('--install'))
  assert.deepEqual(fs.readFileSync(guard), fs.readFileSync(script))
})
