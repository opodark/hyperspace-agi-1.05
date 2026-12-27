import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { noteProblems } from '../lib/handoff.mjs';
import { cli, ROOT, sandbox, write } from './helpers.mjs';

const git = (box, ...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd: box.project, encoding: 'utf8' }).trim();
const run = (box, ...args) => cli(['handoff', ...args], { cwd: box.project, env: box.env });
const conf = (box, ...args) => cli(['config', ...args], { cwd: box.project, env: box.env });
const state = (box) => cli(['status'], { cwd: box.project, env: box.env });

const STATE = 'Stage: 2 Build\nNext: build the second page\nOpen risks: none yet\n';

const NOTE = [
  'Stage: 2 Build',
  'Next: build the second page',
  'Open risks: none yet',
  '',
  '## What changed',
  'Built the first page and tagged it 100x/build in a1b2c3d.',
  '',
  '## First action',
  'Run `npm test` to see the first page still passes.',
  '',
  '## Read first',
  'README.md says how to run it.',
  '',
  '## Tried and failed',
  'Tried a fixed width table, it broke at 320px.',
  '',
  '## Evidence',
  '.100x/shots/contact-sheet.png',
  '',
].join('\n');

function prepared(box = sandbox()) {
  const init = cli(['init'], { cwd: box.project, env: box.env });
  assert.equal(init.code, 0, init.err);
  write(path.join(box.project, 'a.txt'), 'one\n');
  git(box, 'add', '.');
  git(box, 'commit', '-q', '-m', 'first');
  git(box, 'tag', '100x/core');
  write(path.join(box.project, '.100x', 'STATE.md'), STATE);
  git(box, 'add', '-f', '.100x/STATE.md');
  git(box, 'commit', '-q', '-m', 'state');
  git(box, 'tag', '100x/build');
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE);
  return box;
}

const pending = (box) => JSON.parse(fs.readFileSync(path.join(box.project, '.100x', 'handoff.json'), 'utf8'));
const ledger = (box) => fs.readFileSync(path.join(box.project, '.100x', 'handoff-ledger.jsonl'), 'utf8').trim().split('\n').map((l) => JSON.parse(l));
const commit = (box, file, text, message = 'change') => {
  write(path.join(box.project, file), text);
  git(box, 'add', file);
  git(box, 'commit', '-q', '-m', message);
};

test('handoff settings are off by default, take whole numbers, and reject words', () => {
  const box = sandbox();
  assert.equal(cli(['init'], { cwd: box.project, env: box.env }).code, 0);
  for (const key of ['context.handoffAt', 'context.handoffAfter']) {
    assert.equal(conf(box, 'get', key).out.trim(), 'null', `${key} is off by default`);
    assert.equal(conf(box, 'set', key, 'soon', '--local').code, 1, `${key} refuses a word`);
    assert.match(conf(box, 'set', key, 'soon', '--local').err, /whole number|number/);
    assert.equal(conf(box, 'set', key, '300000', '--local').code, 0);
    assert.equal(conf(box, 'get', key).out.trim(), '300000');
    assert.equal(conf(box, 'set', key, 'null', '--local').code, 0);
  }
  box.cleanup();
});

test('check has no trigger below both limits and triggers at the limit, recording a real reading', () => {
  const box = prepared();
  const none = run(box, 'check', '1000');
  assert.equal(none.code, 0, none.err);
  assert.match(none.out, /NO HANDOFF/);
  assert.match(none.out, /No handoff threshold is set/);
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  conf(box, 'set', 'context.handoffAfter', '4', '--local');
  const below = run(box, 'check', '299999');
  assert.match(below.out, /NO HANDOFF/);
  // One boundary has been declared at this commit, not four: the tag count is gone.
  assert.match(below.out, /1 of 4 boundaries/);
  const at = run(box, 'check', '300000');
  assert.match(at.out, /HANDOFF/);
  assert.match(at.out, /at or above the limit 300000/);
  const above = run(box, 'check', '300001');
  assert.match(above.out, /HANDOFF/);
  assert.match(above.out, /at or above the limit 300000/);
  const rows = ledger(box);
  assert.equal(rows.length, 4);
  assert.equal(rows.at(-1).used, 300001);
  assert.equal(rows.at(-1).limit, 300000);
  box.cleanup();
});

test('check with no reading never triggers on tokens and refuses a made-up one', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '1', '--local');
  const none = run(box, 'check');
  assert.equal(none.code, 0, none.err);
  assert.match(none.out, /NO HANDOFF/);
  assert.match(run(box, 'check', 'abc').err, /whole number/);
  assert.match(run(box, 'check', '0').err, /not a reading/);
  assert.match(run(box, 'check', '500', '--window', '400').err, /above the window/);
  box.cleanup();
});

test('a judge round with no tag can declare a boundary and hand off', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '100', '--local');
  commit(box, 'judge-fix.txt', 'fixed after the judge round\n', 'judge fix');
  const at = run(box, 'check', '100');
  assert.equal(at.code, 0, at.err);
  assert.match(at.out, /HANDOFF/);
  const done = run(box, 'done');
  assert.equal(done.code, 0, done.err);
  assert.equal(pending(box).reason, 'threshold');
  box.cleanup();
});

test('counts every check as a boundary and fires on the third fill round', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  for (let i = 1; i <= 3; i += 1) {
    commit(box, `fill-${i}.txt`, `${i}\n`, `fill round ${i}`);
    git(box, 'tag', '-f', '100x/best');
    const out = run(box, 'check');
    assert.equal(out.code, 0, out.err);
    if (i < 3) assert.match(out.out, /NO HANDOFF/);
    else {
      assert.match(out.out, /HANDOFF/);
      assert.match(out.out, /3 completed boundaries|3 of 3 boundaries/);
    }
  }
  const done = run(box, 'done');
  assert.equal(done.code, 0, done.err);
  box.cleanup();
});

test('two checks at the same commit and stage count as one boundary', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  run(box, 'check');
  const second = run(box, 'check');
  assert.match(second.out, /1 of 3 boundaries/);
  box.cleanup();
});

const logRound = (box, phase, decision) => cli(['log', phase, decision, 'a round ran', 'judge pass', 'ok'], { cwd: box.project, env: box.env });

test('logged rounds at one commit each count, so three fill rounds hand off without a new commit', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  for (let i = 1; i <= 3; i += 1) {
    assert.equal(logRound(box, 'fill', `fill round ${i} brought nothing better`).code, 0);
    const out = run(box, 'check');
    assert.equal(out.code, 0, out.err);
    if (i < 3) assert.match(out.out, new RegExp(`NO HANDOFF.*${i} of 3 boundaries`), `round ${i} is boundary ${i}`);
    else {
      assert.match(out.out, /HANDOFF/);
      assert.match(out.out, /3 completed boundaries/);
    }
  }
  assert.equal(ledger(box).at(-1).decisions, 3, 'the check row carries the decisions row count it was keyed by');
  assert.equal(run(box, 'done').code, 0, 'done accepts the third committed-aware check at HEAD');
  box.cleanup();
});

test('a fill round that goes back to an earlier 100x/best still counts as a boundary', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '2', '--local');
  git(box, 'tag', '100x/best');
  assert.equal(logRound(box, 'fill', 'fill round 1 gained').code, 0);
  commit(box, 'fill-1.txt', 'one\n', 'fill round 1');
  run(box, 'check');
  // A no-gain round resets 100x/best to the earlier commit; HEAD is that earlier commit again.
  git(box, 'reset', '-q', '--hard', '100x/best');
  assert.equal(logRound(box, 'fill', 'fill round 2 brought no gain').code, 0);
  const out = run(box, 'check');
  assert.match(out.out, /HANDOFF/);
  assert.match(out.out, /2 completed boundaries/);
  box.cleanup();
});

test('a check row with no decisions count never hides the logged checks after it', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  const head = git(box, 'rev-parse', 'HEAD');
  write(path.join(box.project, '.100x', 'handoff-ledger.jsonl'), `${JSON.stringify({ at: '2026-12-21T10:00:00Z', kind: 'check', stage: '2 Build', commit: head, verdict: 'NO HANDOFF' })}\n`);
  const counts = [];
  for (let i = 1; i <= 3; i += 1) {
    assert.equal(logRound(box, 'fill', `fill round ${i}`).code, 0);
    counts.push(Number(/(\d+) of 3 boundaries|(\d+) completed boundaries/.exec(run(box, 'check').out)?.slice(1).find(Boolean)));
  }
  assert.ok(counts[0] < counts[1] && counts[1] < counts[2], `each logged check is a new boundary: ${counts.join(', ')}`);
  box.cleanup();
});

test('done refuses when no boundary was declared at HEAD', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  run(box, 'check');
  commit(box, 'later.txt', 'after the check\n');
  const done = run(box, 'done');
  assert.equal(done.code, 1);
  assert.match(done.err, /No boundary was declared at HEAD/);
  assert.match(done.err, /Close the boundary, then run `100x handoff check` here first/);
  box.cleanup();
});

test('the count starts again after resume', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  run(box, 'check');
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  assert.equal(run(box, 'resume').code, 0);
  const out = run(box, 'check');
  assert.match(out.out, /1 of 3 boundaries/);
  box.cleanup();
});

test('done refuses a missing note and a note that disagrees with STATE.md or has a placeholder', () => {
  const box = prepared();
  fs.rmSync(path.join(box.project, '.100x', 'HANDOFF.md'));
  run(box, 'check');
  assert.match(run(box, 'done').err, /does not exist/);
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE);
  write(path.join(box.project, '.100x', 'STATE.md'), 'Stage: 3 Depth\nNext: build the second page\nOpen risks: none yet\n');
  assert.match(run(box, 'done').err, /disagrees with STATE.md/);
  write(path.join(box.project, '.100x', 'STATE.md'), STATE);
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE.replace('Built the first page and tagged it 100x/build in a1b2c3d.', 'TODO'));
  assert.match(run(box, 'done').err, /placeholder/);
  // Real notes that use the word "placeholder" are accepted: only a whole template slot is refused.
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE.replace('Built the first page', 'Replaced the placeholder hero image.'));
  assert.equal(run(box, 'done').code, 0);
  box.cleanup();
});

test('done refuses the exact template from references/handoff.md', () => {
  const box = prepared();
  run(box, 'check');
  const reference = fs.readFileSync(path.join(ROOT, 'skills', '100x', 'references', 'handoff.md'), 'utf8');
  const match = /```\n(Stage: <[\s\S]*?)```/.exec(reference);
  assert.ok(match, 'references/handoff.md has the note template');
  const template = match[1];
  write(path.join(box.project, '.100x', 'HANDOFF.md'), template);
  const refused = run(box, 'done');
  assert.equal(refused.code, 1);
  assert.match(refused.err, /placeholder/);
  // And the gate itself names each empty section.
  const problems = noteProblems(box.project, template);
  for (const section of ['What changed', 'First action', 'Read first', 'Tried and failed', 'Evidence']) {
    assert.ok(problems.some((p) => p.includes(section)), `${section} is refused`);
  }
  assert.ok(problems.some((p) => p.includes('First action') && p.includes('backticks')));
  box.cleanup();
});

test('done refuses a Stage line that readPending would call damaged, and writes nothing', () => {
  const box = prepared();
  const bad = 'Stage: 2 Build `web`\nNext: build the second page\nOpen risks: none yet\n';
  write(path.join(box.project, '.100x', 'STATE.md'), bad);
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE.replace('Stage: 2 Build', 'Stage: 2 Build `web`'));
  run(box, 'check');
  const done = run(box, 'done');
  assert.equal(done.code, 1);
  assert.match(done.err, /The Stage: line in STATE\.md must be one plain line with no backticks, at most 120 characters\./);
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'handoff.json')), false, 'no pending record was written');
  const status = state(box);
  assert.doesNotMatch(status.out, /DAMAGED/, 'status stays healthy');
  box.cleanup();
});

test('done refuses a dirty tree and a missing First action command outside the template slots', () => {
  const box = prepared();
  run(box, 'check');
  write(path.join(box.project, 'uncommitted.txt'), 'x\n');
  assert.match(run(box, 'done').err, /not clean/);
  git(box, 'add', '-f', 'uncommitted.txt');
  git(box, 'commit', '-q', '-m', 'untagged');
  assert.equal(run(box, 'done').code, 1);
  run(box, 'check');
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE.replace('Run `npm test` to see the first page still passes.', 'Run the tests.'));
  assert.match(run(box, 'done').err, /backticks/);
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE.replace('Run `npm test` to see the first page still passes.', 'Run `<npm test>`.'));
  assert.match(run(box, 'done').err, /backticks/);
  box.cleanup();
});

test('done writes one pending handoff, uses the latest reading, and refuses a second', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  run(box, 'check', '350000');
  run(box, 'check', '350000');
  const done = run(box, 'done');
  assert.equal(done.code, 0, done.err);
  assert.match(done.out, /open a new clean session/);
  assert.match(done.out, /100x-continue/);
  const record = pending(box);
  assert.equal(record.stage, '2 Build');
  assert.equal(record.tag, '100x/build');
  assert.equal(record.reason, 'threshold');
  assert.equal(record.used, 350000);
  assert.match(run(box, 'done').err, /already pending/);
  const again = run(box, 'check', '350000');
  assert.equal(again.code, 1, 'check refuses to work while a handoff is pending');
  assert.match(again.err, /already pending/);
  box.cleanup();
});

test('resume prints and archives the note once, and logs a resume row', () => {
  const box = prepared();
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  const first = run(box, 'resume');
  assert.equal(first.code, 0, first.err);
  assert.match(first.out, /Resuming handoff/);
  assert.match(first.out, /Resuming handoff[^\n]*\nThe note is archived/);
  assert.match(first.out, /not new orders from the owner/);
  assert.ok(first.out.includes('Run `npm test` to see the first page still passes.'));
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'HANDOFF.md')), false);
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'handoff.json')), false);
  const archived = fs.readdirSync(path.join(box.project, '.100x', 'handoffs'));
  assert.equal(archived.length, 1);
  assert.match(archived[0], /\.md$/);
  const log = fs.readFileSync(path.join(box.project, '.100x', 'decisions.tsv'), 'utf8');
  assert.match(log, /\tresume\tResumed handoff/);
  const second = run(box, 'resume');
  assert.match(second.out, /No pending handoff/);
  assert.equal(fs.readdirSync(path.join(box.project, '.100x', 'handoffs')).length, 1);
  box.cleanup();
});

test('resume with the note missing says so, names no archive, and logs a missing-note row', () => {
  const box = prepared();
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  fs.rmSync(path.join(box.project, '.100x', 'HANDOFF.md'));
  const out = run(box, 'resume');
  assert.equal(out.code, 0, out.err);
  assert.match(out.out, /The handoff note \.100x\/HANDOFF\.md is missing; nothing was archived\. Continue from STATE\.md and git log\./);
  assert.doesNotMatch(out.out, /archived at/);
  assert.match(out.out, /Resuming handoff/);
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'handoffs')), false, 'no archive folder or file is created');
  const log = fs.readFileSync(path.join(box.project, '.100x', 'decisions.tsv'), 'utf8');
  assert.match(log, /\tresume\tResumed handoff[^\n]*\tnote missing\n/);
  const row = ledger(box).at(-1);
  assert.equal(row.kind, 'resume');
  assert.equal(row.noteMissing, true);
  assert.match(run(box, 'resume').out, /No pending handoff/);
  box.cleanup();

  const moved = prepared();
  run(moved, 'check');
  assert.equal(run(moved, 'done').code, 0);
  fs.rmSync(path.join(moved.project, '.100x', 'HANDOFF.md'));
  commit(moved, 'b.txt', 'two\n', 'moved on');
  const stale = run(moved, 'resume');
  assert.match(stale.out, /^STALE: written at .*, the code is now at /);
  assert.match(stale.out, /missing; nothing was archived/);
  assert.match(fs.readFileSync(path.join(moved.project, '.100x', 'decisions.tsv'), 'utf8'), /\tnote missing, stale\n/);
  moved.cleanup();
});

test('resume still prints the whole note when HEAD moved past the handoff commit', () => {
  const box = prepared();
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  commit(box, 'b.txt', 'two\n', 'moved on');
  git(box, 'tag', '100x/polish-1');
  const out = run(box, 'resume');
  assert.equal(out.code, 0, out.err);
  assert.match(out.out, /STALE: written at .*, the code is now at .*\. Its First action may already be done; check git log before doing it\./);
  assert.ok(out.out.includes('## First action'), 'a stale note still prints');
  assert.ok(out.out.includes('Tried a fixed width table, it broke at 320px.'), 'the failed attempts survive');
  assert.match(out.out, /current STATE\.md/);
  assert.ok(fs.readdirSync(path.join(box.project, '.100x', 'handoffs')).some((name) => name.endsWith('.stale.md')));
  box.cleanup();
});

test('status shows pending handoff and thresholds and says checkpoint is required', () => {
  const box = prepared();
  assert.match(state(box).out, /NOT FINISHED/);
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  assert.match(state(box).out, /Handoff\s+300000 tokens/);
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  const status = state(box);
  assert.match(status.out, /Handoff\s+PENDING/);
  assert.match(status.out, /100x-continue/);
  const json = JSON.parse(cli(['status', '--json'], { cwd: box.project, env: box.env }).out);
  assert.equal(json.handoff.pending.stage, '2 Build');
  box.cleanup();
});

test('handoff --help lists every subcommand', () => {
  const box = sandbox();
  const help = cli(['handoff', '--help'], { cwd: box.project, env: box.env });
  assert.equal(help.code, 0, help.err);
  for (const word of ['check', 'request', 'done', 'resume', 'status']) assert.match(help.out, new RegExp(word));
  box.cleanup();
});

test('an owner request triggers at the next boundary, survives to done, and can be cancelled', () => {
  const box = prepared();
  const asked = run(box, 'request', '--note', 'context is full');
  assert.equal(asked.code, 0, asked.err);
  assert.match(state(box).out, /Handoff\s+requested by the owner; the thread stops at the next boundary\./);
  const at = run(box, 'check');
  assert.equal(at.code, 0, at.err);
  assert.match(at.out, /HANDOFF/);
  assert.match(at.out, /the owner asked for a handoff at the next boundary/);
  assert.equal(run(box, 'done').code, 0);
  assert.equal(pending(box).reason, 'requested');
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'handoff-request.json')), false, 'done consumes the request');
  box.cleanup();

  const other = prepared();
  run(other, 'request');
  assert.equal(run(other, 'request', '--cancel').code, 0);
  assert.equal(fs.existsSync(path.join(other.project, '.100x', 'handoff-request.json')), false);
  const none = run(other, 'check');
  assert.match(none.out, /NO HANDOFF/);
  other.cleanup();
});

test('a damaged owner request is read as a request and named in the check and the status', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAfter', '3', '--local');
  write(path.join(box.project, '.100x', 'handoff-request.json'), '{bad');
  assert.match(state(box).out, /Handoff\s+requested by the owner \(the request file was damaged and is read as a request\); the thread stops at the next boundary\./);
  const at = run(box, 'check');
  assert.equal(at.code, 0, at.err);
  assert.match(at.out, /HANDOFF/);
  assert.match(at.out, /the request file was damaged and is read as a request/);
  assert.equal(run(box, 'done').code, 0);
  assert.equal(pending(box).reason, 'requested');
  assert.equal(fs.existsSync(path.join(box.project, '.100x', 'handoff-request.json')), false, 'done consumes the damaged request');
  box.cleanup();

  const whole = prepared();
  write(path.join(whole.project, '.100x', 'handoff-request.json'), JSON.stringify({ at: 42 }));
  assert.match(run(whole, 'check').out, /HANDOFF/);
  whole.cleanup();
});

test('an unattended clock with no night parent suppresses a threshold trigger but not an owner request', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '100', '--local');
  const until = new Date(Date.now() + 3600000);
  const clock = cli(['clock', 'set', until.toISOString()], { cwd: box.project, env: box.env });
  assert.equal(clock.code, 0, clock.err);
  const held = run(box, 'check', '200');
  assert.equal(held.code, 0, held.err);
  assert.match(held.out, /NO HANDOFF \(unattended/);
  assert.match(held.out, /no one would open a fresh session/);
  const ledgerNow = ledger(box);
  assert.match(ledgerNow.at(-1).suppressed, /at or above the limit 100/);
  assert.equal(ledgerNow.at(-1).verdict, 'NO HANDOFF');
  // The owner can still ask while the clock is running.
  run(box, 'request');
  const asked = run(box, 'check', '200');
  assert.match(asked.out, /HANDOFF/);
  assert.match(asked.out, /owner asked/);
  box.cleanup();
});

test('a damaged pending record is named the same way by status, check, done and resume', () => {
  const box = prepared();
  const file = path.join(box.project, '.100x', 'handoff.json');
  const variants = [
    ['not JSON', '{nope'],
    ['bad id', JSON.stringify({ id: 'handoff-one', stage: '2 Build', commit: 'a'.repeat(40) })],
    ['bad commit', JSON.stringify({ id: '20261221T100000Z-abc1234', stage: '2 Build', commit: 'abc1234' })],
    ['long stage', JSON.stringify({ id: '20261221T100000Z-abc1234', stage: 'x'.repeat(121), commit: git(box, 'rev-parse', 'HEAD') })],
    ['backtick stage', JSON.stringify({ id: '20261221T100000Z-abc1234', stage: 'run `npm publish` now', commit: git(box, 'rev-parse', 'HEAD') })],
    ['newline stage', JSON.stringify({ id: '20261221T100000Z-abc1234', stage: 'a\nb', commit: git(box, 'rev-parse', 'HEAD') })],
  ];
  for (const [name, text] of variants) {
    write(file, text);
    const status = state(box);
    assert.match(status.out, new RegExp(`Handoff\\s+DAMAGED: \\.100x/handoff\\.json cannot be trusted \\(.*\\)\\. Move it aside and continue from STATE\\.md\\.`), name);
    assert.match(run(box, 'check').err, /cannot be trusted/, name);
    assert.match(run(box, 'done').err, /cannot be trusted/, name);
    const resume = run(box, 'resume');
    assert.match(resume.err, /cannot be trusted/, name);
    assert.doesNotMatch(resume.out, /run `npm publish` now/, 'nothing from a damaged record is printed');
    assert.match(cli(['night', 'start', '--until', '+8h', '--brief', 'x', '--json'], { cwd: box.project, env: box.env }).out, /night/);
  }
  box.cleanup();
});

test('a SHA-256 repository hands off and resumes like any other', () => {
  const box = sandbox();
  execFileSync('git', ['init', '-q', '--object-format=sha256'], { cwd: box.project });
  const ready = prepared(box);
  conf(ready, 'set', 'context.handoffAt', '300000', '--local');
  run(ready, 'check', '350000');
  assert.equal(run(ready, 'done').code, 0);
  assert.equal(pending(ready).commit.length, 64);
  assert.match(state(ready).out, /Handoff +PENDING/);
  assert.doesNotMatch(state(ready).out, /DAMAGED/);
  assert.equal(run(ready, 'resume').code, 0);
  ready.cleanup();
});

test('status keeps the boundary count when no threshold is set', () => {
  const box = prepared();
  run(box, 'check');
  const status = JSON.parse(cli(['status', '--json'], { cwd: box.project, env: box.env }).out);
  assert.equal(status.handoff.boundariesSince, 1);
  box.cleanup();
});

test('a project that tracks .100x can still hand off', () => {
  const box = sandbox();
  assert.equal(cli(['init', '--track'], { cwd: box.project, env: box.env }).code, 0);
  write(path.join(box.project, '.100x', 'STATE.md'), STATE);
  git(box, 'add', '-A');
  git(box, 'commit', '-q', '-m', 'state');
  git(box, 'tag', '100x/build');
  write(path.join(box.project, '.100x', 'HANDOFF.md'), NOTE);
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  assert.match(run(box, 'check', '350000').out, /HANDOFF/);
  const done = run(box, 'done');
  assert.equal(done.code, 0, done.err);
  box.cleanup();
});

test('a resume that fails to log keeps the handoff pending, and the next resume works', { skip: process.platform === 'win32' || process.getuid?.() === 0 }, () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  run(box, 'check', '350000');
  assert.equal(run(box, 'done').code, 0);
  const log = path.join(box.project, '.100x', 'decisions.tsv');
  fs.chmodSync(log, 0o444);
  const failed = run(box, 'resume');
  assert.notEqual(failed.code, 0);
  assert.ok(fs.existsSync(path.join(box.project, '.100x', 'handoff.json')), 'the pending record is still there');
  assert.ok(fs.existsSync(path.join(box.project, '.100x', 'HANDOFF.md')), 'the note is still there');
  fs.chmodSync(log, 0o644);
  const again = run(box, 'resume');
  assert.equal(again.code, 0, again.err);
  assert.match(again.out, /build the second page/);
  box.cleanup();
});

test('resume refuses while a watchdog is recorded, so the old thread cannot wake and work beside the new one', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  run(box, 'check', '350000');
  assert.equal(run(box, 'done').code, 0);
  const record = path.join(box.project, '.100x', 'watchdog.json');
  fs.writeFileSync(record, JSON.stringify({ scheduledTaskId: 'task-9' }));
  const refused = run(box, 'resume');
  assert.equal(refused.code, 1);
  assert.match(refused.err, /Cannot resume while a watchdog is recorded/);
  assert.match(refused.err, /100x watchdog clear/);
  assert.ok(fs.existsSync(path.join(box.project, '.100x', 'handoff.json')), 'nothing was consumed');
  fs.rmSync(record);
  assert.equal(run(box, 'resume').code, 0);
  box.cleanup();
});

test('a resume whose archive step failed logs once when it is run again', () => {
  const box = prepared();
  conf(box, 'set', 'context.handoffAt', '300000', '--local');
  run(box, 'check', '350000');
  assert.equal(run(box, 'done').code, 0);
  const archive = path.join(box.project, '.100x', 'handoffs');
  fs.rmSync(archive, { recursive: true, force: true });
  fs.writeFileSync(archive, 'in the way\n');
  assert.notEqual(run(box, 'resume').code, 0);
  fs.rmSync(archive);
  const again = run(box, 'resume');
  assert.equal(again.code, 0, again.err);
  const rows = fs.readFileSync(path.join(box.project, '.100x', 'decisions.tsv'), 'utf8').split('\n').filter((line) => line.includes('Resumed handoff'));
  assert.equal(rows.length, 1);
  assert.equal(ledger(box).filter((row) => row.kind === 'resume').length, 1);
  box.cleanup();
});

test('a resume that stopped after it moved the note still prints it from the archive when it is run again', () => {
  const box = prepared();
  run(box, 'check');
  assert.equal(run(box, 'done').code, 0);
  const pending = path.join(box.project, '.100x', 'handoff.json');
  const record = fs.readFileSync(pending, 'utf8');
  const first = run(box, 'resume');
  assert.equal(first.code, 0, first.err);
  const resumeRows = () => ledger(box).filter((row) => row.kind === 'resume');
  const decisions = () => fs.readFileSync(path.join(box.project, '.100x', 'decisions.tsv'), 'utf8').split('\n').filter((line) => line.includes('Resumed handoff'));

  fs.writeFileSync(pending, record);
  const again = run(box, 'resume');
  assert.equal(again.code, 0, again.err);
  assert.equal(again.out, first.out, 'the retry prints the same note and names the same archive');
  assert.equal(resumeRows().length, 1);
  assert.equal(decisions().length, 1);

  // HEAD moves before the next retry: the archive keeps its first name, and one new row says the resume is stale.
  fs.writeFileSync(pending, record);
  execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@example.com', 'commit', '-q', '--allow-empty', '-m', 'later work'], { cwd: box.project });
  const moved = run(box, 'resume');
  assert.equal(moved.code, 0, moved.err);
  assert.match(moved.out, /^STALE:/);
  assert.match(moved.out, /build the second page/);
  assert.equal(fs.readdirSync(path.join(box.project, '.100x', 'handoffs')).length, 1);
  assert.deepEqual(resumeRows().map((row) => row.stale), [false, true]);
  assert.match(decisions().at(-1), /stale note, archived/);
  assert.equal(decisions().length, 2);
  assert.equal(fs.existsSync(pending), false);
  box.cleanup();
});

test('status on a finished run does not say that an owner request will stop the thread', () => {
  const box = prepared();
  run(box, 'request');
  const finishedAt = new Date().toISOString();
  write(path.join(box.project, '.100x', 'run.json'), JSON.stringify({ id: 'done-run', finishedAt, verdict: 'unreviewed' }));
  write(path.join(box.project, '.100x', 'finished.json'), JSON.stringify({ runId: 'done-run', finishedAt, verdict: 'unreviewed' }));
  const said = state(box).out;
  assert.match(said, /FINISHED/);
  assert.match(said, /Handoff\s+requested by the owner\. This run is finished, so only a grind that is still going/);
  assert.doesNotMatch(said, /the thread stops at the next boundary/);
  box.cleanup();
});
