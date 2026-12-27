import { parseArgs } from 'node:util';
import { load } from '../config.mjs';
import { CliError } from '../errors.mjs';
import {
  cancelRequest,
  checkHandoff,
  describeCheck,
  describeDone,
  describeResume,
  handoffDone,
  handoffSummary,
  requestHandoff,
  resumeHandoff,
} from '../handoff.mjs';
import { requireRoot } from '../project.mjs';
import { clockStatus } from '../clock.mjs';
import { nightChild } from '../night.mjs';

const usage = `
100x handoff check [used] [--window N] [--json]     record this boundary's context reading and say whether to hand off
100x handoff request [--note "<why>"] [--cancel]   the owner asks for a handoff at the next boundary (or cancels the request)
100x handoff done [--json]                          after the note is written and the boundary is closed, record the pending handoff
100x handoff resume [--json]                        consume a pending handoff in a new session; 100x-continue calls it
100x handoff status [--json]                        show the thresholds, the owner request and the pending handoff

A handoff is a clean stop at a stage boundary. It is not auto-compact and does not reset this thread: the app, the owner or a
night parent opens a new session, and that session runs the 100x-continue skill.
check takes the number the app reports for this thread's context use, for example the used tokens beside its context meter.
Never estimate it. With no readable number, pass none and only the context.handoffAfter boundary count applies.
Both context.handoffAt and context.handoffAfter are off (null) by default. A reading that meets either limit prints HANDOFF.
request is the owner's trigger: "hand off", "fresh session" or "context is full" from the owner means run it and carry on to the next boundary.
Every boundary in the skills runs check, even with no threshold set: that row is what lets done pass. done refuses until STATE.md
is true, the note .100x/HANDOFF.md is complete and agrees with STATE.md, the tree is clean and check was run at HEAD. It writes
.100x/handoff.json. Write the note as \`100x ref handoff\` says.
resume archives the note under .100x/handoffs/, logs one resume row in .100x/decisions.tsv and prints the note. It does
nothing the second time. If HEAD has moved past the handoff commit the note is archived as stale and is still printed.
`;

export default {
  name: 'handoff',
  summary: 'Stop a long run at a stage boundary, write the note, and resume in a fresh session.',
  usage,
  async run(argv) {
    const { values, positionals } = parseArgs({
      args: argv,
      allowPositionals: true,
      options: { window: { type: 'string' }, json: { type: 'boolean' }, note: { type: 'string' }, cancel: { type: 'boolean' } },
    });
    const [sub, usedText] = positionals;
    const root = requireRoot();
    const config = load({ cwd: root }).effective;
    const out = (data, text) => console.log(values.json ? JSON.stringify(data, null, 2) : text);
    const whole = (text, name) => {
      if (!/^\d+$/.test(String(text))) throw new CliError(`${name} needs a whole number, not "${text}". Use the number the app reports, for example 300000.`);
      const n = Number(text);
      if (!Number.isSafeInteger(n)) throw new CliError(`${name} is too large.`);
      return n;
    };
    if (sub === 'check') {
      if (positionals.length > 2) throw new CliError('Usage: 100x handoff check [used] [--window N]');
      const used = usedText === undefined ? null : whole(usedText, 'The used token count');
      const size = values.window === undefined ? null : whole(values.window, '--window');
      if (size === 0) throw new CliError('--window needs a positive number.');
      if (used === 0) throw new CliError('A used token count of 0 is not a reading of a thread that has read anything. Pass the number the app reports.');
      if (size != null && used != null && used > size) throw new CliError(`The used count ${used} is above the window ${size}. Check the reading; do not use one you cannot trust.`);
      // A clock is running when the run is unattended. Only a night child has a parent that opens the fresh session; any other
      // thread left to its own clock would wait for the owner, so its threshold trigger is logged and not acted on.
      const unattended = clockStatus(root).state === 'running' && !nightChild(root);
      const result = checkHandoff(root, { used, window: size, config, unattended });
      return out(result, describeCheck(result));
    }
    if (sub === 'request') {
      if (values.cancel) {
        const had = cancelRequest(root);
        const text = had ? 'No handoff will be asked for. The thread carries on to the next boundary as usual.' : 'No handoff request was set.';
        return out({ requested: false, had }, text);
      }
      if (positionals.length > 1) throw new CliError('Usage: 100x handoff request [--note "<why>"] [--cancel]');
      const record = requestHandoff(root, { note: values.note });
      return out({ requested: true, at: record.at, note: record.note ?? null }, 'Handoff requested by the owner. Carry on with the current step, run `100x handoff check` when this boundary closes; it will say HANDOFF and the thread stops after `100x handoff done`.');
    }
    if (sub === 'done') {
      if (positionals.length > 1) throw new CliError('Usage: 100x handoff done');
      const pending = handoffDone(root);
      return out({ pending, description: describeDone(pending) }, describeDone(pending));
    }
    if (sub === 'resume') {
      if (positionals.length > 1) throw new CliError('Usage: 100x handoff resume');
      const result = resumeHandoff(root);
      return out(result, describeResume(result));
    }
    if (sub === 'status' || sub === undefined) {
      const summary = handoffSummary(root, config);
      const text = summary.damaged
        ? `Handoff  DAMAGED: .100x/handoff.json cannot be trusted (${summary.damaged}). Move it aside and continue from STATE.md.`
        : summary.pending
          ? `Handoff ${summary.pending.id} pending at ${summary.pending.stage}. Open a new clean session and run \`100x-continue\` there.`
          : summary.request
            ? summary.request.damaged
              ? 'Handoff requested by the owner (the request file was damaged and is read as a request); the thread stops at the next boundary.'
              : 'Handoff requested by the owner; the thread stops at the next boundary.'
            : `No handoff pending. ${summary.limit == null ? 'context.handoffAt is off' : `context.handoffAt is ${summary.limit} tokens`}; ${summary.after == null ? 'context.handoffAfter is off' : `context.handoffAfter is ${summary.after}`}. ${summary.boundariesSince} completed boundaries since the last handoff.`;
      return out(summary, text);
    }
    throw new CliError(`Unknown handoff command "${sub}". Use check, request, done, resume or status.`);
  },
};
