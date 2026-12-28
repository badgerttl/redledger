const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use an explicitly isolated synthetic server and password');
const baseURL = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', { data: { username: 'admin', password: process.env.REDLEDGER_TEST_PASSWORD } });
  assert(login.ok());
  const csrf = (await login.json()).csrf_token;
  const root = fs.mkdtempSync(path.join(os.tmpdir(), 'redledger-synthetic-upload-'));
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const folder = path.join(root, `synthetic-folder-${width}`);
      fs.mkdirSync(path.join(folder, 'nested'), { recursive: true });
      fs.writeFileSync(path.join(folder, 'nested', 'hello.py'), '# Synthetic upload fixture only\n');
      const engagementResponse = await api.post('/api/engagements', { headers: { 'X-CSRF-Token': csrf }, data: { name: `Synthetic folder upload ${width}` } });
      assert(engagementResponse.ok());
      const engagement = await engagementResponse.json();
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(`${baseURL}/e/${engagement.id}/code-review`);
      await page.getByRole('button', { name: 'Directory', exact: true }).click();
      const responsePromise = page.waitForResponse(response => response.url().endsWith('/code-scanner/upload-directory') && response.request().method() === 'POST');
      const chooser = page.waitForEvent('filechooser');
      await page.getByRole('button', { name: 'Upload Folder', exact: true }).click();
      await (await chooser).setFiles(folder);
      const response = await responsePromise;
      assert.equal(response.status(), 200);
      assert.equal((await response.json()).uploaded, 1);
      await page.getByText(`Uploaded 1 files to "synthetic-folder-${width}"`, { exact: true }).waitFor();
      assert.deepEqual(errors, []);
      await context.close();
      console.log(`Folder picker, nested upload and success feedback passed at ${width}px`);
    }
  } finally { await browser.close(); await api.dispose(); fs.rmSync(root, { recursive: true, force: true }); }
})().catch(error => { console.error(error); process.exit(1); });
