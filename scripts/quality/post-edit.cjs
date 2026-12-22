const { spawnSync } = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const { pythonTargets, runRuff, mypyWarnings, compactError } = require('./python-check.cjs');
const { selectFile, runBiome, biomeFeedback } = require('./frontend-check.cjs');

function editedPaths({ tool_name, tool_input }) {
  if (['Edit', 'Write', 'MultiEdit'].includes(tool_name)) return [{ file: tool_input?.file_path }];
  if (tool_name !== 'apply_patch' || typeof tool_input?.command !== 'string') return [];
  return Array.from(
    tool_input.command.matchAll(/^\*\*\* (Add File|Update File|Move to): ([^\r\n]+)/gm),
    ([, action, file]) => ({ file, moved: action === 'Move to' }),
  );
}

function lintAndFixBiome(root, frontend, files) {
  const targets = Array.from(files, ([file, moved]) => ({
    file, moved, repoPath: `frontend/${file.split(path.sep).join('/')}`,
  }));
  const tree = spawnSync('git', [
    '--literal-pathspecs', 'ls-tree', '-rz', '--name-only', 'HEAD', '--',
    ...targets.map(({ repoPath }) => repoPath),
  ], { cwd: root, encoding: 'utf8', windowsHide: true });
  const committed = new Set(tree.stdout?.split('\0'));
  const lint = [];
  const fix = [];
  for (const { file, moved, repoPath } of targets) {
    const isNew = tree.status === 0 && !moved && !committed.has(repoPath);
    (isNew ? fix : lint).push(file);
  }
  return [
    lint.length ? biomeFeedback(runBiome(frontend, lint, 'lint')) : '',
    fix.length ? biomeFeedback(runBiome(frontend, fix, 'fix')) : '',
  ];
}

function postEdit({ pythonOnly = false } = {}) {
  const event = JSON.parse(fs.readFileSync(0, 'utf8'));
  const root = fs.realpathSync(path.resolve(__dirname, '../..'));
  const cwd = event.cwd || root;
  const edited = editedPaths(event).filter(({ file }) => typeof file === 'string')
    .map(({ file, moved }) => ({ file: path.resolve(cwd, file), moved }));
  const frontend = path.join(root, 'frontend');
  const targets = pythonTargets(root, cwd, edited.map(({ file }) => file));
  const biomeFiles = new Map();
  if (!pythonOnly) {
    for (const { file, moved } of edited) {
      const selected = selectFile(frontend, file);
      if (selected) biomeFiles.set(selected, moved || biomeFiles.get(selected));
    }
  }

  const messages = [];
  for (const { dir, files, mypy } of targets) {
    const result = runRuff(dir, files, true);
    const feedback = [result.stdout?.trim(), compactError(result)];
    if (mypy && result.status < 2) feedback.push(mypyWarnings(dir, files));
    if (targets.length > 1 && feedback.some(Boolean)) messages.push(path.basename(dir) + ':');
    messages.push(...feedback);
  }
  if (biomeFiles.size) messages.push(...lintAndFixBiome(root, frontend, biomeFiles));
  const additionalContext = messages.filter(Boolean).join('\n');
  if (additionalContext) {
    console.log(JSON.stringify({
      hookSpecificOutput: { hookEventName: 'PostToolUse', additionalContext },
    }));
  }
}

module.exports = { postEdit };
if (require.main === module) postEdit();
