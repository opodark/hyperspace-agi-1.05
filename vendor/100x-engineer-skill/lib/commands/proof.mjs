import fs from 'node:fs';
import { parseArgs } from 'node:util';
import { CliError } from '../errors.mjs';
import { posix } from '../paths.mjs';
import { addTry, dropProof, finishProof, listProofs, outcome, pick, proofRoot, receiptFile, startProof, stateOf, tryAgain, TRY_SECONDS, writeAsk } from '../proof.mjs';

const usage = `
100x proof start <fix|feature> "<what the owner asked>"
100x proof try "<what you did>" --run "<command>" [--expect "<text>"] [--before] [--check] [--timeout <seconds>]
100x proof try "<what you looked at>" --shot <picture.png> [--before]
100x proof again [--timeout <seconds>]
100x proof review "<how to run it>"
100x proof done --not-checked "<what>" [--judge "<which model>"] [--no-review "<why>"]
100x proof show
100x proof list
100x proof drop "<why>"

Shows that one fix or one feature works, and writes a short receipt. It needs no run and no \`100x init\`.
try runs the command itself and keeps the output and the exit code. A try passes on exit 0, and with --expect only when the output holds
that text. --before marks a try on the old code. In a fix that one has to fail, because it shows the bug.
--check marks one of the project's own checks, such as its test command. It has to pass, and it does not count as using the result.
A command that never started (exit 126 or 127) is not recorded. One that runs past --timeout (${TRY_SECONDS} seconds unless you say) is stopped and counts as failed.
A picture is one you took. It has to be a PNG, newer than the task and not blank.
again runs every command once more on the code as it is now.
review writes the ask and the task for one second look, and says how to start the judge. Then answer it in answers.md.
--judge names the model that looked, for the receipt. The tool cannot check that name.
done writes the receipt and prints it. It refuses while:
  nothing but the project's own checks was tried, or the last try of something failed
  a file changed after a try
  a fix has no steps that failed before and work after
  a feature has no second look and no --no-review "<why>"
  --not-checked is missing. Repeat it for each thing. Say nothing when there is none: --not-checked nothing
The files are in .100x/proof/<id>/, which git ignores. The receipt holds the last line each command printed, so read it before you share it.
With more than one proof open, add --id <id>.
`;

function seconds(value) {
  if (value === undefined) return TRY_SECONDS;
  const number = Number(value);
  if (!Number.isInteger(number) || number < 1 || number > 7200) throw new CliError('--timeout takes whole seconds from 1 to 7200.');
  return number;
}

// What a try meant for this proof, and whether it is what the task needs next. A bug that shows on the old code is good news.
function say(proof, entry) {
  const wanted = proof.kind === 'fix' && entry.before && entry.run ? !entry.passed : entry.passed || entry.before;
  const result = outcome(entry);
  const note = proof.kind === 'fix' && entry.before && entry.run ? (entry.passed ? '. That does not show the bug. Find steps that fail' : '. That shows the bug') : '';
  console.log((wanted ? 'ok    ' : 'FAIL  ') + entry.what + '. ' + (entry.before ? 'Before: ' : '') + result + note);
  if (!wanted && entry.said) console.log('      ' + entry.said);
  return wanted;
}

export default {
  name: 'proof',
  summary: 'Show that one fix or feature works, and write the receipt.',
  usage,
  async run(argv) {
    const { values, positionals } = parseArgs({
      args: argv,
      allowPositionals: true,
      options: { run: { type: 'string' }, expect: { type: 'string' }, shot: { type: 'string' }, before: { type: 'boolean' }, check: { type: 'boolean' }, timeout: { type: 'string' }, 'not-checked': { type: 'string', multiple: true }, 'no-review': { type: 'string' }, judge: { type: 'string' }, id: { type: 'string' } },
    });
    const [sub = 'show', ...words] = positionals;
    const root = proofRoot();
    const text = words.join(' ');
    if (sub === 'start') {
      const [kind, ...ask] = words;
      const proof = startProof(root, { kind, ask: ask.join(' ') });
      console.log('started ' + proof.id);
      if (!proof.start) console.log('git cannot compare the files here, so the receipt will not say what changed');
      console.log(kind === 'fix' ? 'Next: show the bug on the old code. 100x proof try "<steps>" --before --run "<command>"' : 'Next: build it, then use it. 100x proof try "<steps>" --run "<command>"');
      return undefined;
    }
    if (sub === 'try') {
      const { proof, entry } = await addTry(root, values.id, { what: text, run: values.run, expect: values.expect, shot: values.shot, before: Boolean(values.before), check: Boolean(values.check), seconds: seconds(values.timeout) });
      if (!say(proof, entry)) process.exitCode = 1;
      return undefined;
    }
    if (sub === 'again') {
      const { proof, done, pictures } = await tryAgain(root, values.id, { seconds: seconds(values.timeout) });
      if (!done.length && !pictures.length) console.log('Nothing to run again');
      const good = done.map((entry) => say(proof, entry));
      for (const what of pictures) console.log('old   ' + what + '. The files changed since this picture. Take it again with the same words');
      if (good.includes(false) || pictures.length) process.exitCode = 1;
      return undefined;
    }
    if (sub === 'review') {
      const { proof, ask, task, answers } = writeAsk(root, values.id, text);
      console.log('wrote ' + posix(ask));
      console.log('Next: 100x review-call --loop ' + proof.id + ' starts the judge the owner chose. With none chosen, start one fresh subagent and tell it only this: Read ' + posix(task) + ' and do what it says');
      console.log('Then answer each finding in ' + posix(answers));
      return undefined;
    }
    if (sub === 'done') {
      const { proof, receipt } = finishProof(root, values.id, { notChecked: values['not-checked'] ?? [], noReview: values['no-review'] ?? null, judge: values.judge ?? null });
      console.log(receipt);
      console.log('saved ' + posix(receiptFile(root, proof.id)));
      return undefined;
    }
    if (sub === 'drop') {
      console.log('dropped ' + dropProof(root, values.id, text).id);
      return undefined;
    }
    if (sub === 'list') {
      const all = listProofs(root);
      console.log(all.length ? all.map((proof) => stateOf(proof).padEnd(8) + '  ' + proof.id + '  ' + proof.ask).join('\n') : 'No proof here yet');
      return undefined;
    }
    if (sub === 'show') {
      const all = listProofs(root);
      const proof = values.id ? pick(root, values.id) : all.at(-1);
      if (!proof) throw new CliError('No proof here yet. Begin with 100x proof start.');
      if (stateOf(proof) === 'proven') console.log(fs.readFileSync(receiptFile(root, proof.id), 'utf8'));
      else {
        console.log(stateOf(proof) + '  ' + proof.id + '  ' + proof.ask);
        for (const entry of proof.tries) console.log('  ' + (entry.before ? 'before' : 'after ') + '  ' + entry.what + '. ' + outcome(entry));
      }
      return undefined;
    }
    throw new CliError('unknown proof command "' + sub + '". Run `100x proof --help`.');
  },
};
