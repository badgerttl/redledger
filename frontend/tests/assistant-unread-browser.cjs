const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');
if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) throw new Error('Use the isolated synthetic test runner');
const baseURL = process.env.REDLEDGER_TEST_URL;
(async () => {
  const api = await request.newContext({baseURL});
  const login = await api.post('/api/auth/login',{data:{username:'admin',password:process.env.REDLEDGER_TEST_PASSWORD}});
  assert(login.ok()); const headers={'X-CSRF-Token':(await login.json()).csrf_token};
  const post = async (path,data) => {const r=await api.post('/api'+path,{headers,data});assert(r.ok(),await r.text());return r.json();};
  const eid=(await post('/engagements',{name:'Synthetic unread conversations'})).id;
  const root=`/chat/engagement/${eid}/threads`;
  const first=await post(root,{title:'Synthetic first topic'});
  const second=await post(root,{title:'Synthetic second topic with a deliberately long conversation title'});
  const waiting=await post(root,{title:'Synthetic pending topic'});
  const append=(thread,content,role='assistant')=>post(`${root}/${thread.id}/messages`,[{role,content}]);
  const states=async()=>{const r=await api.get('/api'+root);assert(r.ok());return r.json();};
  const waitCounts=async expected=>{
    let rows;
    for(let attempt=0;attempt<120;attempt++) {
      rows=await states();
      if(Object.entries(expected).every(([id,count])=>rows.find(r=>r.id===id)?.unread_count===count)) return rows;
      await new Promise(resolve=>setTimeout(resolve,100));
    }
    assert.fail('Unexpected unread counts: '+JSON.stringify(rows.map(r=>({id:r.id,unread:r.unread_count}))));
  };
  const browser=await chromium.launch();
  try {
    const context=await browser.newContext({storageState:await api.storageState(),viewport:{width:1440,height:900}});
    await context.addInitScript(()=>{
      window.__syntheticVisibility='visible';
      Object.defineProperty(document,'visibilityState',{configurable:true,get:()=>window.__syntheticVisibility});
      Object.defineProperty(document,'hidden',{configurable:true,get:()=>window.__syntheticVisibility==='hidden'});
    });
    const page=await context.newPage(); const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.route('**/api/assistant/models',r=>r.fulfill({json:{data:[{id:'synthetic-unread-model'}]}}));
    await page.goto(`${baseURL}/e/${eid}/findings`);
    await append(waiting,'Synthetic unanswered question','user');
    await append(first,'Synthetic first unread answer');
    await append(second,'Synthetic second unread answer');
    const navigation=page.getByRole('link',{name:/^Assistant/});
    const navBadge=navigation.locator('[aria-label*="unread"]');
    await navBadge.waitFor({timeout:10000});
    await page.waitForFunction(()=>document.querySelector('a[aria-label="Assistant"] [aria-label*="unread"]')?.textContent.trim()==='2');
    assert.equal((await navBadge.textContent()).trim(),'2','Navigation counts unread replies while outside Assistant');
    await waitCounts({[first.id]:1,[second.id]:1,[waiting.id]:0});
    await page.reload();
    await navBadge.waitFor();
    await page.waitForFunction(()=>document.querySelector('a[aria-label="Assistant"] [aria-label*="unread"]')?.textContent.trim()==='2');
    assert.equal((await navBadge.textContent()).trim(),'2','Unread indicators survive reload');

    await page.goto(`${baseURL}/e/${eid}/assistant?chat=${first.id}`);
    const conversation=page.getByRole('region',{name:'Current conversation'});
    const chats=page.getByRole('complementary',{name:'Conversations'});
    await conversation.getByText('Synthetic first unread answer',{exact:true}).waitFor();
    await waitCounts({[first.id]:0,[second.id]:1});
    await chats.getByRole('button',{name:/Synthetic second topic/}).locator('[aria-label*="unread"]').waitFor();
    await chats.getByRole('button',{name:/Synthetic first topic/}).locator('[aria-label*="unread"]').waitFor({state:'detached'});

    // A hidden browser tab must not consume an answer the user has not seen.
    await page.evaluate(()=>{window.__syntheticVisibility='hidden';document.dispatchEvent(new Event('visibilitychange'));});
    await append(first,'Synthetic answer arriving in hidden tab');
    await waitCounts({[first.id]:1,[second.id]:1});
    await page.waitForTimeout(5500);
    await waitCounts({[first.id]:1,[second.id]:1});
    await page.evaluate(()=>{window.__syntheticVisibility='visible';document.dispatchEvent(new Event('visibilitychange'));});
    await conversation.getByText('Synthetic answer arriving in hidden tab',{exact:true}).waitFor();
    await waitCounts({[first.id]:0,[second.id]:1});

    await page.setViewportSize({width:390,height:640});
    await page.waitForTimeout(500);
    if(await page.getByRole('button',{name:'Close navigation overlay',exact:true}).count()) {
      await page.getByRole('button',{name:'Close navigation',exact:true}).click();
      await page.waitForTimeout(500);
    }
    const secondButton=chats.getByRole('button',{name:/Synthetic second topic/});
    await secondButton.scrollIntoViewIfNeeded();
    const badge=secondButton.locator('[aria-label*="unread"]');
    const badgeBox=await badge.boundingBox();
    assert(badgeBox && badgeBox.width>0 && badgeBox.x>=0 && badgeBox.x+badgeBox.width<=390,'Unread badge remains visible on narrow screens');
    const clipping=await badge.evaluate(el=>{
      const badge=el.getBoundingClientRect();
      const button=el.closest('button').getBoundingClientRect();
      const strip=el.closest('button').parentElement.getBoundingClientRect();
      return {left:Math.max(button.left,strip.left,0),right:Math.min(button.right,strip.right,innerWidth),badgeLeft:badge.left,badgeRight:badge.right};
    });
    assert(clipping.badgeLeft>=clipping.left-1 && clipping.badgeRight<=clipping.right+1,'Long titles cannot clip the unread badge out of the conversation strip');
    await page.screenshot({path:'/tmp/redledger-assistant-unread-390.png',fullPage:true});
    await secondButton.click();
    await conversation.getByText('Synthetic second unread answer',{exact:true}).waitFor();
    await waitCounts({[first.id]:0,[second.id]:0,[waiting.id]:0});
    await navBadge.waitFor({state:'detached'});
    await page.reload();
    await conversation.getByText('Synthetic second unread answer',{exact:true}).waitFor();
    assert.equal(await navBadge.count(),0,'Read state survives reload');
    await append(second,'Synthetic visible conversation answer');
    await conversation.getByText('Synthetic visible conversation answer',{exact:true}).waitFor();
    await waitCounts({[second.id]:0});
    await append(second,Array.from({length:60},(_,index)=>`Synthetic reading history paragraph ${index+1}.`).join('\n\n'));
    await conversation.getByText('Synthetic reading history paragraph 60.',{exact:true}).waitFor();
    await waitCounts({[second.id]:0});
    const messages=conversation.locator('[class*="overflow-y-auto"]').first();
    await messages.evaluate(el=>{el.scrollTop=0;el.dispatchEvent(new Event('scroll'));});
    await append(second,'Synthetic answer below the reading position');
    await conversation.getByText('Synthetic answer below the reading position',{exact:true}).waitFor();
    await page.waitForTimeout(1000);
    await waitCounts({[second.id]:1});
    await messages.evaluate(el=>{el.scrollTop=el.scrollHeight;el.dispatchEvent(new Event('scroll'));});
    await waitCounts({[second.id]:0});
    assert.deepEqual(errors,[]);
    console.log('Assistant unread navigation counts, persisted read state, separate topics, hidden tabs, reading position and narrow badges passed');
    await context.close();
  } finally {await browser.close();await api.dispose();}
})().catch(e=>{console.error(e);process.exit(1)});
