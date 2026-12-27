import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { companionScript } from './companions.mjs';

export const PROSE_TARGETS = ['skills', 'docs', 'README.md', 'NOTICE.md', 'docs/upstream.md'];
export const PROSE_LIMIT = 8;

export const unslopTextTool = () => companionScript('unslop-text');

export function proseLint(root) {
  const tool = unslopTextTool();
  if (!fs.existsSync(tool)) return { ran: false, ok: true, output: `prose lint skipped. unslop-text was not found at ${tool}` };
  // Translated READMEs are not English prose and used to live outside docs/, so the prose linter never read them. Exclude them now that they are under docs/.
  const targets = [...new Set(PROSE_TARGETS.flatMap((name) => {
    const target = path.join(root, name);
    if (!fs.existsSync(target)) return [];
    if (name === 'docs') return fs.readdirSync(target).filter((entry) => entry !== 'i18n').map((entry) => path.join(target, entry));
    return [target];
  }))];
  const result = spawnSync(process.execPath, [tool, 'lint', ...targets, '--profile', 'docs', '--fail-above', String(PROSE_LIMIT)], { encoding: 'utf8', timeout: 120000 });
  return { ran: true, ok: result.status === 0, output: `${result.stdout ?? ''}${result.stderr ?? ''}`.trim() };
}
