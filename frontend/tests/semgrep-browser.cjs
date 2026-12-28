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
  const post = async (route, data) => { const response = await api.post('/api' + route, { data, headers: { 'X-CSRF-Token': csrf } }); assert(response.ok(), await response.text()); return response.json(); };
  const browser = await chromium.launch();
  const source = fs.mkdtempSync(path.join(os.tmpdir(), 'redledger-sg-'));
  // Source fixture is analyzed as text by Semgrep; it is never imported or executed.
  fs.writeFileSync(path.join(source, 'sample.py'), 'def calculate(value):\n    return eval(value)\n');
  try {
    for (const width of [1440, 390]) {
      const engagement = await post('/engagements', { name: `Synthetic Semgrep UI ${width}` });
      const prefix = `/api/engagements/${engagement.id}/semgrep`;
      const statusResponse = await api.get(prefix + '/scanner');
      assert(statusResponse.ok(), await statusResponse.text());
      const available = (await statusResponse.json()).available;
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const page = await context.newPage(); const errors = []; const aiRequests = [];
      page.on('pageerror', error => errors.push(error.message));
      page.on('request', req => {
        if (req.method() === 'POST' && /\/api\/(assistant\/chat|code-scanner\/jobs)(?:\?|$)/.test(req.url())) aiRequests.push(req.url());
      });
      // The unrelated LLM tab initializes its model picker on page entry. No provider is contacted.
      await page.route('**/api/assistant/models', route => route.fulfill({ json: { data: [] } }));
      let failHistory = true;
      await page.route('**' + prefix + '/scans', async route => {
        if (failHistory && route.request().method() === 'GET') await route.fulfill({ status: 503, json: { detail: 'Synthetic scan history unavailable' } });
        else await route.continue();
      });
      await page.goto(`${baseURL}/e/${engagement.id}/code-review`);
      await page.getByRole('button', { name: 'Semgrep', exact: true }).click();
      const panel = page.getByRole('region', { name: 'Semgrep scanner', exact: true });
      await panel.getByRole('heading', { name: 'Run Semgrep scan', exact: true }).waitFor();
      await panel.getByRole('alert').filter({ hasText: 'Could not refresh scan history' }).waitFor();
      failHistory = false;
      await panel.getByRole('button', { name: 'Refresh scan history', exact: true }).click();
      await panel.getByText('No Semgrep scans have run for this engagement.', { exact: true }).waitFor();
      await panel.getByLabel('Upload repository folder', { exact: true }).setInputFiles(source);
      await panel.getByRole('status').filter({ hasText: 'files uploaded' }).waitFor();
      const repository = path.basename(source);
      assert.equal(await panel.getByLabel('Repository to scan', { exact: true }).inputValue(), repository);
      if (available) {
        await panel.getByRole('button', { name: 'Run Semgrep', exact: true }).click();
        await panel.getByRole('list', { name: 'Semgrep scan history' }).getByText('completed', { exact: true }).waitFor({ timeout: 120000 });
        const jobs = await (await api.get(prefix + '/scans')).json();
        assert.equal(jobs.length, 1);
        assert.equal(jobs[0].status, 'completed');
        assert(jobs[0].findings_count >= 1, 'Real bundled Semgrep rules did not detect the synthetic eval pattern');
        assert(jobs[0].scanned_files >= 1);
        const findings = await (await api.get(prefix)).json();
        const result = findings.find(finding => /eval/i.test(finding.check_id || '') || /eval\(/.test(finding.lines || ''));
        assert(result, 'Expected a real imported Semgrep result');
        await page.getByRole('button', { name: 'File', exact: true }).click();
        await page.getByRole('button').filter({ hasText: result.path }).first().click();
        await page.getByText(result.message, { exact: true }).waitFor();
        await page.reload();
        await page.getByRole('button', { name: 'Semgrep', exact: true }).click();
        await panel.getByRole('list', { name: 'Semgrep scan history' }).getByText('completed', { exact: true }).waitFor();
      } else {
        assert(await panel.getByRole('button', { name: 'Run Semgrep', exact: true }).isDisabled());
        console.log(`Semgrep binary unavailable: actual CLI scan skipped at ${width}px; upload, history retry and unavailable UI verified`);
      }
      await page.locator('main').evaluate(element => { element.scrollTop = 0; });
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), 'Semgrep UI overflows narrow viewport');
      await page.screenshot({ path: `/tmp/redledger-semgrep-${width}.png`, fullPage: true, animations: 'disabled' });
      assert.deepEqual(aiRequests, [], 'Local Semgrep must never start an AI job');
      // Runtime-unavailable presentation is mocked only after the real scanning workflow.
      await page.route('**' + prefix + '/scanner', route => route.fulfill({ json: { available: false, rule_pack: 'redledger-baseline-v1', limitations: ['Synthetic unavailable runtime'] } }));
      await page.reload();
      await page.getByRole('button', { name: 'Semgrep', exact: true }).click();
      await panel.getByText('Semgrep is not available in this deployment. Existing imported results remain available below.', { exact: true }).waitFor();
      assert(await panel.getByRole('button', { name: 'Run Semgrep', exact: true }).isDisabled());
      assert.deepEqual(errors, []);
      await context.close();

      const username = `sg_viewer_${width}_${Date.now()}`;
      const password = 'Synthetic-semgrep-viewer-password-2026';
      const viewer = await post('/auth/users', { username, password });
      const membership = await api.put(`/api/auth/engagements/${engagement.id}/members`, { headers: { 'X-CSRF-Token': csrf }, data: { user_id: viewer.id, role: 'viewer' } });
      assert(membership.ok());
      const viewerApi = await request.newContext({ baseURL });
      const viewerLogin = await viewerApi.post('/api/auth/login', { data: { username, password } });
      assert(viewerLogin.ok());
      const viewerContext = await browser.newContext({ storageState: await viewerApi.storageState(), viewport: { width, height: 1000 } });
      const viewerPage = await viewerContext.newPage();
      await viewerPage.route('**/api/assistant/models', route => route.fulfill({ json: { data: [] } }));
      await viewerPage.goto(`${baseURL}/e/${engagement.id}/code-review`);
      await viewerPage.getByRole('button', { name: 'Semgrep', exact: true }).click();
      const readOnly = viewerPage.getByRole('region', { name: 'Semgrep scanner', exact: true });
      await readOnly.getByText('An administrator can upload repositories and start or cancel scans. You can view this engagement’s scan history and results.', { exact: true }).waitFor();
      assert.equal(await readOnly.getByRole('button', { name: 'Run Semgrep', exact: true }).count(), 0);
      assert.equal(await readOnly.getByLabel('Upload repository folder', { exact: true }).count(), 0);
      if (available) await readOnly.getByRole('list', { name: 'Semgrep scan history' }).getByText('completed', { exact: true }).waitFor();
      await viewerContext.close(); await viewerApi.dispose();
      console.log(`Semgrep folder upload, history/retry, ${available ? 'real CLI results, ' : ''}runtime status and viewer boundaries passed at ${width}px`);
    }
  } finally { fs.rmSync(source, { recursive: true, force: true }); await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
