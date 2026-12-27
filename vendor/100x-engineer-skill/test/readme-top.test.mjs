import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { ROOT } from './helpers.mjs';

const read = (file) => fs.readFileSync(path.join(ROOT, file), 'utf8');
const FILES = ['README.md', ...fs.readdirSync(path.join(ROOT, 'docs/i18n')).filter((name) => /^README\.[a-z]{2}\.md$/.test(name)).sort().map((name) => `docs/i18n/${name}`)];

test('the title is written with a plain x, in the README and in each translation', () => {
  assert.equal(FILES.length, 20, 'the README and the 19 translations');
  for (const file of FILES) {
    const text = read(file);
    assert.equal(text.split('\n').find((line) => line.startsWith('# ')), '# 100x ENGINEER SKILL', `${file}: the title`);
    assert.ok(!/100\s*×/.test(text), `${file} writes 100x with the multiplication sign`);
  }
});

test('every language shows the build and sponsor buttons over two rows of tiles and drops historical awards', () => {
  for (const file of FILES) {
    const text = read(file);
    assert.doesNotMatch(text, /upstar|gitnova|img\.shields\.io/i);
    const top = text.split('# 100x ENGINEER SKILL\n\n')[1].split('\n\n')[0];
    const [award, ...tiles] = top.split('<br>');
    assert.match(award, /trendshift\.io\/repositories\/378317[^"]*"[^>]*rel="noopener noreferrer"/, `${file}: the award links to Trendshift`);
    assert.match(award, /<img src="[^"]*trendshift\.webp" alt="DeadInternetStudios\/100x-engineer-skill \| Trendshift" width="250" height="55"\s*\/?>/, `${file}: the award is the attached picture`);
    const rows = tiles.map(row => [...new Set([...row.matchAll(/\/([a-z]+)\.svg\?row=lg/g)].map(m => m[1]))]);
    assert.deepEqual(rows, [['build','sponsor'],['release','node','license','stars'],['reviews','security','scorecard']], file);
    assert.equal((text.match(/deadinternet\.com\/badges\//g) || []).length, 27, file);
    assert.equal((top.match(/<source media="\(max-width: 540px\)" srcset="[^"]+row=lg&v=2"/g) || []).length, 9, `${file}: every badge is large on a phone`);
    assert.doesNotMatch(top, /row=xs/, `${file}: no tiny phone badge`);
    assert.match(top, /Trust Hub.*Socket|Socket.*Trust Hub/);
  }
});

test('the claims about token use and monthly PRs are not in the README, nor in any translation', () => {
  for (const file of FILES) {
    const text = read(file);
    assert.ok(!text.includes('tokens-30-days'), `${file}: the token picture is gone`);
    assert.ok(!/136B|\$250k/.test(text), `${file}: the token line is gone`);
    const tagline = text.split('\n').find((line) => line.startsWith('*100x'));
    assert.ok(tagline, `${file} has a tagline`);
    assert.ok(!tagline.includes('<br>') && !/1[ ,.]?000|2\s?%/.test(tagline), `${file}: the tagline says what 100x is and makes no claim about PRs a month or a rollback rate`);
  }
  assert.ok(!fs.existsSync(path.join(ROOT, 'docs', 'img', 'proof', 'tokens-30-days.jpg')), 'the picture is deleted');
});

test('the README and each translation open with the argument, with no dictionary entry for "100x engineer" in front of it', () => {
  for (const file of FILES) {
    const text = read(file);
    assert.ok(!/hən-drəd|hundred ordinary engineers/.test(text), `${file}: the dictionary entry is gone`);
    const after = text.slice(text.indexOf('</div>'));
    assert.ok(!/^> /m.test(after.slice(0, 800)), `${file}: no block quote between the top block and the first paragraph`);
  }
});
