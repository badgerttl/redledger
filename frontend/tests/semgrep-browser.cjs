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
  fs.writeFileSync(path.join(source, 'notes.txt'), 'Synthetic unsupported source file.\n');
  fs.mkdirSync(path.join(source, 'node_modules', 'synthetic-dependency'), { recursive: true });
  fs.writeFileSync(path.join(source, 'node_modules', 'synthetic-dependency', 'ignored.js'), 'const synthetic = true;\n');
  try {
    for (const width of [1440, 390]) {
      const engagement = await post('/engagements', { name: `Synthetic Semgrep UI ${width}` });
      const prefix = `/api/engagements/${engagement.id}/semgrep`;
      const statusResponse = await api.get(prefix + '/scanner');
      assert(statusResponse.ok(), await statusResponse.text());
      const scannerInfo = await statusResponse.json();
      const available = scannerInfo.available;
      assert.equal(scannerInfo.default_profile, 'default');
      const bundled = scannerInfo.profiles.find(item => item.id === 'bundled');
      assert(Number.isInteger(bundled.rule_count) && bundled.rule_count > 0);
      assert(Array.isArray(bundled.languages) && bundled.languages.length > 0);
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
        else { if (route.request().method() === 'POST') { const payload = route.request().postDataJSON(); assert.equal(payload.profile, 'bundled'); assert.equal(payload.settings.workers, 1); assert.equal(payload.settings.timeout_seconds, 120); } await route.continue(); }
      });
      await page.goto(`${baseURL}/e/${engagement.id}/code-review`);
      await page.getByRole('button', { name: 'Semgrep', exact: true }).click();
      const panel = page.getByRole('region', { name: 'Semgrep scanner', exact: true });
      await panel.getByRole('heading', { name: 'Run Semgrep scan', exact: true }).waitFor();
      assert.equal(await panel.getByLabel('Scan profile', { exact: true }).inputValue(), 'default');
      await page.route('**' + prefix + '/rule-profiles/default/refresh', route => route.fulfill({ status: 503, json: { detail: 'Synthetic rule download unavailable' } }));
      await panel.getByRole('button', { name: 'Refresh official rules', exact: true }).click();
      await panel.getByRole('alert').filter({ hasText: 'Synthetic rule download unavailable' }).waitFor();
      assert.equal(await panel.getByLabel('Scan profile', { exact: true }).inputValue(), 'default', 'Failed download must not switch profiles');
      await panel.getByLabel('Scan profile', { exact: true }).selectOption('auto');
      assert.equal(await panel.getByLabel('Scan profile', { exact: true }).inputValue(), 'auto');
      await panel.getByLabel('Scan profile', { exact: true }).selectOption('bundled');
      await panel.getByText(`${bundled.rule_count} configured rules`, { exact: true }).waitFor();
      await panel.getByText('Rule pack and coverage limitations', { exact: true }).click();
      await panel.getByText(`Configured languages: ${bundled.languages.join(', ')}`, { exact: true }).waitFor();
      if (bundled.source) await panel.getByText(`Source: ${bundled.source}`, { exact: true }).waitFor();
      await panel.getByText('Rule pack and coverage limitations', { exact: true }).click();
      await panel.getByRole('alert').filter({ hasText: 'Could not refresh scan history' }).waitFor();
      failHistory = false;
      await panel.getByRole('button', { name: 'Refresh scan history', exact: true }).click();
      await panel.getByText('No Semgrep scans have run for this engagement.', { exact: true }).waitFor();
      await panel.getByText('Scan settings', { exact: true }).click();
      await panel.getByLabel('Workers', { exact: true }).fill('1');
      await panel.getByLabel('Timeout (seconds)', { exact: true }).fill('120');
      await panel.getByText('Scan settings', { exact: true }).click();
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
        assert.equal(jobs[0].coverage_available, true);
        assert.equal(jobs[0].settings.workers, 1);
        assert.equal(jobs[0].settings.timeout_seconds, 120);
        assert.equal(jobs[0].rule_count, bundled.rule_count);
        assert(Number.isInteger(jobs[0].rules_run) && jobs[0].rules_run > 0);
        const skippedDirectory = jobs[0].skipped_details.find(entry => entry.kind === 'directory' && entry.path.includes('node_modules'));
        const skippedFile = jobs[0].skipped_details.find(entry => entry.path.endsWith('notes.txt'));
        assert(skippedDirectory, 'Excluded dependency directories must be reported');
        assert(skippedFile, 'Unsupported or engine-unselected files must be reported');
        const coverage = panel.getByRole('list', { name: 'Semgrep scan history' }).locator('details').first();
        await coverage.getByText(`${jobs[0].rules_run} of ${jobs[0].rule_count} configured checks`, { exact: true }).waitFor();
        await coverage.locator('summary').click();
        await coverage.getByText(skippedDirectory.path, { exact: true }).waitFor();
        await coverage.getByText(skippedFile.path, { exact: true }).waitFor();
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
      // Presentation-only records verify honest legacy coverage and bounded skip details.
      const historicalRows = [
        { id: 900001, repository: 'Synthetic legacy coverage', status: 'completed', findings_count: 0, scanned_files: 1, skipped_files: 0, coverage_available: false, rule_count: 8, rules_run: 8, rule_pack: 'synthetic-legacy-pack', skipped_details: [], skipped_reasons: {} },
        { id: 900002, repository: 'Synthetic bounded skips', status: 'completed', findings_count: 0, scanned_files: 1, skipped_files: 240, coverage_available: true, rule_count: bundled.rule_count, rules_run: 1, rule_pack: 'synthetic-coverage-pack', skipped_details_truncated: true, skipped_reasons: { unsupported_extension: 240 }, skipped_details: Array.from({ length: 200 }, (_, index) => ({ path: `synthetic-ignored/file-${index}.txt`, reason: 'unsupported_extension', kind: 'file' })) },
      ];
      await page.route('**' + prefix + '/scans', route => route.fulfill({ json: historicalRows }));
      await panel.getByRole('button', { name: 'Refresh scan history', exact: true }).click();
      const history = panel.getByRole('list', { name: 'Semgrep scan history' });
      const legacy = history.locator(':scope > li').filter({ hasText: 'Synthetic legacy coverage' });
      await legacy.getByText('Coverage unavailable', { exact: true }).waitFor();
      await legacy.locator('summary').click();
      await legacy.getByText('Rule coverage was not recorded for this scan.', { exact: true }).waitFor();
      assert.equal(await legacy.getByText('Configured checks', { exact: true }).count(), 0, 'Do not infer historical rule counts');
      assert.equal(await legacy.getByText('8 of 8 configured checks', { exact: true }).count(), 0);
      const bounded = history.locator(':scope > li').filter({ hasText: 'Synthetic bounded skips' });
      await bounded.locator('summary').click();
      const paths = bounded.getByRole('region', { name: 'Skipped paths for scan 900002', exact: true });
      await paths.waitFor();
      assert.equal(await paths.getByRole('listitem').count(), 200);
      assert(await paths.evaluate(element => element.scrollHeight > element.clientHeight && element.clientHeight <= 240));
      assert.equal(await paths.getAttribute('tabindex'), '0');
      await bounded.getByText(/Showing 200 recorded paths/).waitFor();
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));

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
      console.log(`Semgrep folder upload, history/retry, ${available ? 'real CLI coverage/skips/results, ' : ''}runtime status and viewer boundaries passed at ${width}px`);
    }
  } finally { fs.rmSync(source, { recursive: true, force: true }); await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
