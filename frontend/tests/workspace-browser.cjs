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
  const engagement = await post('/engagements', { name: 'Synthetic workspace Alpha', client_name: 'Synthetic client', start_date: '2026-12-01', end_date: '2026-12-31', in_scope: 'Synthetic demonstration assets only' });
  const other = await post('/engagements', { name: 'Synthetic workspace Beta' });
  const first = await post(`/engagements/${engagement.id}/findings`, { title: 'Synthetic workspace one', severity: 'High', status: 'confirmed', description: 'Synthetic description', impact: 'Synthetic impact', remediation: 'Synthetic remediation' });
  const second = await post(`/engagements/${engagement.id}/findings`, { title: 'Synthetic workspace two', severity: 'Low' });
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const page = await context.newPage();
      const errors = []; page.on('pageerror', error => errors.push(error.message));
      const externalFonts = []; page.on('request', request => { if (/^https:\/\/(fonts\.googleapis\.com|fonts\.gstatic\.com)\//.test(request.url())) externalFonts.push(request.url()); });
      const openNav = async () => { if (width < 768) await page.getByRole('button', { name: 'Open navigation', exact: true }).click(); };
      await page.goto(`${baseURL}/e/${engagement.id}`);
      await page.getByRole('heading', { name: engagement.name, exact: true }).waitFor();
      await page.getByRole('heading', { name: 'Report readiness', exact: true }).waitFor();
      assert(await page.evaluate(async () => {
        for (const family of ['Plus Jakarta Sans', 'JetBrains Mono']) {
          const faces = await document.fonts.load(`400 14px "${family}"`);
          if (!faces.length || faces.some(face => face.status !== 'loaded')) return false;
        }
        return true;
      }), 'Bundled fonts did not load');
      assert.equal(await page.locator('table').count(), 0);
      await page.screenshot({ path: `/tmp/redledger-dashboard-${width}.png`, fullPage: true });
      await openNav();
      await page.getByRole('link', { name: 'Scope', exact: true }).click();
      await page.waitForURL(`**/e/${engagement.id}/scope`);
      await openNav();
      await page.getByLabel('Current engagement', { exact: true }).selectOption(String(other.id));
      await page.getByRole('heading', { name: other.name, exact: true }).waitFor();
      await page.goBack();
      await page.waitForFunction(id => document.querySelector('#current-engagement')?.value === String(id), engagement.id);
      await page.goto(`${baseURL}/e/${engagement.id}/findings`);
      await page.getByRole('button', { name: first.title, exact: true }).click();
      const inspector = page.getByRole('complementary', { name: 'Finding workspace', exact: true });
      await inspector.getByRole('button', { name: 'Edit', exact: true }).click();
      await inspector.locator('textarea').first().fill('Synthetic unsaved edit');
      await inspector.getByRole('button', { name: 'Close finding', exact: true }).click();
      const dialog = page.getByRole('alertdialog', { name: 'Discard unsaved changes?' });
      await dialog.getByRole('button', { name: 'Cancel', exact: true }).click();
      assert.equal(await inspector.locator('textarea').first().inputValue(), 'Synthetic unsaved edit');
      await page.getByRole('button', { name: 'Title', exact: true }).click();
      await page.locator(`[data-finding-row="${first.id}"]`).focus();
      await page.keyboard.press('ArrowDown');
      assert.equal(await page.evaluate(() => document.activeElement.dataset.findingRow), String(second.id));
      await page.keyboard.press('Enter');
      await dialog.getByRole('button', { name: 'Confirm', exact: true }).click();
      await inspector.getByRole('heading', { name: second.title, exact: true }).waitFor();
      await inspector.getByRole('button', { name: 'Close finding', exact: true }).click();
      await page.getByLabel('Search', { exact: true }).fill('one');
      await page.getByRole('button', { name: 'High', exact: true }).click();
      await page.getByLabel('View name', { exact: true }).fill('High review');
      await page.getByRole('button', { name: 'Save view', exact: true }).click();
      await page.getByText('Columns', { exact: true }).click();
      await page.getByRole('checkbox', { name: 'Phase', exact: true }).uncheck();
      await page.reload();
      await page.getByRole('button', { name: first.title, exact: true }).waitFor();
      assert.equal(await page.getByLabel('Search', { exact: true }).inputValue(), 'one');
      assert.equal(await page.getByRole('columnheader', { name: 'Phase', exact: true }).count(), 0);
      await page.getByLabel('Saved views', { exact: true }).selectOption('High review');
      await page.getByRole('columnheader', { name: 'Phase', exact: true }).waitFor();
      await page.getByRole('checkbox', { name: `Select ${first.title}`, exact: true }).check();
      await page.getByLabel('Set selected finding status', { exact: true }).selectOption('remediated');
      await page.locator(`[data-finding-row="${first.id}"]`).getByText('remediated', { exact: true }).waitFor();
      await page.getByRole('button', { name: first.title, exact: true }).click();
      await inspector.getByRole('heading', { name: first.title, exact: true }).waitFor();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.screenshot({ path: `/tmp/redledger-workspace-${width}.png`, fullPage: true });
      assert.deepEqual(errors, []);
      assert.deepEqual(externalFonts, [], "UI must not contact external font services");
      console.log(`Dashboard, navigation, saved views, keyboard, bulk actions and unsaved protection passed at ${width}px`);
      await context.close();
    }
  } finally { await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
