// The English README defines the two buttons and the two rows of tiles. Translations use
// the same targets, pictures and layout, with their own accessible text.
// The previous Shields catalogue below is retained for checks of report
// sources and for migrating older copies. Never write it into a new page.
//
//   node scripts/trust-badges.mjs            check English and write the translations
//   node scripts/trust-badges.mjs --check    say which copies differ, and exit 1 when one does
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { PARTNERS } from './audit-status.mjs';
import { wantsHelp } from './plain.mjs';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const SLUG = 'DeadInternetStudios/100x-engineer-skill';

export const USAGE = `Usage: node scripts/trust-badges.mjs [--check]

Checks the English badges and refreshes the generated translations and artwork.
With --check it changes nothing and prints the files that differ.
Exit 0: English matches and translations match or were updated. Exit 1: English differs or --check found a stale translation.`;

// The line the badges go under, the same line in every copy. A copy without it is a README this script does not know.
export const ANCHOR = '[![ci](';

// SonarCloud names an imported project <owner>_<repository>.
export const SONAR_KEY = SLUG.replace('/', '_');

// The entry of this project on https://www.bestpractices.dev, where the criteria of the passing level are answered.
export const OPENSSF_PROJECT = 17870;

export const ROWS = ['main', 'security'];

// The audits skills.sh published for the `100x` skill. The audit-status workflow reads them (`scripts/audit-status.mjs`), judges them against
// `.github/skills-audit-policy.json` and writes one shields.io endpoint file for each partner to the `badges` branch (`scripts/publish-badges.mjs`).
// A badge here shows that file, so its words and its date are the ones the workflow wrote, and its link is the report of skills.sh.
export const BADGES_RAW = `https://raw.githubusercontent.com/${SLUG}/badges`;
export const REPORTS = `https://www.skills.sh/${SLUG.toLowerCase()}/100x/security`;
export const REPORT_PAGES = { ath: 'agent-trust-hub', socket: 'socket' };
export const AUDITS = Object.entries(REPORT_PAGES).map(([key, page]) => ({
  alt: PARTNERS[key],
  row: 'security',
  markdown: `[![${PARTNERS[key]}](https://img.shields.io/endpoint?url=${encodeURIComponent(`${BADGES_RAW}/${key}.json`)})](${REPORTS}/${page})`,
}));

// Badges that used to be shown and are still recognised, so `withBadges` removes them from every copy instead of leaving them behind.
// Snyk is no longer read by audit-status nor published to the badges branch.
// Baseline Level 1 used to be a badge of its own; the one OpenSSF badge now names both levels it stands for.
export const RETIRED_BADGES = [{ alt: 'Snyk' }, { alt: 'OpenSSF Baseline Level 1' }];

// `alt` is the text a reader and a screen reader get. A line of a copy that starts with `[![<alt>](` is this badge, whatever the rest says.
// `row` says where it goes: `main` is under the ci badge, `security` is the paragraph of its own.
export const BADGES = [
  {
    // One badge for the two levels the project holds on bestpractices.dev, because two pictures said the same thing in two places and pushed
    // the line of badges wide. Earned rather than aspirational: every passing criterion is answered there, and all 24 criteria of Baseline
    // Level 1 are answered on the same project. The picture is drawn by shields.io from the words below, so this file is the only place they
    // can drift: the link is the live record, and the test fails if the words change without this comment.
    alt: 'OpenSSF Best Practices',
    row: 'security',
    markdown: `[![OpenSSF Best Practices](https://img.shields.io/badge/OpenSSF_Best_Practices-Passing_%C2%B7_Baseline_1-brightgreen)](https://www.bestpractices.dev/projects/${OPENSSF_PROJECT})`,
  },
  {
    alt: 'OpenSSF Scorecard',
    row: 'security',
    markdown: `[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/${SLUG}/badge)](https://scorecard.dev/viewer/?uri=github.com/${SLUG})`,
  },
  {
    // The quality gate of SonarCloud's analysis of main, which judges new code. The overall security rating of the project is on the page the badge links to.
    alt: 'SonarCloud quality gate',
    row: 'security',
    markdown: `[![SonarCloud quality gate](https://sonarcloud.io/api/project_badges/measure?project=${SONAR_KEY}&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=${SONAR_KEY})`,
  },
  {
    alt: 'CodeRabbit reviews',
    row: 'security',
    markdown: `[![CodeRabbit reviews](https://img.shields.io/coderabbit/prs/github/${SLUG}?labelColor=171717&color=FF570A&label=CodeRabbit+reviews)](https://coderabbit.ai)`,
  },
  ...AUDITS,
];

export const rowOf = (row, badges = BADGES) => badges.filter((badge) => badge.row === row);

export const COPIES = [
  'README.md',
  ...fs.readdirSync(path.join(ROOT, 'docs', 'i18n')).filter((name) => name.endsWith('.md')).sort().map((name) => path.join('docs', 'i18n', name)),
];

// English has one centered paragraph after the title. Pin the two sources,
// accessible names and report links independently of docs/readme/readme.spec.json.
// A phone gets the large drawings too, because the small tiles are unreadable
// there; the row from 541 to 1099px stays the medium one.
const pkg = JSON.parse(fs.readFileSync(path.join(ROOT, 'package.json'), 'utf8'));
const pin = (alt, href, large, small, fallback) => {
  const desktop = '<source media="(min-width: 1100px)" srcset="' + large + '">';
  const phone = '<source media="(max-width: 540px)" srcset="' + large + '">';
  const mobile = fallback ? '<source media="(min-width: 0px)" srcset="' + small + '">' : '';
  const img = '<img src="' + (fallback || small) + '" alt="' + alt + '">';
  return '<a href="' + href + '" title="' + alt + '"><picture>' + desktop + phone + mobile + img + '</picture></a>';
};
const live = (kind, alt, href) => pin(alt, href, ...['lg', 'sm'].map((row) => 'https://deadinternet.com/badges/100x-engineer-skill/' + kind + '.svg?row=' + row + (row === 'lg' ? '&v=2' : '')));
// The Trendshift award is one picture of its own, kept in the repository so it shows
// the day this project reached the top; the link is the live count on Trendshift.
export const TRENDSHIFT = '<a href="https://trendshift.io/repositories/378317?utm_source=trendshift-badge&amp;utm_medium=badge&amp;utm_campaign=badge-trendshift-378317" target="_blank" rel="noopener noreferrer"><img src="docs/img/badges/trendshift.webp" alt="DeadInternetStudios/100x-engineer-skill | Trendshift" width="250" height="55"/></a>';
export const STUDIO_ROWS = [
  [
    live('build', 'Build status of the main branch', 'https://github.com/DeadInternetStudios/100x-engineer-skill/actions/workflows/ci.yml?query=branch%3Amain'),
    live('sponsor', 'Sponsor 100x on GitHub', 'https://github.com/sponsors/DeadInternetStudios'),
  ],
  [
    pin('release: ' + pkg.version + ' · beta', 'https://github.com/DeadInternetStudios/100x-engineer-skill/releases',
      'https://deadinternet.com/badges/100x-engineer-skill/release.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/release.svg?row=sm', 'docs/img/badges/release.svg'),
    pin('node: ' + pkg.engines.node.replace(/^>=\s*/, '≥ '), 'https://nodejs.org/',
      'https://deadinternet.com/badges/100x-engineer-skill/node.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/node.svg?row=sm', 'docs/img/badges/node.svg'),
    pin('license: ' + pkg.license, 'LICENSE', 'https://deadinternet.com/badges/100x-engineer-skill/license.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/license.svg?row=sm', 'docs/img/badges/license.svg'),
    pin('GitHub stars', 'https://github.com/DeadInternetStudios/100x-engineer-skill',
      'https://deadinternet.com/badges/100x-engineer-skill/stars.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/stars.svg?row=sm'),
  ],
  [
    pin('CodeRabbit reviews', 'https://coderabbit.ai',
      'https://deadinternet.com/badges/100x-engineer-skill/reviews.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/reviews.svg?row=sm'),
    pin('Security audits by Trust Hub and Socket', 'docs/readme/checks.md',
      'https://deadinternet.com/badges/100x-engineer-skill/security.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/security.svg?row=sm'),
    pin('OpenSSF Scorecard', 'https://scorecard.dev/viewer/?uri=github.com/DeadInternetStudios/100x-engineer-skill',
      'https://deadinternet.com/badges/100x-engineer-skill/scorecard.svg?row=lg&v=2', 'https://deadinternet.com/badges/100x-engineer-skill/scorecard.svg?row=sm'),
  ],
];

export const REPORT_LINKS = [
  'https://github.com/DeadInternetStudios/100x-engineer-skill/actions/workflows/ci.yml',
  'https://www.bestpractices.dev/projects/17870',
  'https://sonarcloud.io/summary/new_code?id=DeadInternetStudios_100x-engineer-skill',
  'https://www.skills.sh/deadinternetstudios/100x-engineer-skill/100x/security/agent-trust-hub',
  'https://www.skills.sh/deadinternetstudios/100x-engineer-skill/100x/security/socket',
];

export function studioHolds(text, checks) {
  const title = '<div align="center">\n\n# 100x ENGINEER SKILL\n\n';
  const [cover, rest, extra] = text.split(title);
  if (!rest || extra !== undefined || !/^<!--[^>]+-->\n\n<p align="center">\s*<picture>\s*(?:<source [^>]+>\s*)*<img [^>]+>\s*<\/picture>\s*<\/p>\n\n$/.test(cover)) return false;
  const [top, ...body] = rest.split('\n\n');
  const expected = '<p align="center">' + TRENDSHIFT + '<br>' + STUDIO_ROWS.map((row) => row.join('')).join('<br>') + '</p>';
  if (top.replace(/>\s+</g, '><') !== expected) return false;
  const outside = cover + body.join('\n\n');
  if (/docs\/img\/badges\/|deadinternet\.com\/badges\/|## Project health|upstar\.dev\/badge\/|gitnova\.dev\/badge\//i.test(outside)) return false;
  const old = ['ci', 'Stars', 'GitHub Sponsors', 'Sponsor on GitHub', ...BADGES.concat(RETIRED_BADGES).map(({ alt }) => alt)];
  if (old.some((alt) => outside.includes('![' + alt + '](') || outside.includes('alt="' + alt + '"'))) return false;
  const reports = checks.replace(/<!--[\s\S]*?-->|^(\x60{3}|~~~)[^\n]*\n[\s\S]*?^\1.*$/gm, '');
  const links = [...reports.matchAll(/^\| \[[^\]]+\]\(([^)]+)\) \|/gm)].map((match) => match[1]);
  return links.length === REPORT_LINKS.length && REPORT_LINKS.every((href) => links.includes(href));
}

const isBadge = (line, badge) => line.startsWith(`[![${badge.alt}](`);

// The text with exactly these badges: the `main` ones as the lines right under the ci badge, and the `security` ones as a paragraph of their own
// right after the line of badges that the ci badge starts, which ends at the first blank line. A badge that is somewhere else in the text moves
// there, and the blank line that held the old paragraph goes with it, so running it twice changes nothing. Throws when the text has no ci badge. Pure.
export function withBadges(text, badges = BADGES) {
  const known = [...badges, ...RETIRED_BADGES.filter((retired) => !badges.some((badge) => badge.alt === retired.alt))];
  const kept = [];
  let afterDrop = false;
  for (const line of text.split('\n')) {
    if (known.some((badge) => isBadge(line, badge))) {
      afterDrop = true;
      continue;
    }
    if (afterDrop && line === '' && kept.at(-1) === '') {
      afterDrop = false;
      continue;
    }
    afterDrop = false;
    kept.push(line);
  }
  if (afterDrop && kept.at(-1) === '') kept.pop();
  const at = kept.findIndex((line) => line.startsWith(ANCHOR));
  if (at < 0) throw new Error(`there is no line that starts with ${ANCHOR}, so there is nothing to put the badges under`);
  const main = rowOf('main', badges);
  kept.splice(at + 1, 0, ...main.map((badge) => badge.markdown));
  const security = rowOf('security', badges);
  if (security.length) {
    let end = at + 1 + main.length;
    while (end < kept.length && kept[end] !== '') end += 1;
    kept.splice(end, 0, '', ...security.map((badge) => badge.markdown));
  }
  return kept.join('\n');
}

// Whether the text already has them. Pure.
export const holds = (text, badges = BADGES) => withBadges(text, badges) === text;

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  if (wantsHelp(args)) {
    console.log(USAGE);
  } else {
    const reports = path.join(ROOT, 'docs/readme/checks.md');
    if (!fs.existsSync(reports) || !studioHolds(fs.readFileSync(path.join(ROOT, 'README.md'), 'utf8'), fs.readFileSync(reports, 'utf8'))) {
      console.error('The English studio badges differ. Check docs/readme/readme.spec.json and rebuild the README.');
      process.exitCode = 1;
    }
    if (!process.exitCode) {
      const { build } = await import('./readme-locales.mjs');
      const check = args.includes('--check');
      const changed = build(check);
      if (check && changed.length) {
        console.error(changed.join('\n') + '\nRun node scripts/readme-locales.mjs');
        process.exitCode = 1;
      } else if (!check) console.log(changed.length + ' translation files refreshed');
    }
  }
}
