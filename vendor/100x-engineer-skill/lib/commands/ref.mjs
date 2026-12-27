import fs from 'node:fs';
import path from 'node:path';
import { CliError } from '../errors.mjs';
import { REPO_ROOT } from '../paths.mjs';

const usage = `
100x ref [<name>] [<section>]

Prints a shared reference of the 100x suite, such as \`100x ref apps\`. The files live in the references folder of the 100x skill. The other skills of the suite call
them by name instead of by a path out of their own folder, so a skill installed on its own with \`npx skills add\` still reads them.
With no name it lists every reference and what it is for. A name that is not listed exits with code 1.
With words from a heading it prints only the sections under headings that hold them: \`100x ref kinds numbers\`, \`100x ref looks "deep sea"\`.
\`100x ref <name> contents\` lists the headings. Words that match no heading exit with code 1 and print the headings.
`;

const dir = () => path.join(REPO_ROOT, 'skills', '100x', 'references');
export const references = () => (fs.existsSync(dir()) ? fs.readdirSync(dir()).filter((file) => file.endsWith('.md')).map((file) => file.slice(0, -3)).sort() : []);

// The first sentence under the title says what the file is for.
function purpose(name) {
  const lines = fs.readFileSync(path.join(dir(), `${name}.md`), 'utf8').split('\n').filter((line) => line.trim() && !line.startsWith('#'));
  const first = lines[0] ?? '';
  const sentence = first.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? first;
  return sentence.length > 110 ? `${sentence.slice(0, 107)}...` : sentence;
}

// The text in parts, each starting at its `## ` heading. A line that looks like a heading inside a code fence does not start one.
function sections(text) {
  const parts = [];
  let fence = null;
  for (const line of text.split('\n')) {
    const mark = line.match(/^\s*(`{3,}|~{3,})/)?.[1];
    if (mark && !fence) fence = mark;
    else if (mark && mark[0] === fence[0] && mark.length >= fence.length && line.trim() === mark) fence = null;
    if (!fence && line.startsWith('## ')) parts.push({ heading: line.slice(3).trim(), lines: [] });
    parts.at(-1)?.lines.push(line);
  }
  return parts.map(({ heading, lines }) => ({ heading, text: `${lines.join('\n').trimEnd()}\n` }));
}

export default {
  name: 'ref',
  summary: 'Print a shared reference of the 100x suite by name.',
  usage,
  async run(argv) {
    const [name, ...extra] = argv;
    const names = references();
    if (!name) {
      const width = Math.max(...names.map((n) => n.length));
      for (const n of names) console.log(`${n.padEnd(width)}  ${purpose(n)}`);
      return undefined;
    }
    if (!names.includes(name)) throw new CliError(`No reference called "${name}". Run \`100x ref\` for the list: ${names.join(', ')}.`);
    const text = fs.readFileSync(path.join(dir(), `${name}.md`), 'utf8');
    if (!extra.length) {
      process.stdout.write(text);
      return undefined;
    }
    const wanted = extra.join(' ').toLowerCase();
    const parts = sections(text).filter((part) => part.heading !== 'Contents');
    if (wanted === 'contents') {
      for (const part of parts) console.log(part.heading);
      return undefined;
    }
    const found = parts.filter((part) => part.heading.toLowerCase().includes(wanted));
    if (!found.length) throw new CliError(`No section of ${name} has "${extra.join(' ')}" in its heading. The sections: ${parts.map((part) => part.heading).join(', ')}.`);
    process.stdout.write(found.map((part) => part.text).join('\n'));
    return undefined;
  },
};
