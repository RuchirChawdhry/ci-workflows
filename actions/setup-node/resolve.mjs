import { existsSync, readFileSync, appendFileSync } from 'node:fs';
import { createHash } from 'node:crypto';

const lockfiles = [
  ['npm', existsSync('npm-shrinkwrap.json') ? 'npm-shrinkwrap.json' : 'package-lock.json'],
  ['pnpm', 'pnpm-lock.yaml'],
  ['yarn', 'yarn.lock'],
].filter(([, file]) => existsSync(file));
if (lockfiles.length !== 1) throw new Error('Exactly one npm, pnpm or Yarn lockfile is required');
const [manager, lock] = lockfiles[0];
const requested = process.env.REQUESTED_MANAGER || 'auto';
if (requested !== 'auto' && requested !== manager) throw new Error('Requested package manager conflicts with lockfile');
const pkg = readFileSync('package.json');
const declared = JSON.parse(pkg).packageManager || '';
if (declared && !declared.startsWith(manager + '@')) throw new Error('packageManager conflicts with lockfile');
if (manager !== 'npm' && !new RegExp('^' + manager + '@[0-9]+\\.[0-9]+\\.[0-9]+([+-][0-9A-Za-z.+-]+)?$').test(declared)) {
  throw new Error('pnpm/Yarn projects must pin an exact packageManager version');
}
if (process.argv.includes('--manager')) {
  console.log(manager);
} else {
  const digest = createHash('sha256').update(pkg).update('\0').update(readFileSync(lock)).digest('hex');
  appendFileSync(process.env.GITHUB_OUTPUT, 'manager=' + manager + '\nlock-digest=' + digest + '\n');
}
