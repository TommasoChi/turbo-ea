// Turbo EA project skill links. The installed Git hook runs this file from the common Git directory.
const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')

const [mode, previous, , branch] = process.argv.slice(2)
const checkout = mode === '--post-checkout'
const root = checkout ? process.cwd() : path.resolve(__dirname, '../..')
const stat = (file) => fs.lstatSync(file, { throwIfNoEntry: false })

// Walk one component at a time so an existing junction cannot redirect writes.
function directory(parent, name, create = false) {
  const dir = path.join(parent, name)
  if (!stat(dir)) {
    if (!create) return
    fs.mkdirSync(dir, { recursive: true })
  }
  if (!stat(dir)?.isDirectory()) throw new Error('Expected a local directory at ' + dir)
  return dir
}

function restore() {
  const project = directory(root, '.claude')
  const src = project && directory(project, 'skills')
  if (!src) return []
  const problems = []
  let dest
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const target = path.join(src, entry.name)
    if (!entry.isDirectory() || !stat(path.join(target, 'SKILL.md'))?.isFile()) continue
    dest ??= directory(directory(root, '.agents', true), 'skills', true)
    const link = path.join(dest, entry.name)
    try {
      if (!stat(link)) fs.symlinkSync(target, link, process.platform === 'win32' ? 'junction' : 'dir')
    } catch (error) {
      if (error.code !== 'EEXIST') {
        problems.push(error.message)
        continue
      }
    }
    if (!stat(link)?.isSymbolicLink() ||
      path.relative(target, path.resolve(dest, fs.readlinkSync(link))) !== '') {
      problems.push('Kept conflicting path ' + link)
    }
  }
  return problems
}

function installHook() {
  const git = (...args) => execFileSync('git', args, { cwd: root, encoding: 'utf8', stdio: 'pipe' }).trim()
  try {
    git('-c', 'hook.probe.command=true', '-c', 'hook.probe.event=post-checkout', 'hook', 'list', 'post-checkout')
  } catch {
    throw new Error('Use Git 2.54 or later in a Git checkout to install the local hook.')
  }
  const file = path.join(git('rev-parse', '--path-format=absolute', '--git-common-dir'), 'turbo-ea-restore-skills.cjs')
  const settings = {
    'hook.turbo-ea-skills.command': 'node "$(git rev-parse --git-common-dir)/turbo-ea-restore-skills.cjs" --post-checkout',
    'hook.turbo-ea-skills.event': 'post-checkout',
  }
  for (const [key, value] of Object.entries(settings)) {
    if (git('config', '--local', '--default', value, '--get', key) !== value) {
      throw new Error('Kept conflicting Git configuration ' + key)
    }
  }
  // Pin the reviewed helper locally. A new branch may lack it or contain different code.
  const existing = stat(file)
  if (existing && (!existing.isFile() || !fs.readFileSync(file, 'utf8').startsWith('// Turbo EA project skill links.'))) {
    throw new Error('Kept conflicting path ' + file)
  }
  fs.copyFileSync(__filename, file)
  for (const [key, value] of Object.entries(settings)) git('config', '--local', key, value)
}

function main() {
  if (checkout && (branch !== '1' || !/^(?:0{40}|0{64})$/.test(previous))) return
  let problems
  try {
    if (mode === '--install-hook') installHook()
    problems = restore()
  } catch (error) {
    problems = [error.message]
  }
  if (!problems.length) return
  const message = 'Turbo EA skill links: ' + problems.join('\n')
  if (mode === '--session-start') {
    console.log(JSON.stringify({ systemMessage: message }))
  } else {
    console.error(message)
    if (!checkout) process.exitCode = 1
  }
}

main()
