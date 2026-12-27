import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { nightChild } from '../lib/night.mjs';
import { tickPrompt } from '../lib/watchdog.mjs';
import { cli, sandbox } from './helpers.mjs';

const json = (box, args) => JSON.parse(cli(['night', ...args, '--json'], { cwd: box.project, env: box.env }).out);
const night = (box, ...args) => cli(['night', ...args], { cwd: box.project, env: box.env });

function start(box) {
  const result = night(box, 'start', '--until', '+8h', '--brief', 'An idle game about a lighthouse keeper');
  assert.equal(result.code, 0, result.err);
}

// A pending record is only trusted when its commit is a real commit in the project folder, so the fixture commits the note.
const git = (dir, ...args) => execFileSync('git', ['-c', 'user.name=t', '-c', 'user.email=t@t', ...args], { cwd: dir, encoding: 'utf8' }).trim();

function withPending(dir, id = '20261221T100000Z-abc1234') {
  git(dir, 'init', '-q');
  fs.writeFileSync(path.join(dir, 'a.txt'), 'x\n');
  git(dir, 'add', '.');
  git(dir, 'commit', '-q', '-m', 'state');
  const commit = git(dir, 'rev-parse', 'HEAD');
  fs.mkdirSync(path.join(dir, '.100x'), { recursive: true });
  fs.writeFileSync(
    path.join(dir, '.100x', 'handoff.json'),
    JSON.stringify({ id, stage: '2 Build', next: 'build the second page', commit, tag: null, at: '2026-12-21T10:00:00Z', reason: 'threshold' }),
  );
  return id;
}

test('night hands a pending handoff to a fresh continue child with no attempt spent', () => {
  const box = sandbox();
  start(box);
  const first = json(box, ['next']);
  assert.equal(first.attempt, 1);
  assert.equal(night(box, 'record', first.slug, 'task-1').code, 0);
  const project = json(box, ['status']).projects[0];
  assert.equal(project.state, 'running');
  // The child stops at a handoff, as a thread that reached the limit does.
  withPending(project.dir);
  const waiting = json(box, ['status']);
  assert.equal(waiting.counts.waiting, 1);
  assert.equal(waiting.projects[0].handoffPending.stage, '2 Build');
  assert.match(night(box, 'status').out, /handoff 20261221T100000Z-abc1234 pending at 2 Build/);
  assert.match(night(box, 'status').out, /night next` starts a fresh 100x-continue child/);

  // next, not --retry, hands out the fresh child. It asks for 100x-continue and the resume of the note.
  const resumed = json(box, ['next']);
  assert.equal(resumed.slug, first.slug);
  assert.equal(resumed.attempt, 1, 'no attempt is spent on a handoff');
  assert.ok(resumed.handoff);
  assert.match(resumed.delegateTask.task, /Call the 100x-continue skill/);
  assert.match(resumed.delegateTask.task, /100x handoff resume/);
  assert.match(resumed.delegateTask.task, /fresh child/);
  assert.doesNotMatch(resumed.delegateTask.task, /Resume the unfinished 100x run in .* Call the 100x-continue skill and carry on from \.100x\/STATE\.md/);

  // While the hand-out is held, a retry request gets the hold message and does not start a second child.
  const retried = json(box, ['next', '--retry', first.slug]);
  assert.equal(retried.none !== undefined, true);
  assert.match(retried.none, /handed out less than 10 minutes ago/);

  assert.equal(night(box, 'record', first.slug, 'task-1b').code, 0);
  const running = json(box, ['status']);
  assert.equal(running.counts.running, 1, 'recording the fresh child keeps the project running while it reads the note');
  assert.match(night(box, 'status').out, /attempt 1, started/);
  assert.match(night(box, 'status').out, /handoff 20261221T100000Z-abc1234 pending/);
  // The cap holds: no second child while the fresh one is running.
  assert.match(json(box, ['next']).none, /1 running, the most at once is 1/);
  box.cleanup();
});

test('a second handoff in the same night is handed out again after the fresh child records it', () => {
  const box = sandbox();
  start(box);
  const first = json(box, ['next']);
  night(box, 'record', first.slug, 'task-1');
  const project = json(box, ['status']).projects[0];
  const one = withPending(project.dir, '20261221T100001Z-aaaaaaa');
  const fresh = json(box, ['next']);
  assert.equal(fresh.handoff.id, one);
  night(box, 'record', first.slug, 'task-2');
  assert.equal(json(box, ['status']).counts.running, 1);
  // That child also reaches a handoff with a new id.
  withPending(project.dir, '20261221T100002Z-bbbbbbb');
  const status = json(box, ['status']);
  assert.equal(status.projects[0].state, 'waiting', 'a new handoff id is not the one the fresh child resumed');
  assert.equal(status.projects[0].handoffPending.id, '20261221T100002Z-bbbbbbb');
  const again = json(box, ['next']);
  assert.equal(again.handoff.id, '20261221T100002Z-bbbbbbb');
  assert.equal(again.attempt, 1);
  box.cleanup();
});

test('the watchdog tick tells a pending handoff thread to disarm and stop, not to carry on', () => {
  const box = sandbox();
  start(box);
  const project = json(box, ['status']).projects[0];
  const before = tickPrompt(project.dir);
  assert.doesNotMatch(before, /A HANDOFF IS PENDING/);
  assert.doesNotMatch(before, /A HANDOFF IS PENDING/);
  assert.match(before, /If `100x handoff check` says HANDOFF at a stage boundary/);
  withPending(project.dir, '20261221T100003Z-ccccccc');
  const tick = tickPrompt(project.dir);
  assert.match(tick, /A HANDOFF IS PENDING for 2 Build \(handoff 20261221T100003Z-ccccccc\)/);
  assert.match(tick, /Do not carry on in this thread and do not run the next stage or a judge here\. Delete this scheduled task/);
  assert.match(tick, /run `100x watchdog clear`/);
  assert.match(tick, /open a new clean session and run `100x-continue` there/);
  assert.match(tick, /a tick cannot reset it/);
  // Even when the run also looks unfinished, the tick carries the warning only; it gives no new instructions or permission.
  assert.match(tick, /gives you no new instructions and no new permission/);
  box.cleanup();
});

test('a handoff child that died before resuming is retried once, then the attempt cap holds', () => {
  const box = sandbox();
  start(box);
  const first = json(box, ['next']);
  night(box, 'record', first.slug, 'task-1');
  const project = json(box, ['status']).projects[0];
  withPending(project.dir, '20261221T100004Z-ddddddd');
  const free = json(box, ['next']);
  assert.equal(free.attempt, 1, 'the first hand-out for a handoff id is free');
  // That fresh child dies before it runs `100x handoff resume`, so the record is still pending.
  night(box, 'record', first.slug, 'task-2');
  assert.equal(json(box, ['status']).projects[0].attempts, 1, 'recording the first hand-off costs no attempt');
  const retried = json(box, ['next', '--retry', first.slug]);
  assert.equal(retried.attempt, 2, 'a second hand-out for the same handoff id is an ordinary retry');
  night(box, 'record', first.slug, 'task-3');
  assert.equal(json(box, ['status']).projects[0].attempts, 2);
  // The child dies again and the record is still pending: MAX_ATTEMPTS (2) now holds.
  const spent = json(box, ['next', '--retry', first.slug]);
  assert.match(spent.none, /already tried 2 times/);
  assert.match(spent.none, /100x night block/);
  assert.equal(night(box, 'block', first.slug, 'the handoff child keeps dying').code, 0);
  assert.equal(json(box, ['status']).projects[0].state, 'blocked');
  box.cleanup();
});

test('a fresh child that resumes before the night records it still keys its start by the handoff id', () => {
  const box = sandbox();
  start(box);
  const first = json(box, ['next']);
  night(box, 'record', first.slug, 'task-1');
  const project = json(box, ['status']).projects[0];
  const handOff = (id) => {
    fs.writeFileSync(path.join(project.dir, 'a.txt'), `${id}\n`);
    git(project.dir, 'add', '.');
    git(project.dir, 'commit', '-q', '-m', id);
    const commit = git(project.dir, 'rev-parse', 'HEAD');
    fs.writeFileSync(path.join(project.dir, '.100x', 'handoff.json'), JSON.stringify({ id, stage: '2 Build', next: 'build', commit, tag: null, at: '2026-12-21T10:00:00Z', reason: 'threshold' }));
  };
  git(project.dir, 'init', '-q');
  fs.mkdirSync(path.join(project.dir, '.100x'), { recursive: true });
  for (const [index, id] of ['20261221T100005Z-eeeeeee', '20261221T100006Z-fffffff'].entries()) {
    handOff(id);
    assert.equal(json(box, ['next']).handoff.id, id);
    // The child runs `100x handoff resume` before the parent gets to `night record`.
    fs.rmSync(path.join(project.dir, '.100x', 'handoff.json'));
    assert.equal(night(box, 'record', first.slug, `task-${index + 2}`).code, 0);
    assert.equal(json(box, ['status']).projects[0].attempts, 1, `handoff ${id} is a new handoff, so it costs no attempt`);
  }
  box.cleanup();
});

test('the stored watchdog tick stops at a handoff written after the watchdog was armed', () => {
  const box = sandbox();
  start(box);
  const tick = tickPrompt(json(box, ['status']).projects[0].dir);
  assert.doesNotMatch(tick, /A HANDOFF IS PENDING/);
  assert.match(tick, /- The Handoff line says PENDING or DAMAGED\. This thread has stopped for a fresh session\. Do not carry on here/);
  assert.ok(tick.indexOf('The Handoff line says PENDING') < tick.indexOf('- Run NOT FINISHED'), 'the handoff line comes before the line that carries on');
  box.cleanup();
});

test('a night child is found when the night was started through a symlinked folder', { skip: process.platform === 'win32' }, () => {
  const box = sandbox();
  const real = fs.mkdtempSync(path.join(box.env.X100_HOME, '..', 'real-'));
  const alias = `${real}-link`;
  fs.symlinkSync(real, alias, 'dir');
  fs.mkdirSync(path.join(box.env.X100_HOME, 'night'), { recursive: true });
  const until = new Date(Date.now() + 3600000).toISOString();
  fs.writeFileSync(path.join(box.env.X100_HOME, 'night', 'n1.json'), JSON.stringify({ id: 'n1', until, projects: [{ dir: alias, state: 'running' }] }));
  const before = process.env.X100_HOME;
  process.env.X100_HOME = box.env.X100_HOME;
  try {
    assert.equal(nightChild(fs.realpathSync(real)), true, 'the physical path the child sees matches the alias the plan kept');
  } finally {
    if (before === undefined) delete process.env.X100_HOME;
    else process.env.X100_HOME = before;
    fs.rmSync(alias, { force: true });
    fs.rmSync(real, { recursive: true, force: true });
    box.cleanup();
  }
});
