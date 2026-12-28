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
      const page = await context.newPage(); const errors = []; let sent = 0;
      page.on('pageerror', e => errors.push(e.message));
      await page.route('**/api/assistant/models', r => r.fulfill({json:{data:[{id:'synthetic-model'}]}}));
      await page.route('**/api/code-scanner/scan-directories', r => r.fulfill({json:[{name:'fixture',file_count:2}]}));
      await page.route('**'+root, async route => {
        if (route.request().method() === 'GET') {
          const response = await route.fetch(); return route.fulfill({json:{...await response.json(),enabled:true}});
        }
        if (route.request().method() === 'POST') {
          const body = route.request().postDataJSON();
          assert.equal(body.question, 'Which endpoint reaches this handler?');
          assert.equal(body.repository, 'fixture'); assert(body.consent); assert.equal(body.context_revision,'synthetic-preview');
          sent++;
          if (sent === 1) return route.fulfill({status:502,json:{detail:'Synthetic provider unavailable'}});
          const response = await api.get(root);
          return route.fulfill({json:{...await response.json(),enabled:true,history:[{role:'user',content:body.question},{role:'assistant',content:'GET /synthetic/profile (server.ts:2)',lookups:[{tool:'read_file',arguments:{path:'server.ts'}}]}]}});
        }
        await route.continue();
      });
      await page.route('**'+root+'/context', route => route.fulfill({json:{context:'Finding: routes/profile.ts:2\nexport function profile() {}\nPaths: routes/profile.ts, server.ts',context_revision:'synthetic-preview',files:['routes/profile.ts','server.ts'],excluded:[],repository_access:true}}));
      await page.goto(`${baseURL}/e/${eid}/code-review`);
      await page.getByRole('button',{name:'Semgrep',exact:true}).click();
      await page.getByRole('button').filter({hasText:'Synthetic routing'}).first().click();
      await page.getByRole('button',{name:'Discuss finding with AI'}).click();
      const panel = page.getByRole('region',{name:'Remediation discussion'});
      const send = panel.getByRole('button',{name:'Send question'});
      const modelPicker = panel.getByRole('combobox').nth(0);
      await modelPicker.waitFor();
      await send.click();
      assert(await modelPicker.evaluate(el => el === document.activeElement), 'Missing model should focus the model picker');
      await panel.getByText('Select a model to continue.', {exact:true}).waitFor();
      await modelPicker.selectOption('synthetic-model');
      await send.click();
      assert(await panel.getByLabel('Your question').evaluate(el => el === document.activeElement), 'Missing question should focus the input');
      assert.equal(sent, 0);
      await panel.getByRole('combobox').nth(1).selectOption('fixture');
      await panel.getByLabel('Your question').fill('Which endpoint reaches this handler?');
      console.log('After choosing a model and entering a question: Send disabled =', await send.isDisabled());
      assert(!(await send.isDisabled()), 'Send must guide the user through missing context confirmation instead of doing nothing');
      await send.click();
      await panel.getByText('Review the context and confirm sharing, then send your question.', {exact:true}).waitFor();
      assert.equal(sent, 0, 'Preparing context must not contact the provider');
      await panel.getByRole('checkbox').check();
      await panel.getByLabel('Your question').fill('Changed question');
      assert(!(await panel.getByRole('checkbox').isChecked()), 'Editing the question must reset consent');
      await send.click();
      assert.equal(sent, 0, 'Sending without renewed consent must not contact the provider');
      await panel.getByLabel('Your question').fill('Which endpoint reaches this handler?');
      await panel.getByRole('checkbox').check(); await send.click();
      await panel.getByRole('alert').filter({hasText:'Synthetic provider unavailable'}).waitFor();
      assert.equal(await panel.getByLabel('Your question').inputValue(), 'Which endpoint reaches this handler?');
      await panel.getByRole('checkbox').check(); await send.click();
      await panel.getByText('GET /synthetic/profile (server.ts:2)',{exact:true}).waitFor();
      assert.equal(await panel.getByLabel('Your question').inputValue(),'');
      await panel.getByText('Repository lookups (1)',{exact:true}).click();
      await panel.getByText('"path": "server.ts"',{exact:false}).waitFor();
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth),false);
      assert.deepEqual(errors,[]);
      await page.screenshot({path:`/tmp/redledger-discussion-${width}.png`,fullPage:true});
      await context.close();
    }
    console.log('Free-form finding chat, consent, retry and lookups passed at 390px and 1440px');
  } finally { await browser.close(); await api.dispose(); }
})().catch(e => {console.error(e);process.exit(1)});
