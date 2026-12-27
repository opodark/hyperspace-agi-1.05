import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { build, outputs } from '../scripts/readme-locales.mjs';
import { ROOT } from './helpers.mjs';

const read = file => fs.readFileSync(path.join(ROOT, file), 'utf8');
const english = read('README.md');
const langs = [...english.matchAll(/href="docs\/i18n\/README\.([a-z]{2})\.md"/g)].map(m => m[1]);

test('the 19 translated READMEs and all their images match the reviewed sources', () => {
  assert.equal(new Set(langs).size, 19);
  assert.deepEqual(build(true), []);
});

test('each translation retains the example, release instructions, results and every mode', () => {
  const commands = text => [...text.matchAll(/^\| (`\/100x[\w-]*`) \|/gm)].map(m => m[1]);
  const literal = text => [...text.matchAll(/^```\w+\n([\s\S]*?)\n```/gm)].map(m => m[1]).filter(s => !s.startsWith('/100x '));
  for (const code of langs) {
    const file = 'docs/i18n/README.' + code + '.md';
    const md = read(file);
    assert.deepEqual(commands(md), commands(english), file);
    assert.deepEqual(literal(md), literal(english), file);
    for (const claim of ['pstack', 'dollarflow-home.webp', 'dollarflow-valuation.webp', '18', 'Cursor/SpaceXSI', '77', '95', '$53.90', '$44.10', 'SHA-256', '72', '23']) {
      assert.ok(md.includes(claim), file + ': ' + claim);
    }
    const local = new Set([...md.matchAll(/(?:srcset="|src="|\]\()(\.\.\/[^"\s)]+\.(?:png|svg|jpe?g|webp))(?=[")])/gi)].map(m => m[1]));
    const pictures = [...local].filter(name => name.startsWith('../img/readme/' + code + '/'));
    assert.equal(pictures.length, 14, file);
    let bytes = Buffer.byteLength(md);
    for (const name of local) bytes += fs.statSync(path.join(ROOT, 'docs/i18n', name)).size;
    assert.ok(bytes <= 600 * 1024, file + ' weighs ' + bytes + ' bytes');
    for (const name of pictures) {
      const svg = read('docs/i18n/' + name);
      assert.ok(svg.includes('xml:lang="' + code + '"'), name);
      if (name.endsWith("/star.svg")) {
        assert.match(svg, /<circle cx="54" cy="32" r="25"/);
        assert.match(svg, /transform="translate\(54 32\)"/);
        assert.match(svg, /x="228" text-anchor="middle"/);
      }
      assert.doesNotMatch(svg, /Formal verification for coding agents|What you typed|You get no receipt if|What a finished app needs|Star this repo to find it again/);
    }
  }
});

test('a stale translation, replaced command or altered link fails before writing', () => {
  const original = JSON.parse(read('docs/readme/locales/es.json'));
  assert.throws(() => outputs('es', { ...original, source: 'old' }), /stale/);
  for (const [key, token] of [['pin','100x install'], ['nav','#install']]) {
    const text = { ...original.text, [key]: original.text[key].replace(token, 'wrong') };
    assert.throws(() => outputs('es', { ...original, text }), /changed links or code/);
  }
});
