#!/usr/bin/env node
// The number the sponsors badge shows: GitHub's sponsor count plus the three supporters who sponsor the work away from GitHub, which GitHub
// does not count. GitHub's own number is the one shields.io publishes for the owner, so this reads that JSON badge and writes the shields.io
// endpoint badge the README reads, which the audit-status workflow pushes to the `badges` branch with the audit badges.
//
//   node scripts/sponsors-status.mjs --badges <dir> [--source <url>] [--extra <n>] [--fixture <file>]
//
// Exit 0: wrote <dir>/sponsors.json. Exit 2: the count could not be read, so nothing was written and the last published badge stays.
// Exit 3: the command line was wrong.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { plain, wantsHelp } from './plain.mjs';

// A sponsor away from GitHub changes this number, not the badge: the next run of the workflow writes the new total.
export const EXTRA = 3;

// Shields.io's JSON badge for GitHub Sponsors. It counts private sponsorships as well, which the public page does not show.
export const SOURCE = 'https://img.shields.io/github/sponsors/DeadInternetStudios.json';

const SCALES = { k: 1e3, M: 1e6, G: 1e9, T: 1e12, P: 1e15, E: 1e18 };

// Pure. The count on a shields.io badge, read from the JSON form of it: { label: 'sponsors', message: '0', ... }. Shields writes a plain
// number below a thousand and abbreviates above it ('1.2k'), so both are read back. Anything else is null: a badge with no readable number
// writes nothing rather than a guess.
export function countOf(body) {
  let badge;
  try {
    badge = JSON.parse(body);
  } catch {
    return null;
  }
  if (typeof badge?.message !== 'string') return null;
  const text = badge.message.replaceAll(',', '').trim();
  if (/^\d+$/.test(text)) return Number(text);
  const short = /^(\d+(?:\.\d+)?)([kMGTPE])$/.exec(text);
  return short ? Math.round(Number(short[1]) * SCALES[short[2]]) : null;
}

// Pure. The shields.io endpoint badge the README reads: one message that already holds both numbers.
export const badgeOf = (count, extra = EXTRA) => ({ schemaVersion: 1, label: 'sponsors', message: String(count + extra), color: 'blue' });

export const USAGE = [
  'Usage: node scripts/sponsors-status.mjs --badges <dir> [--source <url>] [--extra <n>] [--fixture <file>]',
  '  Writes <dir>/sponsors.json, the shields.io endpoint badge the README reads: GitHub sponsors plus the extra ones, as one number.',
  '  --source <url>    where the GitHub count comes from (default: the shields.io sponsors badge)',
  '  --fixture <file>  read that file instead of fetching, which is how the tests run it',
  '  --extra <n>       sponsors GitHub does not count (default: 3)',
  'Exit 0 wrote the badge, 2 the count could not be read, 3 bad usage.',
].join('\n');

async function fetchJson(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(15000), headers: { accept: 'application/json' } });
  if (!response.ok) throw new Error(url + ' answered HTTP ' + response.status);
  return response.text();
}

async function main(args) {
  const flags = { extra: EXTRA, fixture: null, source: SOURCE };
  let dir;
  for (let at = 0; at < args.length; at += 1) {
    const arg = args[at];
    if (arg !== '--badges' && arg !== '--source' && arg !== '--extra' && arg !== '--fixture') {
      console.error('Unknown argument "' + arg + '".');
      return 3;
    }
    const value = args[at + 1];
    if (value === undefined || value.startsWith('--')) {
      console.error(arg + ' needs a value.');
      return 3;
    }
    at += 1;
    if (arg === '--badges') dir = value;
    else if (arg === '--extra' && !/^\d+$/.test(value)) {
      console.error('--extra takes a whole number.');
      return 3;
    } else if (arg === '--extra') flags.extra = Number(value);
    else flags[arg.slice(2)] = value;
  }
  if (!dir) {
    console.error(USAGE);
    return 3;
  }
  let body;
  try {
    body = flags.fixture ? fs.readFileSync(flags.fixture, 'utf8') : await fetchJson(flags.source);
  } catch (error) {
    console.error('The GitHub sponsor count could not be read: ' + plain(error.message));
    return 2;
  }
  const count = countOf(body);
  if (count === null) {
    console.error('The sponsors badge holds no number a reader can trust: ' + plain(body).slice(0, 200));
    return 2;
  }
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, 'sponsors.json'), JSON.stringify(badgeOf(count, flags.extra)) + '\n');
  console.log('sponsors.json: GitHub says ' + count + ', plus ' + flags.extra + ' is ' + (count + flags.extra) + '. Read from ' + plain(flags.fixture ?? flags.source) + '.');
  return 0;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  if (wantsHelp(args)) console.log(USAGE);
  else process.exit(await main(args));
}
