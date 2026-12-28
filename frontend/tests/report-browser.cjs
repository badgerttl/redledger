// Run against an application with a disposable synthetic DATA_DIR only.
// NODE_PATH=/path/to/playwright/node_modules node frontend/tests/report-browser.cjs
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1') {
  throw new Error('Set REDLEDGER_SYNTHETIC_TESTS=1 only for an isolated synthetic application');
}
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
const password = process.env.REDLEDGER_TEST_PASSWORD;
if (!password) throw new Error('Set REDLEDGER_TEST_PASSWORD to the synthetic administrator password');
let cookie = '';
let csrf = '';
async function post(path, body) {
  const response = await fetch(base + '/api' + path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'Cookie': cookie, 'X-CSRF-Token': csrf }, body: JSON.stringify(body) });
  assert(response.ok, `${path}: ${response.status}`);
  return response.json();
}
(async () => {
  const login = await fetch(base + '/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: 'admin', password }) });
  assert(login.ok);
  cookie = login.headers.get('set-cookie').split(';')[0];
  csrf = (await login.json()).csrf_token;
  const eng = await post('/engagements', { name: 'Synthetic UI report test' });
  const included = await post(`/engagements/${eng.id}/findings`, { title: 'SYNTHETIC INCLUDED', severity: 'Low' });
  await post(`/engagements/${eng.id}/findings`, { title: 'SYNTHETIC EXCLUDED', severity: 'Info' });
  const browser = await chromium.launch({ headless: true });
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(`${base}/e/${eng.id}/report`);
      await page.getByLabel('Username', { exact: true }).fill('admin');
      await page.getByLabel('Password', { exact: true }).fill(password);
      await page.getByRole('button', { name: 'Sign in', exact: true }).click();
      await page.getByRole('button', { name: /SYNTHETIC EXCLUDED/ }).click();
      await page.getByRole('button', { name: 'Preview', exact: true }).click();
      const frame = page.frameLocator('iframe[title="Report Preview"]');
      await frame.getByText('SYNTHETIC INCLUDED', { exact: true }).waitFor();
      assert.equal(await frame.getByText('SYNTHETIC EXCLUDED', { exact: true }).count(), 0);
      await page.getByRole('heading', { name: 'Download Report' }).waitFor();
      await page.screenshot({ path: `/tmp/redledger-report-${width}.png`, fullPage: true });
      await page.getByRole('button', { name: 'Exclude all', exact: true }).click();
      const generate = page.getByRole('button', { name: 'Generate Report', exact: true });
      assert(await generate.isEnabled());
      await generate.click();
      await page.getByRole('heading', { name: 'Download Report' }).waitFor();
      assert.deepEqual(errors, []);
      console.log(`Report exclusion and zero-findings UI passed at ${width}px`);
      await page.route('**/api/engagements/*/findings', route => route.fulfill({
        status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Synthetic load error' }),
      }));
      await page.reload();
      await page.getByRole('alert').waitFor();
      assert(await page.getByRole('button', { name: 'Generate Report', exact: true }).isDisabled());
      await page.goto(`${base}/e/${eng.id}/findings/${included.id}`);
      await page.getByRole('button', { name: 'Edit', exact: true }).click();
      await page.locator('textarea').first().fill('Synthetic editor regression content');
      await page.getByRole('button', { name: 'Save', exact: true }).click();
      await page.getByText('Synthetic editor regression content', { exact: true }).waitFor();
      await page.goto(`${base}/settings`);
      const access = page.locator('section').filter({ has: page.getByRole('heading', { name: 'Account and engagement access' }) });
      await access.getByLabel('New username', { exact: true }).fill(`synthetic_ui_${width}_${Date.now()}`);
      await access.getByLabel('Initial password', { exact: true }).fill('Synthetic-created-account-password');
      await access.getByRole('button', { name: 'Create local account', exact: true }).click();
      await access.getByRole('status').waitFor();
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
