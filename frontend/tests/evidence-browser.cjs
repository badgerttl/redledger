const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use an explicitly isolated synthetic server and password');
const baseURL = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', { data: { username: 'admin', password: process.env.REDLEDGER_TEST_PASSWORD } });
  assert(login.ok());
  const csrf = (await login.json()).csrf_token;
  const post = async (path, data) => { const response = await api.post('/api' + path, { data, headers: { 'X-CSRF-Token': csrf } }); assert(response.ok(), await response.text()); return response.json(); };
  const image = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAACgAAAAeCAIAAADRv8uKAAAAKklEQVR4nO3NMQEAAAgDILV/51nBzwcK0Enqw7ysYrFYLBaLxWKxWCw+WROiAzmaldhuAAAAAElFTkSuQmCC', 'base64');
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const engagement = await post('/engagements', { name: `Synthetic evidence UI ${width}` });
      const finding = await post(`/engagements/${engagement.id}/findings`, { title: `Synthetic evidence link ${width}` });
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const page = await context.newPage(); const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(`${baseURL}/e/${engagement.id}/evidence`);
      await page.getByRole('heading', { name: 'Evidence library', exact: true }).waitFor();
      await page.getByLabel('Original file', { exact: true }).setInputFiles({ name: 'synthetic-original.png', mimeType: 'image/png', buffer: image });
      await page.getByLabel('Caption', { exact: true }).fill('Synthetic original');
      await page.getByLabel('Capture date', { exact: true }).fill('2026-12-01T12:00');
      await page.getByRole('button', { name: 'Upload evidence', exact: true }).click();
      const detail = page.getByRole('region', { name: 'Evidence details' });
      await detail.getByRole('heading', { name: 'synthetic-original.png' }).waitFor();
      await page.waitForFunction(() => [...document.querySelectorAll('img')].some(image => image.complete && image.naturalWidth === 40));
      await detail.getByRole('checkbox', { name: finding.title, exact: true }).check();
      await detail.getByRole('button', { name: 'Save metadata', exact: true }).click();
      await page.getByText('Evidence updated', { exact: true }).waitFor();
      await detail.getByLabel('Width', { exact: true }).fill('10');
      await detail.getByLabel('Height', { exact: true }).fill('10');
      await detail.getByLabel('Redaction reason', { exact: true }).fill('Synthetic protected region');
      await detail.getByRole('button', { name: 'Create redacted copy', exact: true }).click();
      await detail.getByRole('heading', { name: 'synthetic-original-redacted.png' }).waitFor();
      const evidence = await (await api.get(`/api/engagements/${engagement.id}/evidence`)).json();
      assert.equal(evidence.length, 2);
      const original = evidence.find(item => !item.is_redacted);
      const copy = evidence.find(item => item.is_redacted);
      assert.deepEqual(copy.finding_ids, [finding.id]);
      const bytes = await (await api.get(`/api/screenshots/${original.id}/file`)).body();
      assert(bytes.equals(image));
      await detail.getByRole('button', { name: 'Archive evidence', exact: true }).click();
      await page.getByText('Select evidence to inspect', { exact: false }).waitFor();
      await page.getByRole('checkbox', { name: 'Include archived evidence', exact: true }).check();
      await page.getByRole('button', { name: /Redacted copy.*Archived/ }).click();
      await detail.getByRole('button', { name: 'Restore to library', exact: true }).click();
      await detail.getByRole('button', { name: 'Archive evidence', exact: true }).waitFor();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.screenshot({ path: `/tmp/redledger-evidence-${width}.png`, fullPage: true });
      assert.deepEqual(errors, []);
      console.log(`Evidence upload, links, preview, redaction, retention and archive passed at ${width}px`);
      await context.close();
    }
  } finally { await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
