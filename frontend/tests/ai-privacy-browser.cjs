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
  const settingsResponse = await api.patch('/api/settings', { data: { assistant_model: 'synthetic-model' }, headers: { 'X-CSRF-Token': csrf } });
  assert(settingsResponse.ok(), await settingsResponse.text());
  const engagement = await post('/engagements', { name: 'Synthetic AI consent fixture' });
  const asset = await post(`/engagements/${engagement.id}/assets`, { name: 'SYNTHETIC_PRIVATE_ASSET', asset_type: 'host', target: 'synthetic.invalid' });
  await post(`/assets/${asset.id}/notes`, { body: 'SYNTHETIC_PRIVATE_NOTE' });
  await post(`/engagements/${engagement.id}/findings`, { title: 'SYNTHETIC_PRIVATE_FINDING', asset_ids: [asset.id] });
  await post(`/engagements/${engagement.id}/credentials`, { username: 'SYNTHETIC_CREDENTIAL_METADATA', secret: 'SYNTHETIC_SECRET_MUST_NEVER_LEAVE', asset_ids: [asset.id] });
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const context = await browser.newContext({ storageState: await api.storageState(), viewport: { width, height: 1000 } });
      const payloads = [];
      await context.route('**/api/assistant/models', route => route.fulfill({ json: { data: [{ id: 'synthetic-model' }] } }));
      await context.route('**/api/assistant/chat', async route => {
        payloads.push(route.request().postDataJSON());
        await route.fulfill({ status: 200, contentType: 'text/event-stream', body: 'data: {"choices":[{"delta":{"content":"Synthetic response"}}]}\n\ndata: [DONE]\n\n' });
      });
      const page = await context.newPage(); const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(`${baseURL}/e/${engagement.id}/assets/${asset.id}`);
      const consent = page.getByRole('checkbox', { name: /Also share this asset/ });
      await consent.waitFor(); assert.equal(await consent.isChecked(), false);
      const prompt = page.getByPlaceholder('Ask a follow-up or request specific enumeration ideas… (Enter to send, Shift+Enter for newline)');
      await prompt.fill('Synthetic user-only request');
      await page.getByRole('button', { name: 'Send', exact: true }).click();
      await page.getByRole('button', { name: 'Send', exact: true }).waitFor();
      assert.equal(payloads.length, 1);
      assert.equal(payloads[0].model, 'synthetic-model', 'Asset assistant must use the model saved in Settings');
      const plain = JSON.stringify(payloads[0]);
      assert(plain.includes('Synthetic user-only request'));
      for (const token of ['SYNTHETIC_PRIVATE_ASSET', 'SYNTHETIC_PRIVATE_NOTE', 'SYNTHETIC_PRIVATE_FINDING', 'SYNTHETIC_CREDENTIAL_METADATA', 'SYNTHETIC_SECRET_MUST_NEVER_LEAVE']) assert(!plain.includes(token), token);
      await consent.check();
      await prompt.fill('Synthetic explicitly shared request');
      await page.getByRole('button', { name: 'Send', exact: true }).click();
      await page.getByRole('button', { name: 'Send', exact: true }).waitFor();
      assert.equal(payloads.length, 2);
      const shared = JSON.stringify(payloads[1]);
      for (const token of ['SYNTHETIC_PRIVATE_ASSET', 'SYNTHETIC_PRIVATE_NOTE', 'SYNTHETIC_PRIVATE_FINDING', 'SYNTHETIC_CREDENTIAL_METADATA']) assert(shared.includes(token), token);
      assert(!shared.includes('SYNTHETIC_SECRET_MUST_NEVER_LEAVE'));
      await page.reload(); await consent.waitFor(); assert.equal(await consent.isChecked(), false);
      assert.deepEqual(errors, []);
      console.log(`AI consent defaults, explicit asset sharing, secret exclusion and reset passed at ${width}px`);
      await context.close();
    }
  } finally { await browser.close(); await api.dispose(); }
})().catch(error => { console.error(error); process.exit(1); });
