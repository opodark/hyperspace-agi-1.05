import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { load } from './config.mjs';
import { CliError } from './errors.mjs';
import { git } from './git.mjs';
import { inspectImage } from './image.mjs';
import { ignoreState } from './init.mjs';
import { findProjectRoot, globalDir, posix } from './paths.mjs';
import { isWindows, killTree, spawnShell } from './proc.mjs';
import { stateFile } from './project.mjs';
import { loopAnswersFile, loopAskFile, loopDir, loopFindingsFile, loopTask } from './review.mjs';
import { sealFile, sealState } from './seal.mjs';
import { writeJson } from './write-json.mjs';

// The proof of one small task, a fix or a feature in a project that exists. The tool runs the commands itself and keeps what they did, so
// "it works" in the receipt is something that happened and not something the agent remembers. A screenshot is the agent's own, and the
// receipt says so. A full run has its own record (run.json and 100x finish), and a proof never touches it.

export const KINDS = ['fix', 'feature'];
export const TRY_SECONDS = 600;
const SAID = 160;
const DID_NOT_RUN = new Set([126, 127]);
const proofDir = (root, ...parts) => stateFile(root, 'proof', ...parts);
const proofFile = (root, id) => proofDir(root, id, 'proof.json');
export const receiptFile = (root, id) => proofDir(root, id, 'RECEIPT.md');
const plural = (count, one, many = one + 's') => count + ' ' + (count === 1 ? one : many);
const oneLine = (text) => String(text ?? '').replace(/\s+/g, ' ').trim();
const cut = (text, size = SAID) => (text.length > size ? text.slice(0, size - 3).trimEnd() + '...' : text);

// The folder whose .100x holds the proof: the 100x project this is in, unless that one lies outside this git repository.
export function proofRoot(from = process.cwd()) {
  const here = fs.realpathSync(from);
  const top = git(here, ['rev-parse', '--show-toplevel']);
  const found = findProjectRoot(here);
  const repo = top ? fs.realpathSync(top) : null;
  const root = found && (!repo || found === repo || found.startsWith(repo + path.sep)) ? found : (repo ?? here);
  if (root === fs.realpathSync(os.homedir()) || root === path.parse(root).root || path.join(root, '.100x') === globalDir()) throw new CliError('Refusing to keep a proof in ' + root + '. Run this inside the project folder.');
  return root;
}

// What the project's files are right now, as one git tree id. It is made in a copy of the index with an object folder of its own, so the
// owner's index and object store stay as they are. Commits do not change it, only content does. null when git cannot say.
function treeTools(root) {
  const real = git(root, ['rev-parse', '--git-path', 'objects']);
  if (!real) return null;
  const objects = proofDir(root, 'objects');
  fs.mkdirSync(objects, { recursive: true });
  const env = { ...process.env, GIT_OBJECT_DIRECTORY: objects, GIT_ALTERNATE_OBJECT_DIRECTORIES: [path.resolve(root, real), process.env.GIT_ALTERNATE_OBJECT_DIRECTORIES].filter(Boolean).join(path.delimiter) };
  return (args, extra = {}) => execFileSync('git', args, { cwd: root, env: { ...env, ...extra }, stdio: ['ignore', 'pipe', 'ignore'], maxBuffer: 64 * 1024 * 1024 }).toString(); // NOSONAR: git comes from the PATH the user runs the tool with.
}

export function snapshot(root) {
  const index = proofDir(root, 'index.' + process.pid);
  try {
    const run = treeTools(root);
    if (!run) return null;
    const own = path.resolve(root, git(root, ['rev-parse', '--git-path', 'index']) ?? '');
    if (fs.existsSync(own) && fs.statSync(own).isFile()) {
      fs.copyFileSync(own, index);
      // Git trusts a file's size and time unless the file is as new as the index. A copy is newer than the original, so without its old time
      // an edit in the same second that keeps the size (+ to -) would be missed. Whole seconds, because some builds of git compare no finer.
      const second = Math.floor(fs.statSync(own).mtimeMs / 1000);
      fs.utimesSync(index, second, second);
    }
    const env = { GIT_INDEX_FILE: index };
    run(['add', '-A', '--', '.'], env);
    run(['rm', '-r', '-q', '--cached', '--ignore-unmatch', '--', '.100x'], env);
    return run(['write-tree'], env).trim() || null;
  } catch {
    return null;
  } finally {
    fs.rmSync(index, { force: true });
    fs.rmSync(index + '.lock', { force: true });
  }
}

// The files that differ between two snapshots, or null when either one is not known.
export function changedFiles(root, from, to) {
  if (!from || !to) return null;
  if (from === to) return [];
  try {
    return treeTools(root)(['diff-tree', '-r', '--name-only', '--no-renames', '-z', from, to]).split('\0').filter(Boolean);
  } catch {
    return null;
  }
}

function save(root, proof) {
  const file = proofFile(root, proof.id);
  writeJson(file, proof);
  sealFile(file);
}

function read(root, id) {
  const file = proofFile(root, id);
  if (!fs.existsSync(file)) throw new CliError('No proof called ' + id + ' here. 100x proof list shows them.');
  if (sealState(file) !== 'ok') throw new CliError(file + ' was changed by hand, or it comes from another machine, so it proves nothing. Start again with 100x proof start.');
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

export function listProofs(root) {
  const dir = proofDir(root);
  if (!fs.existsSync(dir)) return [];
  return fs.readdirSync(dir).filter((id) => sealState(proofFile(root, id)) === 'ok').map((id) => read(root, id)).sort((a, b) => a.startedAt.localeCompare(b.startedAt));
}

export const stateOf = (proof) => (proof.dropped ? 'dropped' : proof.finishedAt ? 'proven' : 'open');

// The proof a command means: the one named, or the only open one. Two agents can work in one folder, so with two open the id is needed.
export function pick(root, id) {
  if (id) return read(root, id);
  const open = listProofs(root).filter((proof) => stateOf(proof) === 'open');
  if (!open.length) throw new CliError('No proof is open here. Begin with 100x proof start fix "<what is wrong>" or 100x proof start feature "<what to add>".');
  if (open.length > 1) throw new CliError('More than one proof is open: ' + open.map((proof) => proof.id).join(', ') + '. Add --id <id>, or close one with 100x proof drop "<why>" --id <id>.');
  return open[0];
}

const mustBeOpen = (proof) => {
  if (stateOf(proof) !== 'open') throw new CliError('The proof ' + proof.id + ' is already ' + stateOf(proof) + '. Start another with 100x proof start.');
  return proof;
};

export function startProof(root, { kind, ask, now = new Date() }) {
  if (!KINDS.includes(kind) || !oneLine(ask)) throw new CliError('Usage: 100x proof start <fix|feature> "<what the owner asked, in their words>"');
  const slug = oneLine(ask).toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').split('-').filter(Boolean).slice(0, 4).join('-').slice(0, 40) || 'task';
  const base = kind + '-' + slug;
  let id = base;
  for (let n = 2; fs.existsSync(proofDir(root, id)); n += 1) id = base + '-' + n;
  fs.mkdirSync(proofDir(root, id), { recursive: true });
  const inGit = ignoreState(root);
  const proof = { version: 1, id, kind, ask: oneLine(ask), startedAt: now.toISOString(), inGit, commit: git(root, ['rev-parse', 'HEAD']), start: snapshot(root), tries: [] };
  save(root, proof);
  return proof;
}

// Runs one command the way the owner would type it and waits. Past the limit the whole process tree is stopped.
function runCommand(command, { cwd, seconds }) {
  return new Promise((resolve) => {
    const child = spawnShell(command, { cwd, detached: !isWindows, stdio: ['ignore', 'pipe', 'pipe'] });
    const chunks = [];
    let timedOut = false;
    let settled = false;
    const end = (exit) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      child.stdout.destroy();
      child.stderr.destroy();
      resolve({ exit, timedOut, output: Buffer.concat(chunks).toString('utf8') });
    };
    const timer = setTimeout(() => {
      timedOut = true;
      killTree(child.pid);
      setTimeout(() => end(null), 2000).unref();
    }, seconds * 1000);
    child.stdout.on('data', (chunk) => chunks.push(chunk));
    child.stderr.on('data', (chunk) => chunks.push(chunk));
    child.on('error', () => end(127));
    child.on('close', (code) => end(timedOut ? null : code));
  });
}

const ESCAPES = new RegExp(String.fromCharCode(27) + '\\[[0-9;?]*[A-Za-z]', 'g');
const lastLine = (output) => cut(oneLine(output.replace(ESCAPES, '').split(/\r?\n/).filter((line) => line.trim()).at(-1) ?? ''));

async function tryCommand(root, proof, entry, seconds) {
  const cwd = path.resolve(root, entry.cwd);
  const result = await runCommand(entry.run, { cwd, seconds });
  if (DID_NOT_RUN.has(result.exit)) throw new CliError('"' + entry.run + '" did not start (exit ' + result.exit + '), so it shows nothing and nothing was recorded. ' + (lastLine(result.output) || 'Check the command.'));
  const number = proof.tries.length + 1;
  const output = 'try-' + number + '.txt';
  fs.writeFileSync(proofDir(root, proof.id, output), '$ ' + entry.run + '\n' + result.output + '\n[' + (result.timedOut ? 'stopped after ' + seconds + ' seconds' : 'exit ' + result.exit) + ']\n');
  const missing = Boolean(entry.expect) && !result.output.includes(entry.expect);
  const recorded = { ...entry, n: number, at: new Date().toISOString(), tree: snapshot(root), exit: result.exit, timedOut: result.timedOut, missing, passed: result.exit === 0 && !missing, said: lastLine(result.output), output };
  proof.tries.push(recorded);
  save(root, proof);
  return recorded;
}

export async function addTry(root, id, { what, run, expect = null, shot, before = false, check = false, seconds = TRY_SECONDS, cwd = process.cwd() }) {
  const proof = mustBeOpen(pick(root, id));
  if (!oneLine(what)) throw new CliError('Say what you tried, in words the owner would use: 100x proof try "apply SAVE10 to a 20.00 cart" --run "<command>"');
  if (Boolean(run) === Boolean(shot)) throw new CliError('A try takes --run "<command>" or --shot <picture.png>, one of the two.');
  if (expect && !run) throw new CliError('--expect goes with --run. It is text the output has to hold.');
  if (run) return { proof, entry: await tryCommand(root, proof, { what: oneLine(what), before, check, run, expect, cwd: posix(path.relative(root, fs.realpathSync(cwd))) || '.' }, seconds) };
  const source = path.resolve(cwd, shot);
  const image = inspectImage(source);
  if (image.problems.length) throw new CliError('The picture ' + shot + ' ' + image.problems.join(', and it ') + '.');
  if (image.type !== 'png') throw new CliError('The picture ' + shot + ' is a ' + image.type.toUpperCase() + '. Use a PNG, because only a PNG can be checked for a blank page.');
  if (fs.statSync(source).mtimeMs < Date.parse(proof.startedAt) - 1000) throw new CliError('The picture ' + shot + ' is older than this task. Take a new one.');
  const number = proof.tries.length + 1;
  const name = 'try-' + number + '.png';
  fs.copyFileSync(source, proofDir(root, proof.id, name));
  const entry = { what: oneLine(what), before, check: false, shot: name, n: number, at: new Date().toISOString(), tree: snapshot(root), passed: true };
  proof.tries.push(entry);
  save(root, proof);
  return { proof, entry };
}

const keyOf = (entry) => (entry.run ? JSON.stringify([entry.run, entry.expect, entry.cwd]) : JSON.stringify(['shot', entry.what.toLowerCase()]));
// The last time each thing was tried, on one side of the change.
function latest(proof, before) {
  const found = new Map();
  for (const entry of proof.tries.filter((item) => item.before === before)) found.set(keyOf(entry), entry);
  return found;
}

// Runs every command again on the code as it is now. Pictures cannot be taken by the tool, so the ones that are out of date are named.
export async function tryAgain(root, id, { seconds = TRY_SECONDS } = {}) {
  const proof = mustBeOpen(pick(root, id));
  const now = latest(proof, false);
  const commands = [...now.values()].filter((entry) => entry.run);
  const done = [];
  for (const { what, before, check, run, expect, cwd } of commands) done.push(await tryCommand(root, proof, { what, before, check, run, expect, cwd }, seconds));
  const tree = snapshot(root);
  return { proof, done, pictures: [...now.values()].filter((entry) => entry.shot && entry.tree !== tree).map((entry) => entry.what) };
}

const loopFiles = (root, id) => ({ ask: loopAskFile(root, id), judge: loopFindingsFile(root, id), answers: loopAnswersFile(root, id) });
const filled = (file) => fs.existsSync(file) && fs.readFileSync(file, 'utf8').trim().length > 0;

// The ask of the one second look a feature gets. The judge starts the way every loop judge does, with 100x review-call --loop <id>.
export function writeAsk(root, id, how) {
  const proof = mustBeOpen(pick(root, id));
  if (!oneLine(how)) throw new CliError('Say how to run the product, so the judge can use it: 100x proof review "npm run dev, then open /cart"');
  const after = [...latest(proof, false).values()];
  if (!after.length) throw new CliError('Try the change yourself first, with 100x proof try. A judge is not the first one to use it.');
  const files = changedFiles(root, proof.start, snapshot(root));
  const { ask, judge, answers } = loopFiles(root, proof.id);
  fs.mkdirSync(path.dirname(ask), { recursive: true });
  for (const old of [judge, answers]) fs.rmSync(old, { force: true });
  const line = (entry) => '- ' + entry.what + (entry.run ? '. Command: ' + entry.run + ' (in ' + entry.cwd + '). Output: ' : '. Picture: ') + proofDir(root, proof.id, entry.output ?? entry.shot);
  fs.writeFileSync(ask, [
    '# ' + (proof.kind === 'fix' ? 'A fix' : 'A feature') + ' in a project that exists',
    '',
    'What the owner asked, word for word: ' + proof.ask,
    '',
    'How to run it: ' + oneLine(how),
    '',
    '## What the builder tried',
    '',
    ...after.map(line),
    '',
    '## What changed',
    '',
    ...(files === null ? ['The project is not in git, so the tool cannot list the files.'] : files.length ? files.map((file) => '- ' + file) : ['No file differs from the start.']),
    ...(proof.commit ? ['', 'Read the change with: git diff ' + proof.commit + ' -- <file>. Files that are new and not committed show up in git status. Work the owner had not committed can be in that diff too.'] : []),
    '',
    '## What to judge',
    '',
    '- Does it do what was asked, when you use it the way a user would? Try inputs the builder did not.',
    '- Does something beside it no longer work?',
    '- Does the change follow how this project already does things, and is it no bigger than the ask? For this question do read the diff.',
    '- Better means the project is better with this change than without it. Drifting means it does something the owner did not ask for.',
    '',
  ].join('\n'));
  // The same task every loop judge gets, as a file, so an app with no judge chosen can hand it to a fresh subagent.
  const task = path.join(loopDir(root, proof.id), 'task.md');
  fs.writeFileSync(task, loopTask(root, proof.id) + '\n');
  return { proof, ask, task, judge, answers };
}

function secondLook(root, proof, { skip, by }) {
  const { judge, answers } = loopFiles(root, proof.id);
  if (filled(judge)) {
    const text = fs.readFileSync(judge, 'utf8');
    if (!/^Judged by:/im.test(text) || !/^Drifting: (yes|no)\s*$/im.test(text) || !/^Better: (yes|no)\s*$/im.test(text)) return { error: 'The second look is not finished. ' + judge + ' has to start with "Judged by:" and end with the Drifting and Better lines' };
    if (!filled(answers)) return { error: 'The second look has no answers. Write what you did about each finding in ' + answers };
    return { looked: true, by: oneLine(by) || null, better: /^Better: yes\s*$/im.test(text), drifting: /^Drifting: yes\s*$/im.test(text) };
  }
  if (oneLine(skip)) return { looked: false, why: oneLine(skip) };
  if (proof.kind === 'fix') return null;
  if (!load({ cwd: root }).effective.review.enabled) return { looked: false, why: 'the review is switched off in the settings' };
  return { error: 'A feature gets one second look. Run 100x proof review "<how to run it>" and start the judge it names. When no judge can start, say why with --no-review "<why>"' };
}

export function finishProof(root, id, { notChecked = [], noReview = null, judge = null, now = new Date() } = {}) {
  const proof = mustBeOpen(pick(root, id));
  const errors = [];
  const tree = snapshot(root);
  const before = latest(proof, true);
  const after = latest(proof, false);
  const used = [...after.values()].filter((entry) => !entry.check);
  if (!used.length) errors.push('Nothing shows it works yet. Use the result the way the owner would and record it with 100x proof try. The project\'s own checks (--check) do not count as using it');
  for (const entry of after.values()) if (!entry.passed) errors.push('"' + entry.what + '" still fails (' + outcome(entry) + ')');
  const stale = [...after.values()].filter((entry) => entry.tree !== tree);
  if (tree && stale.length) {
    const files = changedFiles(root, stale[0].tree, tree);
    errors.push('The files changed after ' + plural(stale.length, 'try', 'tries') + (files?.length ? ' (' + files.slice(0, 5).join(', ') + (files.length > 5 ? ' and ' + (files.length - 5) + ' more' : '') + ')' : '') + '. Run 100x proof again, and take each picture again');
  }
  if (proof.kind === 'fix') {
    const pairs = [...after].filter(([key, entry]) => {
      const red = before.get(key);
      // A command that failed and then passed on the very same files is flaky, not fixed.
      return red && !entry.check && !(red.tree && red.tree === entry.tree) && (red.shot ? !samePicture(root, proof, red, entry) : !red.passed);
    });
    if (!pairs.length) errors.push('Nothing shows the bug and then shows it gone. Record the same steps twice: 100x proof try "<steps>" --before --run "<command>" on the old code, where it has to fail, and the same command without --before on the new code. For a screen, use the same words with --shot, before and after');
  }
  const changed = changedFiles(root, proof.start, tree);
  if (changed && !changed.length) errors.push('No file differs from when this task began, so there is no change to prove');
  const review = secondLook(root, proof, { skip: noReview, by: judge });
  if (review?.error) errors.push(review.error);
  const gaps = notChecked.map(oneLine).filter(Boolean);
  if (!gaps.length) errors.push('Say what you did not check with --not-checked "<what>", once for each. When nothing is left, --not-checked nothing');
  if (errors.length) throw new CliError('Not proven yet. ' + plural(errors.length, 'problem') + '.\n' + errors.map((error) => '- ' + error + '.').join('\n'));
  Object.assign(proof, { finishedAt: now.toISOString(), changed, review, notChecked: gaps.length === 1 && gaps[0].toLowerCase() === 'nothing' ? [] : gaps });
  save(root, proof);
  fs.writeFileSync(receiptFile(root, proof.id), buildReceipt(proof, { full: true }));
  return { proof, receipt: buildReceipt(proof) };
}

function samePicture(root, proof, a, b) {
  return fs.readFileSync(proofDir(root, proof.id, a.shot)).equals(fs.readFileSync(proofDir(root, proof.id, b.shot)));
}

export function dropProof(root, id, why, now = new Date()) {
  const proof = mustBeOpen(pick(root, id));
  if (!oneLine(why)) throw new CliError('Say why: 100x proof drop "<why>"');
  proof.dropped = { at: now.toISOString(), why: oneLine(why) };
  save(root, proof);
  return proof;
}

export function outcome(entry) {
  if (entry.shot) return 'seen';
  if (entry.timedOut) return 'never ended';
  if (entry.passed) return 'works';
  return entry.exit === 0 ? 'the output lacks "' + cut(entry.expect, 40) + '"' : 'fails, exit ' + entry.exit;
}

// Text for one table cell or one line of Markdown. What a command printed is somebody else's text, so nothing in it may end the cell or start markup.
const cell = (text) => oneLine(text).replace(/[\\|<>*_[\]]/g, (mark) => '\\' + mark);
const code = (text) => {
  const flat = oneLine(text).replaceAll('|', '\\|');
  const fence = '`'.repeat(Math.max(0, ...[...flat.matchAll(/`+/g)].map((hit) => hit[0].length)) + 1);
  return fence.length > 1 ? fence + ' ' + flat + ' ' + fence : fence + flat + fence;
};

// Short enough to paste into a pull request or a chat, and plain Markdown, because a chat may show a tag as text. The saved file (full) also
// links the pictures and lists the whole commands, which only make sense beside it.
export function buildReceipt(proof, { full = false } = {}) {
  const before = latest(proof, true);
  const after = [...latest(proof, false)];
  const used = after.filter(([, entry]) => !entry.check);
  const checks = after.filter(([, entry]) => entry.check);
  const was = (entry) => (!entry ? 'not tried' : entry.shot ? (full ? '[picture](' + entry.shot + ')' : 'seen in a picture') : cell(outcome(entry)) + (entry.said ? ', ' + code(cut(entry.said, 70)) : ''));
  const lines = ['**' + (proof.kind === 'fix' ? 'Fixed' : 'Built') + ', and here is the proof**', '', '**Asked:** ' + cell(proof.ask), ''];
  const anyBefore = used.some(([key]) => before.has(key));
  lines.push(anyBefore ? '| Tried | Before | After |' : '| Tried | Result |', anyBefore ? '|---|---|---|' : '|---|---|');
  for (const [key, entry] of used) lines.push('| ' + [cell(entry.what), ...(anyBefore ? [was(before.get(key))] : []), was(entry)].join(' | ') + ' |');
  lines.push('');
  if (checks.length) lines.push('**The project\'s own checks:** ' + checks.map(([, entry]) => code(cut(entry.run, 120)) + ' passes').join(', '), '');
  if (proof.changed) lines.push('**Changed:** ' + plural(proof.changed.length, 'file') + ', ' + proof.changed.slice(0, 6).map(code).join(', ') + (proof.changed.length > 6 ? ' and ' + (proof.changed.length - 6) + ' more' : ''), '');
  else lines.push('**Changed:** not known, because git could not compare the files. Nor can the tool tell whether they changed after the last try', '');
  if (proof.review?.looked) lines.push('**Second look:** a separate judge' + (proof.review.by ? ' (' + cell(proof.review.by) + ')' : '') + ' used it and ' + (proof.review.better ? 'found the project better with it' : 'did NOT find the project better with it') + (proof.review.drifting ? ', and said it does more than was asked' : '') + '. Its findings are answered', '');
  else if (proof.review) lines.push('**Second look:** none, ' + cell(proof.review.why), '');
  lines.push('**Not checked:** ' + (proof.notChecked.length ? proof.notChecked.map(cell).join('; ') : 'the agent named nothing'), '');
  const pictures = used.some(([, entry]) => entry.shot);
  lines.push('100x ran each command and recorded the result.' + (pictures ? ' The pictures were taken by the agent, and 100x checked only that they are new and not blank.' : ''), '');
  const commands = used.filter(([, entry]) => entry.run);
  if (full && commands.length) {
    lines.push('## The commands', '');
    for (const [, entry] of commands) lines.push('- ' + cell(entry.what) + (entry.cwd === '.' ? '' : ', in ' + code(entry.cwd)), '', ...entry.run.split('\n').map((line) => '      ' + line), '');
  }
  return lines.join('\n');
}
