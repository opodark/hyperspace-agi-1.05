import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { listFiles, PLUGIN_DIR } from '../lib/claude-plugin.mjs';
import { PINS } from '../lib/pins.mjs';
import { ROOT } from './helpers.mjs';

const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const { version } = JSON.parse(read('package.json'));
const FILE = `100x-engineer-skill-${version}.tgz`;
const URL = `https://github.com/DeadInternetStudios/100x-engineer-skill/releases/download/v${version}/${FILE}`;
const PLUGIN_README = `${PLUGIN_DIR}/README.md`;
const INSTALL_PAGE = 'docs/install.md';
const SHA256 = /\b[0-9a-f]{64}\b/g;
const checksums = (rel) => [...new Set(read(rel).match(SHA256) ?? [])];

// The plugin README is inside the plugin folder the directory scans, so it holds no download command, no npm install and no checksum of its own.
// It points to the install page, which carries the pinned release and the check.
test('the install step in the plugin README points to the install page and carries no download or checksum of its own', () => {
  const readme = read(PLUGIN_README);
  assert.ok(readme.includes('docs/install.md#install-a-pinned-release'), 'the README links to the page with the pinned release');
  assert.deepEqual(readme.match(SHA256) ?? [], [], 'the plugin README holds no 64-hex string');
  assert.ok(!readme.includes(URL), 'the plugin README names no release download');
  assert.doesNotMatch(readme, /\bcurl\b|\bnpm (install|i|add) -g|releases\/download/, 'no download or global install in the plugin README');
  assert.match(read(INSTALL_PAGE), /^### Install a pinned release$/m, 'and that link lands on a heading');
});

test('the install page carries one checksum, in the shape of SHA-256', () => {
  const page = checksums(INSTALL_PAGE);
  assert.equal(page.length, 1, 'the install page holds one checksum');
  assert.equal(read(INSTALL_PAGE).split(page[0]).length - 1, 3, 'the page lists it once, then uses it in the shell command and in the PowerShell command');
});

// The root README is inside the release file, so it cannot carry that file's checksum. A copy of the commands without it would run without the check, which a reader
// who pastes the whole block cannot tell apart from the real thing. So the README holds no command that fetches or installs the tool, and links to the one that does.
test('the root README holds no command that downloads or installs the tool, and links to the install page that does the check', () => {
  const readme = read('README.md');
  assert.deepEqual(readme.match(SHA256) ?? [], [], 'no 64-hex string in the packed README');
  assert.doesNotMatch(readme, /\bcurl\b|npm (install|i|add) -g|releases\/download/, 'no download or global install in the README');
  assert.ok(readme.includes('docs/install.md#install-a-pinned-release'), 'it links to the page that has the checksum');
  assert.match(read(INSTALL_PAGE), /^### Install a pinned release$/m, 'and that link lands on a heading');
});

test('no translated README installs the tool from the main branch, and each links to the install page that checks the release', () => {
  const dir = path.join(ROOT, 'docs', 'i18n');
  const names = fs.readdirSync(dir).filter((name) => /^README\.[a-z-]+\.md$/.test(name));
  assert.ok(names.length >= 19, 'the translations are there');
  for (const name of names) {
    const text = read(`docs/i18n/${name}`);
    assert.doesNotMatch(text, /npm (install|i|add) [^\n]*github:/, `docs/i18n/${name} installs from a branch`);
    assert.ok(text.includes('../install.md#install-a-pinned-release'), `docs/i18n/${name} links to the page that has the checksum`);
  }
});

// A translation that names one app fewer than the English README sends a reader down a path the English page already dropped, and the one
// step that was missing there for three releases was the `--also opencode` line, so both are pinned here rather than left to review.
test('every translated README names the same apps as the English one and carries the OpenCode step', () => {
  const APPS = ['Claude', 'Cursor', 'Codex', 'Pi', 'OpenCode', 'Grok'];
  const dir = path.join(ROOT, 'docs', 'i18n');
  const english = read('README.md');
  for (const app of APPS) assert.ok(english.includes(app), `the English README names ${app}`);
  assert.ok(english.includes('`100x install --also opencode`'), 'the English README carries the OpenCode step');
  for (const name of fs.readdirSync(dir).filter((entry) => /^README\.[a-z-]+\.md$/.test(entry))) {
    const text = read(`docs/i18n/${name}`);
    for (const app of APPS) assert.ok(text.includes(app), `docs/i18n/${name} names ${app}, as the English README does`);
    assert.ok(text.includes('`100x install --also opencode`'), `docs/i18n/${name} carries the OpenCode step`);
  }
});

test('the install page does not go on to install when the checksum or npm fails', () => {
  const page = read(INSTALL_PAGE);
  const bash = page.split('\n').filter((line) => line.includes(FILE) || line.startsWith('100x install'));
  const chain = bash.slice(0, 4);
  assert.deepEqual(chain.map((line) => line.trimEnd().endsWith('&&') || line === '100x install'), [true, true, true, true], 'every shell line stops the chain when it fails');
  const powershell = page.split('\n').find((line) => line.startsWith('if ((Get-FileHash'));
  assert.ok(powershell?.includes('if ($LASTEXITCODE -eq 0) { 100x install }'), 'PowerShell runs 100x install only after npm exits 0');
  assert.ok(page.includes('`--ignore-scripts`'), 'the page says the pinned installs run no package script');
});

test('no step in the plugin folder or the install docs installs code from a branch, a bare name or a latest tag', () => {
  const under = (dir) => listFiles(path.join(ROOT, dir)).map((rel) => `${dir}/${rel}`);
  const files = [...under(PLUGIN_DIR), ...under('skills'), 'README.md', INSTALL_PAGE];
  for (const rel of files.filter((file) => file.endsWith('.md'))) {
    const text = read(rel);
    assert.doesNotMatch(text, /npm (install|i|add) [^\n]*github:/, `${rel} installs from a branch`);
    assert.doesNotMatch(text, /@latest\b/, `${rel} installs a latest tag`);
    assert.doesNotMatch(text, /\|\s*(ba)?sh\b/, `${rel} pipes a download into a shell`);
    if (rel.startsWith(PLUGIN_DIR)) assert.doesNotMatch(text, /\bnpx\s/, `${rel} runs a package that is not pinned`);
  }
});

test('the docs name the same versions of Playwright and the Cursor SDK that the tool pins', () => {
  for (const rel of [PLUGIN_README, INSTALL_PAGE]) {
    const text = read(rel);
    assert.ok(text.includes(`Playwright ${PINS.playwright.version}`), `${rel} names Playwright ${PINS.playwright.version}`);
    assert.ok(text.includes(`@cursor/sdk\` ${PINS['@cursor/sdk'].version}`), `${rel} names @cursor/sdk ${PINS['@cursor/sdk'].version}`);
  }
});
