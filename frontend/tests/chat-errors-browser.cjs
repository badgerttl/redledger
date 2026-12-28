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
  assert((await api.patch('/api/settings', { data: { assistant_model: 'synthetic-model' }, headers: { 'X-CSRF-Token': csrf } })).ok());
  const engagement = await post('/engagements', { name: 'Synthetic chat errors' });
  const asset = await post(`/engagements/${engagement.id}/assets`, { name: 'Synthetic chat asset', asset_type: 'host' });
  const thread = await post(`/chat/engagement/${engagement.id}/threads`, { title: 'Synthetic retained topic' });
  const browser = await chromium.launch();
  try {
    for (const [scope, id, path, clearLabel] of [['engagement', engagement.id, `/e/${engagement.id}/assistant`, 'Delete conversation'], ['asset', asset.id, `/e/${engagement.id}/assets/${asset.id}`, 'Clear']]) {
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width: 1440, height: 1000 } });
      const page = await context.newPage();
      const errors = []; page.on('pageerror', error => errors.push(error.message));
      let failLoad = true;
      await page.route('**/api/assistant/models', route => route.fulfill({ json: { data: [{ id: 'synthetic-model' }] } }));
      const historyPath = scope === 'engagement' ? `/api/chat/engagement/${id}/threads/${thread.id}/messages` : `/api/chat/${scope}/${id}`;
      if (scope === 'engagement') await page.route(`**/api/chat/engagement/${id}/threads/${thread.id}`, route => route.fulfill({ status:503,json:{detail:'Synthetic unavailable'} }));
      await page.route('**' + historyPath, route => route.request().method() === 'GET' && !failLoad ? route.fulfill({ json: [{ role: 'assistant', content: 'SYNTHETIC_RETAINED_CHAT' }] }) : route.fulfill({ status: 503, json: { detail: 'Synthetic unavailable' } }));
      await page.goto(baseURL + path);
      await page.getByRole('alert').filter({ hasText: 'Chat history could not be loaded' }).waitFor();
      assert(await page.getByRole('button', { name: 'Send', exact: true }).isDisabled());
      failLoad = false;
      await page.getByRole('button', { name: 'Retry history', exact: true }).click();
      await page.getByText('SYNTHETIC_RETAINED_CHAT', { exact: true }).waitFor();
      await page.getByRole('button', { name: clearLabel, exact: true }).click();
      if (scope === 'engagement') await page.getByRole('alertdialog').getByRole('button', { name: 'Confirm', exact: true }).click();
      await page.getByText(scope === 'engagement' ? 'Conversation could not be deleted. Your history is still available.' : 'Chat could not be cleared. Your history is still available.', { exact: true }).waitFor();
      assert.equal(await page.getByText('SYNTHETIC_RETAINED_CHAT', { exact: true }).count(), 1);
      assert.deepEqual(errors, []);
      await context.close();
      console.log(`Chat history retry and failed-clear retention passed for ${scope}`);
    }
  } finally { await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
