const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use the isolated synthetic test runner');
const baseURL = process.env.REDLEDGER_TEST_URL;
(async () => {
  const api = await request.newContext({baseURL});
  const login = await api.post('/api/auth/login', {data:{username:'admin',password:process.env.REDLEDGER_TEST_PASSWORD}});
  assert(login.ok());
  const headers = {'X-CSRF-Token':(await login.json()).csrf_token};
  const post = async (path,data) => { const response=await api.post('/api'+path,{data,headers}); assert(response.ok(),await response.text()); return response.json(); };
  assert((await api.patch('/api/settings',{headers,data:{assistant_model:'synthetic-settings-model'}})).ok());
  const browser = await chromium.launch();
  try {
    for (const width of [1440,390]) {
      const eid=(await post('/engagements',{name:'Synthetic separate chats '+width})).id;
      const root=`/api/chat/engagement/${eid}/threads`;
      await post(`/chat/engagement/${eid}`,[{role:'assistant',content:'SYNTHETIC_LEGACY_HISTORY'}]);
      const context=await browser.newContext({storageState:await api.storageState(),viewport:{width,height:1000}});
      const page=await context.newPage(); const errors=[]; const payloads=[]; const imageRequests=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.route('https://synthetic-image.invalid/**',route=>{imageRequests.push(route.request().url());return route.abort();});
      await page.route('**/api/assistant/models',r=>r.fulfill({json:{data:[{id:'synthetic-settings-model'}]}}));
      await page.route('**/api/assistant/engagements/*/chat',async route=>{
        const body=route.request().postDataJSON(); payloads.push(body);
        assert.equal(body.model,'synthetic-settings-model');
        assert(body.thread_id, 'Engagement chat must identify the active conversation');
        if (body.messages.at(-1).content === 'Simulate interrupted reply') {
          return route.fulfill({contentType:'text/event-stream',body:'data: '+JSON.stringify({choices:[{delta:{content:'Synthetic partial answer'}}]})+'\n\ndata: '+JSON.stringify({error:{message:'Synthetic provider interrupted'}})+'\n\n'});
        }
        const answer=body.messages.at(-1).content.includes('route') ? '**Routing reply**\n\n```text\nGET /synthetic\n```' : 'Evidence reply\n\n![Synthetic remote image](https://synthetic-image.invalid/track)';
        await route.fulfill({contentType:'text/event-stream',body:'data: '+JSON.stringify({context_lookup:{tool:'read_record',status:'reading'}})+'\n\ndata: '+JSON.stringify({choices:[{delta:{content:answer}}]})+'\n\ndata: [DONE]\n\n'});
      });
      await page.goto(`${baseURL}/e/${eid}/assistant`);
      await page.getByText('SYNTHETIC_LEGACY_HISTORY',{exact:true}).waitFor();
      assert.equal(await page.getByRole('region',{name:'Current conversation'}).getByRole('combobox').count(),0,'The chat model belongs in Settings');
      await page.getByText(/Engagement context connected/).waitFor();
      const chats=page.getByRole('complementary',{name:'Conversations'});
      const conversation=page.getByRole('region',{name:'Current conversation'});
      const composer=page.getByPlaceholder('Type a message… (Enter to send, Shift+Enter for newline)');
      await chats.getByRole('button',{name:'New chat',exact:true}).click();
      await conversation.getByRole('heading',{name:'New chat',exact:true}).waitFor();
      const routeId=new URL(page.url()).searchParams.get('chat'); assert(routeId);
      await page.getByRole('button',{name:'Rename conversation'}).click();
      await page.getByLabel('Conversation title').fill('Routing topic');
      await conversation.getByRole('button',{name:'Save',exact:true}).click();
      await conversation.getByRole('heading',{name:'Routing topic'}).waitFor();
      await composer.fill('Trace this synthetic route'); await composer.press('Enter');
      await conversation.getByText('Routing reply',{exact:true}).waitFor();
      assert.equal(await conversation.locator('pre code').textContent(),'GET /synthetic');
      await composer.fill('Unsent routing follow-up');
      await chats.getByRole('button',{name:'New chat',exact:true}).click();
      await conversation.getByRole('heading',{name:'New chat',exact:true}).waitFor();
      assert.equal(await composer.inputValue(),'');
      const evidenceId=new URL(page.url()).searchParams.get('chat'); assert.notEqual(evidenceId,routeId);
      await page.getByRole('button',{name:'Rename conversation'}).click();
      await page.getByLabel('Conversation title').fill('Evidence topic');
      await conversation.getByRole('button',{name:'Save',exact:true}).click();
      await conversation.getByRole('heading',{name:'Evidence topic'}).waitFor();
      await composer.fill('Explain synthetic evidence'); await composer.press('Enter');
      await conversation.getByText('Evidence reply',{exact:true}).waitFor();
      assert(!JSON.stringify(payloads.at(-1)).includes('Routing reply'),'A new topic must not send another chat history');
      await composer.fill('Simulate interrupted reply');
      const savedPartial = page.waitForResponse(response => response.request().method() === 'POST' && response.url().endsWith(`/threads/${evidenceId}/messages`));
      await composer.press('Enter');
      await conversation.getByText('Synthetic partial answer',{exact:true}).waitFor();
      await conversation.getByText('Reply interrupted.',{exact:false}).waitFor();
      assert((await savedPartial).ok());
      const partialHistory = await (await api.get(`${root}/${evidenceId}/messages`)).json();
      assert(partialHistory.at(-1).content.includes('Synthetic partial answer'));

      await chats.getByRole('button',{name:'Routing topic',exact:true}).click();
      await conversation.getByText('Routing reply',{exact:true}).waitFor();
      assert.equal(await composer.inputValue(),'Unsent routing follow-up');
      assert.equal(await conversation.getByText('Evidence reply',{exact:true}).count(),0);
      await page.reload();
      await conversation.getByText('Routing reply',{exact:true}).waitFor();
      assert.equal(new URL(page.url()).searchParams.get('chat'),routeId);
      await chats.getByRole('button',{name:'Evidence topic',exact:true}).click();
      await conversation.getByText('Evidence reply',{exact:true}).waitFor();
      await page.getByRole('button',{name:'Delete conversation'}).click();
      await page.getByRole('alertdialog').getByRole('button',{name:'Cancel'}).click();
      await conversation.getByText('Evidence reply',{exact:true}).waitFor();
      await page.getByRole('button',{name:'Delete conversation'}).click();
      await page.getByRole('alertdialog').getByRole('button',{name:'Confirm'}).click();
      await chats.getByRole('button',{name:'Evidence topic',exact:true}).waitFor({state:'detached'});
      assert.equal((await api.get(`${root}/${evidenceId}/messages`)).status(),404);
      const retained=await (await api.get(`${root}/${routeId}/messages`)).json(); assert.equal(retained.length,2);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
      assert.deepEqual(errors,[]);
      assert.deepEqual(imageRequests,[], 'Assistant Markdown must not automatically fetch model-supplied remote images');
      const sendBox = await conversation.getByRole('button', {name:'Send',exact:true}).boundingBox();
      assert(sendBox && sendBox.y + sendBox.height <= 1000, 'Chat composer must fit inside the viewport');
      await page.screenshot({path:`/tmp/redledger-assistant-threads-${width}.png`,fullPage:true});
      await context.close();
    }
    console.log('Separate conversations, legacy history, settings model, drafts, rename, deletion and reload passed at 390px and 1440px');
  } finally {await browser.close();await api.dispose();}
})().catch(e=>{console.error(e);process.exit(1)});
