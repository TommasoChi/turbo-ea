const assert = require('node:assert/strict')
const { execFileSync, spawnSync } = require('node:child_process')
const fs = require('node:fs')
const os = require('node:os')
const path = require('node:path')
const test = require('node:test')

const helper = path.join(__dirname, 'restore-skills.cjs')
const zero = '0'.repeat(40)
const head = 'a'.repeat(40)
const linkType = process.platform === 'win32' ? 'junction' : 'dir'

function fixture(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'turbo ea skills '))
  t.after(() => fs.rmSync(root, { recursive: true, force: true }))
  const src = path.join(root, '.claude', 'skills')
  const dst = path.join(root, '.agents', 'skills')
  const script = path.join(root, 'scripts', 'quality', 'restore-skills.cjs')
  fs.mkdirSync(path.dirname(script), { recursive: true })
  fs.copyFileSync(helper, script)
  function skill(name) {
    const dir = path.join(src, name)
    fs.mkdirSync(dir, { recursive: true })
    fs.writeFileSync(path.join(dir, 'SKILL.md'), name)
    return dir
  }
  const run = (...args) => spawnSync(process.execPath, [script, ...args], { cwd: root, encoding: 'utf8' })
  return { root, src, dst, script, run, skill }
}

test('session startup restores only project skills and preserves correct links and private files', (t) => {
  const { root, src, dst, run, skill } = fixture(t)
  const target = skill('one')
  fs.mkdirSync(path.join(src, 'empty'))
  fs.symlinkSync(target, path.join(src, 'alias'), linkType)
  fs.mkdirSync(dst, { recursive: true })
  fs.writeFileSync(path.join(dst, 'private'), 'keep')
  assert.equal(run('--session-start').status, 0)
  const link = path.join(dst, 'one')
  assert.equal(fs.realpathSync(link), fs.realpathSync(target))
  const before = fs.lstatSync(link).ino
  skill('two')
  const result = run('--session-start')
  assert.equal(result.stdout, '')
  assert.equal(result.status, 0)
  assert.equal(fs.lstatSync(link).ino, before)
  assert.deepEqual(fs.readdirSync(dst).sort(), ['one', 'private', 'two'])
  assert.equal(fs.readFileSync(path.join(dst, 'private'), 'utf8'), 'keep')
  assert.equal(fs.existsSync(path.join(root, '.claude', 'plugins')), false)
})

test('conflicts stay intact, are reported and do not prevent the remaining repairs', (t) => {
  const { dst, run, skill } = fixture(t)
  skill('a')
  skill('b')
  const target = skill('c')
  fs.mkdirSync(path.join(dst, 'a'), { recursive: true })
  fs.symlinkSync(target, path.join(dst, 'b'), linkType)
  const result = run()
  assert.equal(result.status, 1)
  assert.match(result.stderr, /skills[\\/]a/)
  assert.match(result.stderr, /skills[\\/]b/)
  assert.equal(fs.lstatSync(path.join(dst, 'a')).isDirectory(), true)
  assert.equal(fs.realpathSync(path.join(dst, 'b')), fs.realpathSync(target))
  assert.equal(fs.realpathSync(path.join(dst, 'c')), fs.realpathSync(target))
  const session = run('--session-start')
  assert.equal(session.status, 0)
  assert.match(JSON.parse(session.stdout).systemMessage, /skills[\\/]a/)
})

test('a linked parent cannot redirect writes outside this checkout', (t) => {
  const { root, run, skill } = fixture(t)
  skill('one')
  const other = fixture(t)
  other.skill('outside')
  fs.symlinkSync(path.join(other.root, '.agents'), path.join(root, '.agents'), linkType)
  assert.equal(run().status, 1)
  assert.equal(fs.existsSync(other.dst), false)
  fs.symlinkSync(path.join(root, '.claude'), path.join(other.root, '.agents'), linkType)
  assert.equal(other.run().status, 1)
  assert.equal(fs.existsSync(path.join(root, '.claude', 'skills', 'outside')), false)
})

test('a linked source cannot import skills from another checkout', (t) => {
  const { root, dst, run } = fixture(t)
  const other = fixture(t)
  other.skill('outside')
  fs.symlinkSync(path.join(other.root, '.claude'), path.join(root, '.claude'), linkType)
  assert.equal(run().status, 1)
  assert.equal(fs.existsSync(dst), false)
})

test('installation preserves a conflicting named Git hook', (t) => {
  const { root, run } = fixture(t)
  const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8' })
  git('init', '-q')
  const key = 'hook.turbo-ea-skills.command'
  git('config', '--local', key, 'keep-me')
  assert.equal(run('--install-hook').status, 1)
  assert.equal(git('config', '--local', '--get', key).trim(), 'keep-me')
  assert.equal(fs.existsSync(path.join(root, '.git', 'turbo-ea-restore-skills.cjs')), false)
})

test('post-checkout only runs for a fresh checkout and uses its own working directory', (t) => {
  const { root, dst, skill } = fixture(t)
  const hook = (...args) => execFileSync(process.execPath, [helper, '--post-checkout', ...args], { cwd: root })
  hook(zero, head, '1')
  const target = skill('one')
  hook(head, head, '1')
  hook(zero, head, '0')
  assert.equal(fs.existsSync(dst), false)
  hook(zero, head, '1')
  assert.equal(fs.realpathSync(path.join(dst, 'one')), fs.realpathSync(target))
})

test('the local Git hook coexists with the existing post-checkout hook and survives a missing branch helper', (t) => {
  const { root, dst, script, run, skill } = fixture(t)
  const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8' })
  git('init', '-q', '--separate-git-dir', path.join(root, 'git metadata'))
  const hooks = path.join(root, 'existing hooks')
  fs.mkdirSync(hooks)
  git('config', '--local', 'core.hooksPath', hooks)
  fs.writeFileSync(path.join(hooks, 'post-checkout'), '#!/bin/sh\necho kept > marker\n', { mode: 0o755 })
  const supported = spawnSync('git', ['hook', 'list', 'post-checkout'], { cwd: root }).status === 0
  const install = run('--install-hook')
  if (!supported) {
    assert.equal(install.status, 1)
    assert.match(install.stderr, /Git 2\.54/)
    return
  }
  assert.equal(install.status, 0, install.stderr)
  assert.equal(run('--install-hook').status, 0)
  assert.equal(git('config', '--local', '--get-all', 'hook.turbo-ea-skills.event').trim(), 'post-checkout')
  const target = skill('one')
  fs.unlinkSync(script)
  git('hook', 'run', 'post-checkout', '--', zero, head, '1')
  assert.equal(fs.realpathSync(path.join(dst, 'one')), fs.realpathSync(target))
  assert.equal(fs.readFileSync(path.join(root, 'marker'), 'utf8').trim(), 'kept')
})

test('Codex SessionStart keeps Trail and registers one restore command', () => {
  const hooks = require('../../.codex/hooks.json').hooks.SessionStart.flatMap((entry) => entry.hooks)
  assert.ok(hooks.some(({ command }) => command.includes('.trail/hook.cjs session-start')))
  assert.equal(hooks.filter(({ command }) => command === 'node scripts/quality/restore-skills.cjs --session-start').length, 1)
})

test('PowerShell forwards installation only on request and reports helper failures', (t) => {
  const { root, script } = fixture(t)
  const wrapper = path.join(root, '.agents', 'restore-skills.ps1')
  fs.mkdirSync(path.dirname(wrapper), { recursive: true })
  fs.copyFileSync(path.resolve(__dirname, '../../.agents/restore-skills.ps1'), wrapper)
  fs.writeFileSync(script, 'console.log(JSON.stringify(process.argv.slice(2))); process.exitCode = Number(process.env.FAIL_HELPER || 0)')
  const run = (args, env = process.env) => spawnSync('pwsh', ['-NoProfile', '-File', wrapper, ...args], {
    encoding: 'utf8', env, cwd: root,
  })
  assert.equal(run([]).stdout.trim(), '[]')
  assert.equal(run(['-InstallHook']).stdout.trim(), '["--install-hook"]')
  assert.equal(run([], { ...process.env, FAIL_HELPER: '1' }).status, 1)
})
