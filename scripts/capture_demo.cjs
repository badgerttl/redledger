// Recreate documentation screenshots only from backend.demo's isolated fixture.
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1') throw new Error('Synthetic opt-in required');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(require.resolve('playwright', { paths: [path.resolve(__dirname, '../frontend')] }));
const assert = require('node:assert/strict');
const base = process.env.REDLEDGER_DEMO_URL || 'http://127.0.0.1:8766';
assert(['127.0.0.1', 'localhost', '[::1]'].includes(new URL(base).hostname), 'Demo screenshots require loopback');
const dataDir = process.env.REDLEDGER_DEMO_DATA_DIR;
const password = process.env.REDLEDGER_DEMO_PASSWORD;
if (!dataDir || !password) throw new Error('Set REDLEDGER_DEMO_DATA_DIR and REDLEDGER_DEMO_PASSWORD');
const receipt = JSON.parse(fs.readFileSync(path.join(dataDir, '.redledger-demo.json'), 'utf8'));
assert.equal(receipt.status, 'complete'); assert.equal(receipt.demo_version, 1);
const output = path.resolve(__dirname, '../docs/screenshots');
fs.mkdirSync(output, { recursive: true });
(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1050 }, deviceScaleFactor: 1 });
    const errors = [];
    const externalRequests = [];
    page.on('request', request => {
      const url = new URL(request.url());
      if (['http:', 'https:'].includes(url.protocol) && url.origin !== new URL(base).origin) externalRequests.push(url.origin);
    });
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(base);
    await page.getByLabel('Username', { exact: true }).fill('demo-admin');
    await page.getByLabel('Password', { exact: true }).fill(password);
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    await page.getByRole('button', { name: 'Sign out', exact: true }).waitFor();
    const engagement = await page.evaluate(async id => (await fetch(`/api/engagements/${id}`)).json(), receipt.engagement_id);
    assert.equal(engagement.name, 'Northstar · Application assurance (synthetic)');
    const root = `${base}/e/${receipt.engagement_id}`;
    async function topShot(name) {
      await page.evaluate(() => document.fonts.ready);
      await page.waitForFunction(() => Array.from(document.images).every(image => image.complete));
      await page.evaluate(() => window.scrollTo(0, 0));
      await page.locator('main').evaluate(el => { el.scrollTop = 0; });
      await page.screenshot({ path: path.join(output, name), animations: 'disabled' });
    }
    await page.goto(root);
    await page.getByText('Report readiness', { exact: true }).waitFor();
    await topShot('dashboard-desktop.png');
    await page.setViewportSize({ width: 390, height: 1000 });
    await topShot('dashboard-mobile.png');
    await page.setViewportSize({ width: 1600, height: 1050 });
    await page.goto(`${root}/findings?finding=${receipt.finding_ids[0]}`);
    await page.getByRole('button', { name: 'Edit', exact: true }).waitFor();
    await topShot('findings-desktop.png');
    await page.goto(`${root}/evidence`);
    await page.getByRole('button', { name: /Client-ready synthetic approval screen/ }).click();
    await page.getByText('Integrity verified', { exact: true }).first().waitFor();
    await topShot('evidence-desktop.png');
    await page.goto(`${root}/report`);
    await page.getByLabel('Version history', { exact: true }).selectOption(receipt.revision_ids[1]);
    await topShot('report-workspace-desktop.png');
    await page.getByRole('button', { name: 'Preview', exact: true }).click();
    const frame = page.frameLocator('iframe[title="Report Preview"]');
    await frame.getByText('Application Assurance Review', { exact: true }).waitFor();
    await page.locator('iframe[title="Report Preview"]').evaluate(el => el.parentElement.scrollIntoView({ block: 'start' }));
    await page.screenshot({ path: path.join(output, 'report-preview-desktop.png'), animations: 'disabled' });
    assert.deepEqual(errors, []);
    assert.deepEqual(externalRequests, [], 'Documentation captures must not request third-party resources');
    console.log('Captured six screenshots from the isolated synthetic demonstration.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exit(1); });
