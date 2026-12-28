import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const backend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const manifestName = 'guides/wstg-manifest.json';
const sha256 = content => createHash('sha256').update(content).digest('hex');

async function inventory(root) {
  const index = JSON.parse(await fs.readFile(path.join(root, 'guides/wstg/index.json'), 'utf8'));
  const checklist = JSON.parse(await fs.readFile(path.join(root, 'wstg_checklist.json'), 'utf8'));
  const indexed = index.categories.flatMap(category => category.tests.map(test => test.id)).sort();
  const listed = Object.entries(checklist).filter(([phase]) => phase.startsWith('WSTG - '))
    .flatMap(([, tests]) => tests.map(test => test.id)).sort();
  if (JSON.stringify(indexed) !== JSON.stringify(listed) || new Set(indexed).size !== indexed.length) {
    throw new Error('WSTG index and checklist disagree');
  }
  const names = ['wstg_checklist.json', 'guides/wstg/index.json',
    ...index.categories.map(category => `guides/wstg/categories/${category.key}.md`),
    ...indexed.map(id => `guides/wstg/tests/${id}.md`)].sort();
  const files = {};
  for (const name of names) {
    if (!/^[\w/.-]+$/.test(name) || name.includes('..')) throw new Error('Unsafe guide filename');
    const content = await fs.readFile(path.join(root, name));
    files[name] = { size: content.length, sha256: sha256(content) };
  }
  return files;
}

export async function updateManifest(revision, root = backend) {
  if (!/^[a-f0-9]{40}$/.test(revision)) throw new Error('Use an exact source revision');
  const manifest = { version: 1, source: 'https://github.com/OWASP/wstg', source_revision: revision,
    files: await inventory(root) };
  await fs.writeFile(path.join(root, manifestName), JSON.stringify(manifest, null, 2) + '\n');
}

export async function verifyGuides(root = backend) {
  const manifest = JSON.parse(await fs.readFile(path.join(root, manifestName), 'utf8'));
  if (manifest.version !== 1 || !/^[a-f0-9]{40}$/.test(manifest.source_revision)) throw new Error('Invalid guide manifest');
  const actual = await inventory(root);
  if (JSON.stringify(Object.keys(actual).sort()) !== JSON.stringify(Object.keys(manifest.files || {}).sort()) ||
      Object.entries(actual).some(([name, file]) => file.size !== manifest.files[name]?.size || file.sha256 !== manifest.files[name]?.sha256)) {
    throw new Error('Bundled guide integrity mismatch; review content and update the manifest explicitly');
  }
  return Object.keys(actual).length;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    console.log(`Verified ${await verifyGuides(process.argv[2] ? path.resolve(process.argv[2]) : backend)} bundled guide inputs (offline)`);
  } catch (error) {
    console.error(error.message);
    process.exitCode = 1;
  }
}
