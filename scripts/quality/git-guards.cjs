// Turbo EA local Git guards. Run the installed copy from the common Git directory.
const fs = require('node:fs')
const path = require('node:path')
const { execFileSync } = require('node:child_process')

const git = (...args) => execFileSync('git', ['-c', 'core.quotePath=false', ...args], {
  encoding: 'utf8', stdio: 'pipe', maxBuffer: 64 * 1024 * 1024,
})
const gitPath = (flag) => fs.realpathSync(git('rev-parse', '--path-format=absolute', flag).trim())
const common = gitPath('--git-common-dir')
const termsFile = path.join(common, 'turbo-ea-private-terms.txt')
const installed = path.join(common, 'turbo-ea-guards.cjs')
const patchArgs = ['--no-ext-diff', '--no-textconv', '--no-color', '--no-renames',
  '--diff-filter=AMT', '--unified=0']

function primary() {
  if (gitPath('--git-dir') === common) {
    throw new Error('Commit blocked in the primary checkout. Use a dedicated linked worktree.')
  }
}

function normalize(value) {
  return value.normalize('NFKC').toLowerCase()
}

// Verify the opened file and use that descriptor even if the name changes.
// O_NOFOLLOW is unavailable on Windows, so also compare the directory entry.
function withRegularFile(file, flags, invalid, use) {
  let fd
  try {
    fd = fs.openSync(file, flags | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK)
    const stat = fs.fstatSync(fd, { bigint: true })
    const entry = fs.lstatSync(file, { bigint: true })
    if (!stat.isFile() || !entry.isFile() || entry.dev !== stat.dev || entry.ino !== stat.ino) {
      throw new Error(invalid)
    }
    return use(fd, stat)
  } catch (error) {
    if (error.code === 'ENOENT' || error.code === 'ELOOP') throw new Error(invalid)
    throw error
  } finally {
    if (fd !== undefined) fs.closeSync(fd)
  }
}

function scanner() {
  const missing = 'Missing or empty private terms file. See SETUP.md.'
  const raw = withRegularFile(termsFile, fs.constants.O_RDONLY, missing, fd => fs.readFileSync(fd, 'utf8'))
  const terms = raw.split(/\r?\n/).map(s => normalize(s.trim())).filter(Boolean)
  if (!terms.length) throw new Error(missing)
  return (value, where) => {
    const text = normalize(value)
    if (terms.some(term => text.includes(term))) {
      throw new Error('Private term detected in ' + where + '. Remove it before publishing.')
    }
  }
}

// Zero context excludes unchanged lines. Deletions must remain possible.
function scanPatch(patch, check) {
  let file = 0
  for (const line of patch.split('\n')) {
    if (line.startsWith('diff --git ')) {
      file++
      check(line, 'a filename (change ' + file + ')')
    } else if (line.startsWith('+')) {
      check(line.slice(1), 'added text (change ' + file + ')')
    }
  }
}

function staged() {
  const check = scanner()
  check(git('branch', '--show-current'), 'the branch name')
  scanPatch(git('diff', '--cached', ...patchArgs, '--'), check)
}

function prePush(remote) {
  const updates = fs.readFileSync(0, 'utf8').trim().split('\n').filter(Boolean)
  const check = scanner()
  for (const update of updates) {
    const [, tip, ref, old] = update.trim().split(/\s+/)
    if (!ref || ![tip, old].every(oid => /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(oid))) {
      throw new Error('Cannot verify the outgoing Git ref.')
    }
    if (/^0+$/.test(tip)) continue
    check(ref, 'the outgoing ref name')
    if (git('cat-file', '-t', tip).trim() === 'tag') {
      check(git('cat-file', 'tag', tip), 'an annotated tag')
    }
    // A new branch may start on a published commit containing old terms.
    const range = [tip + '^{commit}', '--not', '--remotes=' + remote]
    if (!/^0+$/.test(old)) range.push(old + '^{commit}')
    range.push('--')
    check(git('log', '--no-patch', '--format=%B', ...range), 'outgoing commit messages')
    scanPatch(git('log', '--format=', '-p', '--root', '--diff-merges=first-parent',
      ...patchArgs, ...range), check)
  }
}

function install() {
  scanner()
  try {
    git('-c', 'hook.probe.command=true', '-c', 'hook.probe.event=pre-commit', 'hook', 'list', 'pre-commit')
  } catch {
    throw new Error('Installing named hooks requires Git 2.54 or later.')
  }
  const settings = new Map()
  for (const event of ['pre-commit', 'prepare-commit-msg', 'commit-msg', 'pre-push']) {
    const key = 'hook.turbo-ea-' + event
    const action = event === 'prepare-commit-msg' ? 'primary' : event
    settings.set(key + '.command', 'node "$(git rev-parse --git-common-dir)/turbo-ea-guards.cjs" ' + action)
    settings.set(key + '.event', event)
  }
  for (const [key, value] of settings) {
    if (git('config', '--local', '--default', value, '--get', key).trim() !== value) {
      throw new Error('Existing configuration conflicts with ' + key)
    }
  }
  const invalid = 'Existing Git guard file belongs to another installation.'
  try {
    fs.copyFileSync(__filename, installed, fs.constants.COPYFILE_EXCL)
  } catch (error) {
    if (error.code !== 'EEXIST') throw error
    withRegularFile(installed, fs.constants.O_RDWR, invalid, (fd, stat) => {
      const header = Buffer.from('// Turbo EA local Git guards.')
      const prefix = Buffer.alloc(header.length)
      fs.readSync(fd, prefix, 0, prefix.length, 0)
      if (stat.nlink !== 1n || !prefix.equals(header)) throw new Error(invalid)
      const source = fs.readFileSync(__filename)
      fs.writeFileSync(fd, source)
      fs.ftruncateSync(fd, source.length)
    })
  }
  for (const [key, value] of settings) git('config', '--local', key, value)
}

const [, , action, arg] = process.argv
try {
  if (action === '--install') install()
  else if (action === 'primary') primary()
  else if (action === 'pre-commit') { primary(); staged() }
  else if (action === 'staged') staged()
  else if (action === 'commit-msg') scanner()(fs.readFileSync(arg, 'utf8'), 'the commit message')
  else if (action === 'pre-push') prePush(arg)
  else throw new Error('Unknown Git guard command.')
} catch (error) {
  // Git errors may contain private paths, URLs or content.
  console.error(error.code || error.status ? 'Git guard could not complete its checks.' : error.message)
  process.exitCode = 1
}
