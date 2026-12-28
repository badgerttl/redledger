const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use the isolated synthetic runner');
const baseURL = process.env.REDLEDGER_TEST_URL;
(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', {data: {username:'admin', password:process.env.REDLEDGER_TEST_PASSWORD}});
  const csrf = (await login.json()).csrf_token;
  const post = async (path, data) => {
    const result = await api.post('/api' + path, {data, headers:{'X-CSRF-Token':csrf}});
    assert(result.ok(), await result.text()); return result.json();
  };
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const eid = (await post('/engagements', {name:'Synthetic finding chat '+width})).id;
      const finding = (await post(`/engagements/${eid}/semgrep/bulk`, [{path:'fixture/routes/profile.ts', line:2, message:'Synthetic review', vulnerability_class:'Synthetic routing'}]))[0];
      const root = `/api/engagements/${eid}/semgrep/${finding.id}/remediation`;
      const context = await browser.newContext({storageState:await api.storageState(), viewport:{width,height:1000}});
      const page = await context.newPage(); const errors = []; let sent = 0; let previews = 0;
      page.on('pageerror', e => errors.push(e.message));
      await page.route('**/api/assistant/models', r => r.fulfill({json:{data:[{id:'synthetic-shared-model'}]}}));
      await page.route('**/api/code-scanner/scan-directories', r => r.fulfill({json:[{name:'fixture',file_count:2}]}));
      await page.route('**'+root, async route => {
        if (route.request().method() === 'GET') {
          const response = await route.fetch(); return route.fulfill({json:{...await response.json(),enabled:true}});
        }
        if (route.request().method() === 'POST') {
          const body = route.request().postDataJSON();
          assert.equal(body.question, 'Which endpoint reaches this handler?');
          assert.equal(body.repository, 'fixture');
          assert.equal(body.model, 'synthetic-shared-model');
          assert.equal(body.context_revision, undefined);
          assert.notEqual(body.consent, false);
          sent++;
          if (sent === 1) return route.fulfill({status:502,json:{detail:'Synthetic provider unavailable'}});
          const response = await api.get(root);
          return route.fulfill({json:{...await response.json(),enabled:true,history:[
            {role:'user',content:body.question},
            {role:'assistant',content:'# Route trace\n\n**Affected endpoint:** GET /synthetic/profile (`server.ts:2`).\n\n```bash\nprintf "synthetic complete example"\n```\n\nFinal paragraph retained.',
             truncated:false,lookups:[{tool:'read_file',arguments:{path:'server.ts'}}]}
          ]}});
        }
        await route.continue();
      });
      await page.route('**'+root+'/context', route => {
        previews++;
        return route.fulfill({status:500,json:{detail:'Preview should not be required for normal chat'}});
      });
      await page.goto(`${baseURL}/settings`);
      await page.getByLabel('Chat model', {exact:true}).selectOption('synthetic-shared-model');
      await page.getByRole('button',{name:'Save chat model',exact:true}).click();
      await page.getByText('Chat model saved',{exact:true}).waitFor();
      const savedSettings = await (await api.get('/api/settings')).json();
      assert.equal(savedSettings.assistant_model, 'synthetic-shared-model');
      await page.goto(`${baseURL}/e/${eid}/code-review`);
      await page.getByRole('button',{name:'Semgrep',exact:true}).click();
      await page.getByRole('button').filter({hasText:'Synthetic routing'}).first().click();
      await page.getByRole('button',{name:'Discuss finding with AI'}).click();
      const panel = page.getByRole('region',{name:'Remediation discussion'});
      const send = panel.getByRole('button',{name:'Send',exact:true});
      await panel.getByRole('combobox').selectOption('fixture');
      assert.equal(await panel.getByRole('combobox').count(), 1, 'Only repository selection belongs in chat; model choice belongs in Settings');
      assert.equal(await panel.getByRole('checkbox').count(), 0, 'Normal sending must not require a checkbox');
      assert.equal(await panel.getByRole('button',{name:'Preview context',exact:true}).count(), 0);
      await panel.getByLabel('Your question').fill('Which endpoint reaches this handler?');
      await send.click();
      await panel.getByRole('alert').filter({hasText:'Synthetic provider unavailable'}).waitFor();
      assert.equal(sent, 1, 'One click must send directly to the provider');
      assert.equal(await panel.getByLabel('Your question').inputValue(), 'Which endpoint reaches this handler?');
      await panel.getByLabel('Your question').press('Enter');
      await panel.getByRole('heading',{name:'Route trace',exact:true}).waitFor();
      assert.equal(sent, 2, 'Enter should send the retained draft without confirmation steps');
      assert.equal(previews, 0);
      assert.equal(await panel.getByLabel('Your question').inputValue(),'');
      await panel.locator('strong').filter({hasText:'Affected endpoint:'}).waitFor();
      await panel.locator('pre code').filter({hasText:'synthetic complete example'}).waitFor();
      await panel.getByText('Final paragraph retained.',{exact:true}).waitFor();
      await panel.getByText('Repository lookups (1)',{exact:true}).click();
      await panel.getByText('"path": "server.ts"',{exact:false}).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),false);
      assert.deepEqual(errors,[]);
      await page.screenshot({path:`/tmp/redledger-discussion-${width}.png`,fullPage:true});
      await context.close();
    }
    console.log('Settings model, direct finding chat, retry, Markdown and lookup history passed at 390px and 1440px');
  } finally { await browser.close(); await api.dispose(); }
})().catch(e => {console.error(e);process.exit(1)});
