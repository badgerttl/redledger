const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1') throw new Error('Use isolated synthetic runner');
(async () => {
  const baseURL = process.env.REDLEDGER_TEST_URL;
  const api = await request.newContext({baseURL});
  const login = await api.post('/api/auth/login', {data:{username:'admin',password:process.env.REDLEDGER_TEST_PASSWORD}});
  const headers = {'X-CSRF-Token':(await login.json()).csrf_token};
  const post = async (path,data) => {const r = await api.post('/api'+path,{data,headers});assert(r.ok(),await r.text());return r.json();};
  await api.patch('/api/settings',{data:{assistant_model:'synthetic-model'},headers});
  const engagement = await post('/engagements',{name:'Synthetic viewport layout'});
  const root = `/chat/engagement/${engagement.id}/threads`;
  const thread = await post(root,{title:'Synthetic long discussion'});
  await post(`${root}/${thread.id}/messages`,[{role:'assistant',content:Array.from({length:100},(_,i)=>`Paragraph ${i+1}: synthetic conversation content.\n`).join('\n')}]);
  for(let i=0;i<16;i++) await post(root,{title:'Synthetic topic '+i});
  const browser = await chromium.launch();
  try {
    for(const [width,height] of [[1440,900],[1280,600],[390,844],[390,640]]) {
      const context = await browser.newContext({storageState:await api.storageState(),viewport:{width,height}});
      const page = await context.newPage();
      await page.route('**/api/assistant/models',r=>r.fulfill({json:{data:[{id:'synthetic-model'}]}}));
      await page.goto(`${baseURL}/e/${engagement.id}/assistant?chat=${thread.id}`);
      const conversation = page.getByRole('region',{name:'Current conversation'});
      await conversation.getByText('Paragraph 100:',{exact:false}).waitFor();
      const metrics = await page.locator('#main-content').evaluate(el=>({height:el.clientHeight,scroll:el.scrollHeight,top:el.scrollTop}));
      console.log(width,height,'outer main',metrics);
      assert(metrics.scroll <= metrics.height + 1, 'Only the conversation and chat list should scroll, not the main window');
      const send = await conversation.getByRole('button',{name:'Send',exact:true}).boundingBox();
      assert(send && send.y >= 0 && send.y + send.height <= height,'Composer must stay in view');
      const messages = conversation.locator('[class*="overflow-y-auto"]').first();
      const box = await messages.boundingBox(); assert(box.height >= 80,'Conversation must retain usable reading space');
      const scrollable = await messages.evaluate(el=>{el.scrollTop=0;return el.scrollHeight>el.clientHeight;});
      assert(scrollable,'Long messages must scroll inside the conversation');
      await messages.hover(); await page.mouse.wheel(0,500); await page.waitForTimeout(100);
      assert(await messages.evaluate(el=>el.scrollTop>0));
      assert.equal(await page.locator('#main-content').evaluate(el=>el.scrollTop),0);
      await page.screenshot({path:`/tmp/redledger-assistant-layout-${width}-${height}.png`});
      await context.close();
    }
    console.log('Assistant outer-scroll and pinned composer checks passed');
  } finally {await browser.close();await api.dispose();}
})().catch(e=>{console.error(e);process.exit(1)});
