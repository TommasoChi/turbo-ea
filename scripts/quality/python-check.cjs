const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');

function pythonFile(project, cwd, input) {
  if (typeof input !== 'string' || path.extname(input) !== '.py') return;
  const target = path.resolve(cwd, input);
  const filename = path.relative(project, target);
  if (path.isAbsolute(filename) || filename.startsWith(`..${path.sep}`) ||
      !fs.statSync(target, { throwIfNoEntry: false })?.isFile()) return;
  // An edit to a link must not trigger an in-place rewrite of its destination.
  if (path.relative(target, fs.realpathSync(target)) !== '') return;
  return filename;
}

function projectExecutable(project, name) {
  const bin = process.platform === 'win32' ? 'Scripts' : 'bin';
  const executable = process.platform === 'win32' ? name + '.exe' : name;
  return ['venv', '.venv'].map(venv => path.join(project, venv, bin, executable))
    .find(file => fs.existsSync(file)) ?? name;
}

function runRuff(project, files, fromHook = false) {
  const executable = projectExecutable(project, 'ruff');
  const shared = ['--config', 'pyproject.toml', '--quiet'];
  if (fromHook) shared.push('--force-exclude');

  function run(command, options) {
    const result = spawnSync(executable, [command, ...shared, ...options, '--', ...files], {
      cwd: project, encoding: 'utf8', windowsHide: true,
    });
    if (result.status !== null) return result;
    const stderr = result.error?.code === 'ENOENT'
      ? 'Ruff not found. Install the Python project dev dependencies in its venv.'
      : `Ruff could not finish: ${result.error?.message ?? result.signal}`;
    return { status: 2, stdout: '', stderr: `${stderr}\n` };
  }

  let formatting;
  if (fromHook) {
    const fixes = run('check', ['--fix-only', '--no-unsafe-fixes', '--unfixable', 'F401']);
    if (fixes.status !== 0) return fixes;
    formatting = run('format', []);
  }
  const report = ['--output-format', 'concise', '--no-fix'];
  const lint = run('check', [
    '--extend-select', 'B,S,C901,UP', ...report,
  ]);
  // A syntax error can stop formatting; the final lint gives its concise location.
  if (formatting?.status && lint.status === 0) return formatting;
  if (!fromHook || lint.status > 1) return lint;

  const baseline = run('check', report);
  if (baseline.status > 1) return baseline;
  const errors = new Set(baseline.stdout.split(/\r?\n/).filter(Boolean));
  const warnings = lint.stdout.split(/\r?\n/).filter(line => line && !errors.has(line));
  const findings = [...Array.from(errors, line => `Error: ${line}`),
    ...warnings.map(line => `Warning: ${line}`)];
  return { ...lint, status: Math.max(lint.status, baseline.status), stdout: findings.join('\n') };
}

function pythonTargets(root, cwd, inputs) {
  const targets = [];
  for (const name of ['backend', 'mcp-server']) {
    const dir = path.join(root, name);
    const files = [...new Set(inputs.map(file => pythonFile(dir, cwd, file)).filter(Boolean))];
    if (files.length) targets.push({ dir, files, mypy: name === 'backend' });
  }
  return targets;
}

function mypyWarnings(backend, files) {
  // Keep imported types, but only report diagnostics for the selected files.
  const result = spawnSync(projectExecutable(backend, 'python'), [
    '-P', '-m', 'mypy', '--config-file', 'pyproject.toml', '--follow-imports=silent',
    '--no-warn-unused-configs', '--no-error-summary', '--no-pretty', '--show-error-codes',
    '--', ...files,
  ], { cwd: backend, encoding: 'utf8', windowsHide: true, timeout: 60000 });
  if (result.status === 0) return '';
  const output = result.stdout?.trim() || compactError(result) || result.error?.message ||
    'Check could not finish. Verify the backend dev dependencies.';
  return output.split(/\r?\n/)
    .map(line => 'Warning: Mypy: ' + line.replace(/(:\d+: )error: /, '$1'))
    .join('\n');
}

function compactError({ status, stderr }) {
  if (!status || !stderr?.trim()) return '';
  const lines = stderr.trim().split(/\r?\n/).map(line => line.trim());
  const cause = lines.findLast(line => line.startsWith('Cause:'));
  return cause && cause !== lines[0] ? `${lines[0]} ${cause}` : lines[0];
}

function main() {
  const argument = process.argv[2];
  // Sessions that already loaded the old command keep their Python-only behavior.
  if (argument === '--hook') return require('./post-edit.cjs').postEdit({ pythonOnly: true });
  const cwd = fs.realpathSync(process.cwd());
  const [target] = pythonTargets(cwd, cwd, [argument ?? process.env.TURBO_PYTHON_FILE]);
  if (!target || process.argv.length > 3) {
    console.error('Pass one existing Python file as FILE=backend/path.py or FILE=mcp-server/path.py');
    process.exitCode = 2;
    return;
  }
  const result = runRuff(target.dir, target.files);
  process.stdout.write(result.stdout ?? '');
  const error = compactError(result);
  if (error) process.stderr.write(`${error}\n`);
  if (target.mypy && result.status < 2) {
    const warnings = mypyWarnings(target.dir, target.files);
    if (warnings) console.log(warnings);
  }
  process.exitCode = result.status;
}

module.exports = { pythonTargets, runRuff, mypyWarnings, compactError };
if (require.main === module) main();
