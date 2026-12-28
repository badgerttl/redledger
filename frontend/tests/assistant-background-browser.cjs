const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
const installRuns = require('./assistant-run-mock.cjs');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use the isolated synthetic test runner');
const baseURL = process.env.REDLEDGER_TEST_URL;
(async () => {
  const api = await request.newContext({baseURL});
  const login = await api.post('/api/auth/login', {data:{username:'admin',password:process.env.REDLEDGER_TEST_PASSWORD}});
  assert(login.ok());
  const headers = {'X-CSRF-Token':(await login.json()).csrf_token};
  const response = await api.post('/api/engagements',{headers,data:{name:'Synthetic parallel assistant'}});
  assert(response.ok()); const eid = (await response.json()).id;
  assert((await api.patch('/api/settings',{headers,data:{assistant_model:'synthetic-background-model'}})).ok());
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({storageState:await api.storageState(),viewport:{width:1440,height:900}});
    const page = await context.newPage(); const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/api/assistant/models',r=>r.fulfill({json:{data:[{id:'synthetic-background-model'}]}}));
    const jobs = await installRuns(page,api,headers);
    // Keep the previous streaming implementation pending to expose its navigation lock.
    await page.route('**/api/assistant/engagements/*/chat',()=>{});
    await page.goto(`${baseURL}/e/${eid}/assistant`);
    const chats=page.getByRole('complementary',{name:'Conversations'});
    const conversation=page.getByRole('region',{name:'Current conversation'});
    const composer=page.getByPlaceholder('Type a message… (Enter to send, Shift+Enter for newline)');
    await chats.getByRole('button',{name:'New chat',exact:true}).first().click();
    await composer.fill('First synthetic pending question'); await composer.press('Enter');
    await conversation.locator('p').filter({hasText:/^First synthetic pending question$/}).waitFor();
    const firstId = new URL(page.url()).searchParams.get('chat');
    await page.setViewportSize({width:390,height:640});
    if (await page.getByRole('button',{name:'Close navigation overlay',exact:true}).count()) {
      await page.getByRole('button',{name:'Close navigation',exact:true}).click();
    }
    // The primary sidebar animates offscreen when crossing the desktop breakpoint.
    await page.waitForTimeout(500);
    const visibleTopic = await chats.locator('button[aria-current="page"]').evaluate(el=>{
      const button = el.getBoundingClientRect();
      const strip = el.parentElement.getBoundingClientRect();
      return {
        width:Math.min(button.right,strip.right,innerWidth)-Math.max(button.left,strip.left,0),
        height:Math.min(button.bottom,strip.bottom,innerHeight)-Math.max(button.top,strip.top,0),
      };
    });
    assert(visibleTopic.width >= 48 && visibleTopic.height > 0, 'The active topic must remain visibly accessible in the narrow conversation strip while a reply is pending');
    await conversation.getByRole('button',{name:'Stop',exact:true}).waitFor();
    const pendingLayout = await page.locator('#main-content').evaluate(el=>({height:el.clientHeight,scroll:el.scrollHeight,width:el.clientWidth,scrollWidth:el.scrollWidth}));
    assert(pendingLayout.scroll <= pendingLayout.height + 1, 'Pending replies must not make the outer window scroll');
    assert(pendingLayout.scrollWidth <= pendingLayout.width + 1, 'Pending replies must not overflow horizontally');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    const pendingComposer = await composer.boundingBox();
    assert(pendingComposer && pendingComposer.y >= 0 && pendingComposer.y + pendingComposer.height <= 640, 'Pending reply composer stays visible at 390×640');
    const pendingStop = await conversation.getByRole('button',{name:'Stop',exact:true}).boundingBox();
    assert(pendingStop && pendingStop.y + pendingStop.height <= 640, 'Stop control stays visible while a narrow-screen reply is pending');
    await page.screenshot({path:'/tmp/redledger-assistant-background-pending-390-640.png',fullPage:true});
    await page.setViewportSize({width:1440,height:900});
    assert(await chats.getByRole('button',{name:'New chat',exact:true}).first().isEnabled(), 'New chat must remain available while another conversation generates');
    await chats.getByRole('button',{name:'New chat',exact:true}).first().click();
    await page.waitForURL(url => url.searchParams.get('chat') !== firstId && !!url.searchParams.get('chat'));
    await conversation.getByRole('heading',{name:'New chat',exact:true}).waitFor();
    const secondId = new URL(page.url()).searchParams.get('chat'); assert.notEqual(firstId,secondId);
    await composer.fill('Second synthetic pending question'); await composer.press('Enter');
    await conversation.locator('p').filter({hasText:/^Second synthetic pending question$/}).waitFor();
    await page.waitForFunction(()=>document.querySelector('[aria-label="Stop generating"]') || document.body.textContent.includes('Stop'));
    assert.equal(jobs.runs.size,2);
    // Leaving the whole page must not cancel either job or lose the saved questions.
    await page.goto(`${baseURL}/e/${eid}/findings`);
    assert.deepEqual(jobs.cancellations,[]);
    await jobs.complete(secondId,'Second answer arrived first');
    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${firstId}`);
    await conversation.locator('p').filter({hasText:/^First synthetic pending question$/}).waitFor();
    await page.reload();
    await conversation.locator('p').filter({hasText:/^First synthetic pending question$/}).waitFor();
    await jobs.complete(firstId,'First answer arrived second');
    await conversation.getByText('First answer arrived second',{exact:true}).waitFor();
    assert.equal(await conversation.getByText('Second answer arrived first',{exact:true}).count(),0);
    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${secondId}`);
    await conversation.getByText('Second answer arrived first',{exact:true}).waitFor();
    assert.equal(await conversation.getByText('First answer arrived second',{exact:true}).count(),0);
    // A cancellation applies only to its own thread, even when another is pending.
    await composer.fill('Second conversation cancel check'); await composer.press('Enter');
    await conversation.locator('p').filter({hasText:/^Second conversation cancel check$/}).waitFor();
    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${firstId}`);
    await composer.fill('First conversation continues'); await composer.press('Enter');
    await conversation.locator('p').filter({hasText:/^First conversation continues$/}).waitFor();
    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${secondId}`);
    const cancelled = page.waitForResponse(r => r.url().endsWith('/cancel') && r.request().method() === 'POST');
    await conversation.getByRole('button',{name:/Stop/}).click();
    assert((await cancelled).ok());
    assert.deepEqual(jobs.cancellations,[secondId]);
    assert.equal(jobs.runs.get(firstId).status,'running');
    await jobs.complete(firstId,'Independent reply after cancellation');
    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${firstId}`);
    await conversation.getByText('Independent reply after cancellation',{exact:true}).waitFor();
    const history=await (await api.get(`/api/chat/engagement/${eid}/threads/${firstId}/messages`)).json();
    assert.equal(history.filter(m=>m.content==='First synthetic pending question').length,1);
    assert.equal(history.filter(m=>m.content==='First answer arrived second').length,1);
    assert.equal(await conversation.locator('p').filter({hasText:/^First synthetic pending question$/}).count(),1);
    assert.deepEqual(errors,[]);
    await page.screenshot({path:'/tmp/redledger-assistant-background-desktop.png',fullPage:true});
    console.log('Assistant background navigation, refresh, concurrent out-of-order replies, durable history and scoped cancellation passed');
    await context.close();
  } finally {await browser.close();await api.dispose();}
})().catch(e=>{console.error(e);process.exit(1)});
