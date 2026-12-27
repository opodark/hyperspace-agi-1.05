// Render translations from the English build. Only human-readable lines have
// locale entries. Links, source code, terminal output and picture layout stay
// in the English template. No network, fonts or third-party packages needed.
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const english = read('README.md');
const slug = s => s.replace(/^#+ /, '').trim().toLowerCase().replace(/[^\p{L}\p{M}\p{N}\s_-]/gu, '').replace(/\s/g, '-');
const xml = s => s.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
const codes = [...english.matchAll(/href="docs\/i18n\/README\.([a-z]{2})\.md"/g)].map(m => m[1]);
const keys = [
  'tagline', 'problem', 'answer', 'origin', 'nav',
  'cookHead', 'cookLine', 'cookWhy', 'cookJudge', 'cookDone',
  'jobHead', 'jobLine', 'jobTable', 'jobFix', 'jobFeature', 'jobApp', 'receiptHead', 'receiptReal', 'receiptRules',
  'versusHead', 'versusTable', 'versusType', 'versusShow', 'versusCheck', 'versusStop', 'versusKeep', 'built', 'dollarflow', 'homeAlt',
  'chartAlt', 'otherProjects', 'productHead', 'gold', 'phantom', 'options', 'skynet', 'boneworks',
  'start', 'startSetup', 'startRun', 'firstTask', 'example', 'firstCook', 'syntax', 'runtime', 'sponsorAlt', 'workflow',
  'report', 'reportAlt', 'ledger', 'verification', 'invariants', 'bill', 'model',
  'why', 'fiction', 'brief', 'split', 'review', 'chart', 'previous', 'memory',
  'evidence', 'sample', 'cost', 'quota', 'normalCost', 'lite', 'files', 'permissions', 'providers', 'install',
  'requirements', 'getTool', 'chooseApp', 'pin', 'checksum', 'skillsSite', 'updates', 'setup',
  'plan', 'job', 'repeatExample', 'invoke', 'clone', 'cli', 'uninstall', 'agents',
  'harnesses', 'shared', 'private', 'cloud', 'appTable', 'modes', 'chooseMode', 'modeHead',
  'run', 'cook', 'mockup', 'overnight', 'wrapup', 'solo', 'judge', 'grind', 'status',
  'continue', 'showReport', 'adhd', 'setupMode', 'bakeoff', 'phrases', 'numbers', 'phraseHead',
  'versions', 'hours', 'rounds', 'agentsMax', 'parsed', 'clock',
  'missed', 'fraction', 'results', 'experiment', 'reproduce', 'original', 'copy', 'faq', 'whyCook', 'resume',
  'oneModel', 'proof', 'settings', 'docs', 'docsHead', 'installDoc', 'harnessDoc', 'usageDoc',
  'verifyDoc', 'pipelineDoc', 'plansDoc', 'settingsDoc', 'cliDoc', 'examplesDoc', 'contributeDoc', 'designDoc',
  'securityDoc', 'contribute', 'issues', 'sponsors', 'funding', 'costs', 'inference', 'testing',
  'ci', 'maintenance', 'offer', 'banner', 'contact', 'email', 'thanks', 'credits',
  'license',
];
const artKeys = 'headline credit plan planNote build buildNote review reviewNote report reportNote asked askedApp askedWho needed slot slotNote signal signalNote privacy privacyNote password passwordNote phone phoneNote fresh freshNote receipt fail pass before fix after norules unseen unseenNote failing failingNote changed changedNote star'.split(' ');
const source = {};
const byLine = new Map();
let fence = false;
const lines = english.split('\n');
for (const [i, line] of lines.entries()) {
  if (line.startsWith('\x60\x60\x60')) { fence = !fence; continue; }
  if (!line || (fence && !line.startsWith('/100x ')) || /^# |^\|---/.test(line)) continue;
  let value = line;
  if (line.trimStart().startsWith('<')) {
    if (line.startsWith('<summary>')) value = line.slice(9, line.indexOf('<br>'));
    else if (/src="(?:docs\/readme\/pictures\/|docs\/img\/banners\/)/.test(line)) value = line.match(/alt="([^"]+)"/)[1];
    else continue;
  }
  const key = keys[byLine.size];
  assert.ok(key, 'New text in README.md requires a translation key');
  source[key] = value;
  byLine.set(i, key);
}
assert.equal(byLine.size, keys.length, 'English template changed, review the translation keys');
const artFiles = [...new Set([...english.matchAll(/(?:srcset|src)="docs\/img\/readme\/([\w.-]+\.svg)"/g)].map(m => m[1]))];
const templates = new Map(artFiles.map(file => [file, read('docs/img/readme/' + file)]));
const descriptions = [...templates.values()].map(svg => svg.match(/<desc id="d">([^<]+)<\/desc>/)[1]);
export const revision = createHash('sha256').update(JSON.stringify([source, descriptions])).digest('hex');
const tokens = s => (s.match(/\x60[^\x60]+\x60|\]\([^)]+\)/g) || []).sort((a,b) => a.localeCompare(b, 'en'));

function validate(code, locale) {
  assert.equal(locale.source, revision, code + ' is stale. Review node scripts/readme-locales.mjs --source');
  assert.deepEqual(new Set(Object.keys(locale.text)), new Set(keys), code + ' translation keys');
  for (const [key, en] of Object.entries(source)) {
    const value = locale.text[key];
    assert.ok(typeof value === 'string' && value.trim() && !/[\r\n]/.test(value), code + ' ' + key);
    assert.deepEqual(tokens(value), tokens(en), code + ' changed links or code in ' + key);
    assert.equal(value.match(/^#+ |^- |^\| |^\/100x /)?.[0], en.match(/^#+ |^- |^\| |^\/100x /)?.[0], code + ' layout ' + key);
    if (en.startsWith('| ')) assert.equal(value.split('|').length, en.split('|').length, code + ' table ' + key);
  }
  assert.equal(locale.text.example, locale.text.repeatExample);
  for (const name of artKeys) {
    const value = locale.artwork[name];
    assert.ok(typeof value === 'string' && value.trim() && !/[\r\n]/.test(value) && !/[.。।]$/u.test(value.trimEnd()), code + ' artwork ' + name);
  }
  for (const key of ['build','sponsor','release','license','stars','security','reviews']) assert.ok(locale.badges[key]?.trim(), code + ' ' + key);
  assert.ok(locale.artwork.credit.includes('18') && locale.artwork.credit.includes('Cursor/SpaceXSI'));
  assert.ok(['SAVE10', '$49.00', '$53.90'].every(s => locale.artwork.before.includes(s)) && ['SAVE10', '$44.10'].every(s => locale.artwork.after.includes(s)));
}

const needs = ['slot', 'signal', 'privacy', 'password', 'phone', 'fresh'];
const refusals = ['unseen', 'failing', 'changed'];

function altText({ artwork: a, mask }) {
  return {
    '100x': ['100x Engineer Skill', a.headline, a.credit, mask].join(' · '),
    cook: ['plan','build','review','report'].map(k => a[k] + ' — ' + a[k+'Note']).join(' · '),
    asked: [a.asked, a.askedApp, a.askedWho].join(' · '),
    needed: [a.needed, ...needs.map(k => a[k] + ' — ' + a[k+'Note'])].join(' · '),
    receipt: [a.receipt, a.before, 'the output lacks "$44.10"', a.fix + ' · src/cart.mjs', a.after].join(' · '),
    norules: [a.norules, ...refusals.map(k => a[k] + ' — ' + a[k+'Note'])].join(' · '),
    star: a.star,
  };
}

// A slot carries the matching English text, a locale key and the width
// available in the original drawing. Keep logos, code and counters intact.
function slots(file) {
  const small = file.includes('.sm.');
  switch (file.split('.')[0]) {
    case '100x': return [
      ['One sentence in, finished product out','headline',small ? 566 : 350],
      ['18 months of R&amp;D at Cursor/SpaceXSI','credit',small ? 566 : 345],
    ];
    case 'cook': return ['List','What a finished app needs','Build','All of it, not a demo','Break','A fresh judge attacks it','Repeat','Until a judge says ship']
      .map((label, i) => [label, artKeys[i+2], small ? 248 : 176]);
    case 'asked': return [
      ['What you typed','asked',348], ['A booking app','askedApp',304], ['For my barbershop','askedWho',304],
    ];
    case 'needed': return [
      ['What it also has to handle','needed',348],
      ['Two people, one slot','slot',304], ['Only one of them gets it','slotNote',304],
      ['A dropped signal','signal',304], ['Nothing they typed is lost','signalNote',304],
      ['Someone else’s bookings','privacy',304], ['Nobody can read or change them','privacyNote',304],
      ['A forgotten password','password',304], ['There’s a way back in','passwordNote',304],
      ['A new customer on a phone','phone',304], ['It’s clear what to do first','phoneNote',304],
      ['A fresh copy of the code','fresh',304], ['The README gets it running','freshNote',304],
    ];
    case 'receipt': return [
      ['A backwards coupon','receipt',232], ['Failing','fail',57], ['Passing','pass',57],
      ['SAVE10 took a $49.00 cart to $53.90','before',284], ['Fix · src/cart.mjs','fix',304],
      ['SAVE10 takes the same cart to $44.10','after',284],
    ].filter(([, key]) => key !== 'fail' || !file.includes('.still.'));
    case 'norules': return [
      ['You get no receipt if','norules',348],
      ['The bug was never shown','unseen',304], ['A fix for a bug nobody saw proves nothing','unseenNote',304],
      ['Something still fails','failing',304], ['One failing check is enough','failingNote',304],
      ['The code changed since','changed',304], ['It has to be tried again','changedNote',304],
    ];
    case 'star': return [['<tspan fill="#72C9FF">Star</tspan> this repo to find it again','star',278]];
    default: throw new Error('Untranslated artwork ' + file);
  }
}

function picture(file, svg, code, a, desc) {
  const remaining = new Map(slots(file).map(([label,key,width]) => [label,{key,width}]));
  const name = file.split('.')[0];
  const title = { '100x': '100x Engineer Skill', cook: a.plan + ' → ' + a.report, asked: a.asked, needed: a.needed, receipt: a.receipt, norules: a.norules, star: a.star }[name];
  // Use native script shaping. Embedded Latin subsets would leave a fallback
  // font in the middle of a word and repeat font files on every localized card.
  if (name === 'star') {
    // The English icon is centered with a shorter caption. Reserve a
    // separate column for the translated caption, including the halo.
    svg = svg.replaceAll('translate(99 32)', 'translate(54 32)').replaceAll('cx="99" cy="32"', 'cx="54" cy="32"');
  }
  const rendered = svg.replace('<svg ', '<svg xml:lang="' + code + '" ')
    .replace(/@font-face\{[^}]+\}/g, '')
    .replace(/font-family:"F\d",/g, 'font-family:')
    .replace(/<title id="t">.*?<\/title>/, () => '<title id="t">' + xml(title) + '</title>')
    .replace(/<desc id="d">.*?<\/desc>/, () => '<desc id="d">' + xml(desc) + '</desc>')
    .replace(/<text ([^>]+)>(.*?)<\/text>/g, (original, attrs, label) => {
      if (!remaining.has(label)) return original;
      const {key, width} = remaining.get(label);
      remaining.delete(label);
      const text = a[key] + (key === 'fix' ? ' · src/cart.mjs' : '');
      const middle = key === 'star' || attrs.includes('text-anchor="middle"');
      const rtl = code === 'ar';
      let x = Number(attrs.match(/\bx="([^"]+)"/)[1]);
      if (key === 'star') x = 228;
      if (rtl && !middle) x += width;
      const anchor = middle ? 'middle' : 'start';
      const size = Number(attrs.match(/font-size="([^"]+)"/)[1]);
      const advance = [...text].reduce((w, ch) => w + (/\p{M}/u.test(ch) ? 0 : /[\p{Script=Han}\p{Script=Hangul}\p{Script=Hiragana}\p{Script=Katakana}]/u.test(ch) ? 1 : ch === ' ' ? 0.3 : 0.59), 0);
      const fit = advance * size > width * 0.93 ? ' textLength="' + width + '" lengthAdjust="spacingAndGlyphs"' : '';
      const style = attrs.replace(/(?:^| )(?:x|textLength|lengthAdjust|text-anchor|letter-spacing)="[^"]*"/g, '').trim();
      return '<text ' + style + ' x="' + x + '" text-anchor="' + anchor + '" direction="' + (rtl ? 'rtl' : 'ltr') + '" style="font-family:system-ui,sans-serif"' + fit + '>' + xml(text) + '</text>';
    });
  assert.equal(remaining.size, 0, file + ' text slots changed');
  return rendered;
}

function relative(target, headings) {
  if (target.startsWith('#')) {
    assert.ok(headings.has(target), 'unknown anchor ' + target);
    return headings.get(target);
  }
  if (/^(https?:|mailto:)/.test(target)) return target;
  const rel = path.posix.relative('docs/i18n', target);
  return rel + (target.endsWith('/') && !rel.endsWith('/') ? '/' : '');
}

function languageBar(line, code) {
  return line.replace('<b>English</b>', '<a href="../../README.md">English</a>')
    .replace(/<a href="docs\/i18n\/README\.([a-z]{2})\.md">([^<]+)<\/a>/g, (_, lang, label) =>
      lang === code ? '<b>' + label + '</b>' : '<a href="README.' + lang + '.md">' + label + '</a>');
}

function page(code, { text, badges }, descriptions) {
  const headings = new Map(keys.filter(k => source[k].startsWith('## ')).map(k => ['#' + slug(source[k]), '#' + slug(text[k])]));
  return lines.map((line, i) => {
    const key = byLine.get(i);
    if (line.startsWith('<sub>')) return languageBar(line, code);
    if (line.startsWith('<summary>')) return '<summary>' + xml(text[key]) + '<br>&nbsp;</summary>';
    if (key && !key.endsWith('Alt')) return text[key].replace(/\]\(([^)]+)\)/g, (_, url) => '](' + relative(url,headings) + ')');
    if (!line.trimStart().startsWith('<')) return line;
    const art = line.match(/src="docs\/img\/readme\/(\w+)\./)?.[1];
    const kind = line.match(/deadinternet\.com\/badges\/100x-engineer-skill\/([a-z]+)\.svg/)?.[1];
    return line
      .replace(/(alt|title)="([^"]*)"/g, (_, attr, value) => {
        let local = text[key] ?? descriptions[art] ?? value;
        if (kind === 'release' || kind === 'license') local = value.replace(/^[^:]+/, () => badges[kind]);
        else if (badges[kind]) local = badges[kind];
        return attr + '="' + xml(local) + '"';
      })
      .replace(/(href|src|srcset)="([^"]+)"/g, (_, attr, url) => {
        const to = url.replace('docs/img/readme/', 'docs/img/readme/' + code + '/').replace('banners/sponsors.png','banners/' + code + '/sponsors.png');
        return attr + '="' + relative(to,headings) + '"';
      });
  }).join('\n');
}

export function outputs(code, locale) {
  assert.ok(codes.includes(code));
  validate(code, locale);
  const alt = altText(locale);
  const results = new Map([['docs/i18n/README.' + code + '.md', page(code, locale, alt)]]);
  for (const [name,svg] of templates) {
    const content = picture(name, svg, code, locale.artwork, alt[name.split('.')[0]]);
    results.set('docs/img/readme/' + code + '/' + name, content);
  }
  return results;
}

export function build(check) {
  const changed = [];
  for (const code of codes) {
    const locale = JSON.parse(read('docs/readme/locales/' + code + '.json'));
    for (const [file, content] of outputs(code, locale)) {
      const dest = path.join(root, file);
      if (fs.existsSync(dest) && read(file) === content) continue;
      changed.push(file);
      if (!check) {
        fs.mkdirSync(path.dirname(dest), {recursive: true});
        fs.writeFileSync(dest, content);
      }
    }
    // A card the English page no longer shows leaves its translated copies behind.
    const folder = 'docs/img/readme/' + code;
    for (const name of fs.readdirSync(path.join(root, folder)).filter(name => name.endsWith('.svg') && !templates.has(name))) {
      changed.push(folder + '/' + name);
      if (!check) fs.rmSync(path.join(root, folder, name));
    }
  }
  return changed;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.includes('--source')) {
    // The words on the cards, by the key they have under "artwork" in a locale file.
    const artwork = Object.fromEntries([...templates.keys()].flatMap(file => slots(file).map(([label, key]) => [key, label.split(/<[^>]+>/).join('').replaceAll('&amp;', '&').replace(' · src/cart.mjs', '')])));
    console.log(JSON.stringify({source:revision, text:source, artwork, descriptions}, null, 2));
  } else {
    const check = process.argv.includes('--check');
    const changed = build(check);
    console.log(codes.length + ' languages, ' + changed.length + (check ? ' stale files' : ' files updated'));
    if (check && changed.length) {
      console.error(changed.join('\n'));
      process.exitCode = 1;
    }
  }
}
