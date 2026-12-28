const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use an explicitly isolated synthetic server and password');
const baseURL = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', { data: { username: 'admin', password: process.env.REDLEDGER_TEST_PASSWORD } });
  assert(login.ok());
  const csrf = (await login.json()).csrf_token;
  const post = async (path, data) => { const res = await api.post('/api' + path, { data, headers: { 'X-CSRF-Token': csrf } }); assert(res.ok(), await res.text()); return res.json(); };
  const engagement = await post('/engagements', { name: 'Synthetic remediation workflow' });
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const finding = await post(`/engagements/${engagement.id}/findings`, { title: `Synthetic remediation ${width}`, severity: 'High', status: 'reported' });
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const page = await context.newPage();
      const errors = []; page.on('pageerror', error => errors.push(error.message));
      await page.goto(`${baseURL}/e/${engagement.id}/findings/${finding.id}`);
      await page.getByRole('button', { name: 'Edit', exact: true }).click();
      await page.getByLabel('Remediation owner', { exact: true }).fill('Synthetic platform team');
      await page.getByLabel('Due date', { exact: true }).fill('2027-02-10');
      await page.getByLabel('Ticket reference', { exact: true }).fill('SYNTH-204');
      await page.getByLabel('Retest date', { exact: true }).fill('2027-02-05');
      await page.getByLabel('Retest result', { exact: true }).selectOption('passed');
      await page.getByLabel('Verification notes', { exact: true }).fill('Synthetic verification passed');
      await page.getByLabel('Status', { exact: true }).selectOption('remediated');
      await page.getByRole('button', { name: 'Save', exact: true }).click();
      await page.getByRole('button', { name: 'Edit', exact: true }).waitFor();
      await page.reload();
      const lifecycle = page.getByRole('region', { name: 'Remediation tracking' });
      await lifecycle.getByText('Synthetic platform team', { exact: true }).waitFor();
      await lifecycle.getByText('SYNTH-204', { exact: true }).waitFor();
      await lifecycle.getByText('Change history (2)', { exact: true }).click();
      await lifecycle.getByText('status: reported → remediated', { exact: true }).waitFor();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.screenshot({ path: `/tmp/redledger-lifecycle-${width}.png`, fullPage: true });
      assert.deepEqual(errors, []);
      await context.close();
      console.log(`Remediation editing, persistence and history passed at ${width}px`);
    }
  } finally { await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
