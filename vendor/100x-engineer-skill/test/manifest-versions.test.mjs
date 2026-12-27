import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { ROOT } from './helpers.mjs';

const read = (rel) => JSON.parse(fs.readFileSync(path.join(ROOT, rel), 'utf8'));
const { version } = read('package.json');

// The manifests that npm run plugin does not write. The one in plugins/100x is made from package.json and is checked by the plugin test.
// A release changes these by hand, and 0.1.4 and 0.1.5 each had seven of them to change. Nothing else said that one was missed.
const manifests = fs.readdirSync(ROOT, { withFileTypes: true })
  .filter((entry) => (entry.isDirectory() && /^\.[\w-]*plugin$/.test(entry.name)) || entry.name === 'plugin.json')
  .flatMap((entry) => (entry.isDirectory() ? [path.join(entry.name, 'plugin.json')] : [entry.name]))
  .filter((rel) => fs.existsSync(path.join(ROOT, rel)))
  .sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));

test('every plugin manifest that a release changes by hand names the version of package.json', () => {
  assert.ok(manifests.length >= 6, `the manifests are found: ${manifests.join(', ')}`);
  for (const rel of manifests) assert.equal(read(rel).version, version, `${rel} says the version of package.json`);
  const market = read('.claude-plugin/marketplace.json');
  assert.ok(market.plugins.length >= 1, 'the marketplace lists the plugin');
  for (const plugin of market.plugins) assert.equal(plugin.version, version, `the marketplace lists ${plugin.name} at the version of package.json`);
});

// claude.ai installs each plugin the marketplace lists, and refuses one with a top-level bin/, hooks/, commands/ or agents/ ("1 plugin failed validation",
// issue 101). `claude plugin validate` only warns about bin/, so this test is the check. The entry name is the install id and the prefix of every call, so it
// must equal the name in the plugin's own manifest.
test('every marketplace entry points at a plugin folder that claude.ai can install, under its own name', () => {
  for (const entry of read('.claude-plugin/marketplace.json').plugins) {
    const dir = path.join(ROOT, entry.source);
    assert.notEqual(path.resolve(dir), path.resolve(ROOT), `${entry.name} is a folder of its own, not the repository root with the CLI in bin/`);
    const manifest = path.join(dir, '.claude-plugin', 'plugin.json');
    assert.ok(fs.existsSync(manifest), `${entry.source} holds .claude-plugin/plugin.json`);
    assert.equal(JSON.parse(fs.readFileSync(manifest, 'utf8')).name, entry.name, `the marketplace lists ${entry.source} under the name in its manifest`);
    for (const folder of ['bin', 'hooks', 'commands', 'agents']) {
      assert.ok(!fs.existsSync(path.join(dir, folder)), `${entry.source} has no ${folder}/, which claude.ai refuses`);
    }
  }
});
