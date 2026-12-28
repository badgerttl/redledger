// Only run against a disposable synthetic application.
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1') throw new Error('Synthetic application opt-in required');
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const base = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
const password = process.env.REDLEDGER_TEST_PASSWORD;
if (!password) throw new Error('Synthetic administrator password required');
let cookie = '', csrf = '';
async function api(path, body, method = 'POST') {
  const response = await fetch(base + '/api' + path, { method, headers: { 'Content-Type': 'application/json', Cookie: cookie, 'X-CSRF-Token': csrf }, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
  assert(response.ok, `${path}: ${response.status} ${await response.clone().text()}`);
  return response.json();
}
async function loginPage(page, username, pass, url) {
  await page.goto(url);
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(pass);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.getByRole('heading', { name: 'Report', exact: true }).waitFor();
}
(async () => {
  const login = await fetch(base + '/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username: 'admin', password }) });
  assert(login.ok); cookie = login.headers.get('set-cookie').split(';')[0]; csrf = (await login.json()).csrf_token;
  const reviewerName = `synthetic_report_reviewer_${Date.now()}`;
  const reviewerPassword = 'Synthetic-reviewer-browser-password';
  const reviewer = await api('/auth/users', { username: reviewerName, password: reviewerPassword });
  const browser = await chromium.launch({ headless: true });
  try {
    for (const width of [1440, 390]) {
      const eng = await api('/engagements', { name: `Synthetic report workspace ${width}` });
      const finding = await api(`/engagements/${eng.id}/findings`, { title: 'SYNTHETIC_WORKSPACE_FINDING', description: 'TECHNICAL_BROWSER_MARKER', impact: 'SYNTHETIC_CLIENT_IMPACT', remediation: 'SYNTHETIC_CLIENT_REMEDIATION', status: 'confirmed' });
      await api(`/findings/${finding.id}/notes`, { body: 'PRIVATE_BROWSER_NOTE' });
      await api(`/auth/engagements/${eng.id}/members`, { user_id: reviewer.id, role: 'editor' }, 'PUT');
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      const url = `${base}/e/${eng.id}/report`;
      await loginPage(page, 'admin', password, url);
      await page.getByLabel('Template', { exact: true }).selectOption('executive');
      await page.getByLabel('Organization', { exact: true }).fill('SYNTHETIC_BROWSER_BRANDING');
      await page.getByRole('button', { name: 'Check readiness', exact: true }).click();
      await page.getByText('✓ Selected findings are no longer drafts', { exact: true }).waitFor();
      await page.getByRole('button', { name: 'Preview', exact: true }).click();
      const frame = page.frameLocator('iframe[title="Report Preview"]');
      await frame.getByText('SYNTHETIC_CLIENT_IMPACT', { exact: true }).waitFor();
      assert.equal(await frame.getByText('PRIVATE_BROWSER_NOTE', { exact: true }).count(), 0);
      assert.equal(await frame.getByText('TECHNICAL_BROWSER_MARKER', { exact: true }).count(), 0);
      const firstRevision = await page.getByLabel('Version history', { exact: true }).inputValue();
      assert(firstRevision);
      await page.getByLabel('Audience', { exact: true }).selectOption('internal');
      await page.getByLabel('Include internal engagement and finding notes', { exact: true }).check();
      await page.getByLabel('Template', { exact: true }).selectOption('technical');
      await page.getByRole('button', { name: 'Preview', exact: true }).click();
      await frame.getByText('PRIVATE_BROWSER_NOTE', { exact: true }).waitFor();
      await frame.getByText('TECHNICAL_BROWSER_MARKER', { exact: true }).waitFor();
      const secondRevision = await page.getByLabel('Version history', { exact: true }).inputValue();
      assert.notEqual(secondRevision, firstRevision);
      await page.getByLabel('Version history', { exact: true }).selectOption(firstRevision);
      await page.getByRole('button', { name: 'Preview', exact: true }).click();
      await frame.getByText('SYNTHETIC_CLIENT_IMPACT', { exact: true }).waitFor();
      assert.equal(await frame.getByText('PRIVATE_BROWSER_NOTE', { exact: true }).count(), 0);
      assert.equal(await page.getByRole('button', { name: 'Approve revision', exact: true }).count(), 0);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
      await page.screenshot({ path: `/tmp/redledger-report-workspace-${width}.png`, fullPage: true });
      const reviewerPage = await browser.newPage({ viewport: { width, height: 900 } });
      reviewerPage.on('pageerror', error => errors.push(error.message));
      await loginPage(reviewerPage, reviewerName, reviewerPassword, url);
      await reviewerPage.getByLabel('Version history', { exact: true }).selectOption(firstRevision);
      await reviewerPage.getByLabel('Review comment', { exact: true }).fill('Synthetic independent sign-off');
      await reviewerPage.getByRole('button', { name: 'Approve revision', exact: true }).click();
      await reviewerPage.getByText('Synthetic independent sign-off', { exact: true }).waitFor();
      await page.reload();
      await page.getByLabel('Version history', { exact: true }).selectOption(firstRevision);
      await page.getByText('Synthetic independent sign-off', { exact: true }).waitFor();
      assert.deepEqual(errors, []);
      await reviewerPage.close(); await page.close();
      console.log(`Report templates, audience, readiness, immutable history and independent review passed at ${width}px`);
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
