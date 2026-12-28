// Synthetic background provider used by browser tests; real chat history APIs persist messages.
module.exports = async function installRuns(page, api, headers, onStart = async () => {}) {
  const runs = new Map();
  const payloads = [];
  const cancellations = [];
  let sequence = 0;
  const append = async (eid, tid, messages) => {
    const response = await api.post(`/api/chat/engagement/${eid}/threads/${tid}/messages`, {headers, data: messages});
    if (!response.ok()) throw new Error(await response.text());
    return response.json();
  };
  const complete = async (tid, content, status = 'completed', error = null) => {
    const run = runs.get(tid);
    const [message] = await append(run.engagement_id, tid, [{role:'assistant', content}]);
    Object.assign(run, {content, status, error, assistant_message_id:message.id});
    return run;
  };
  await page.route('**/api/chat/engagement/*/threads/*/messages', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const tid = new URL(route.request().url()).pathname.split('/').at(-2);
    const response = await route.fetch();
    if (!response.ok()) return route.fulfill({response});
    const messages = await response.json();
    const run = runs.get(tid);
    if (run && run.assistant_message_id < 0) messages.push({id:run.assistant_message_id, role:'assistant', content:run.content});
    return route.fulfill({response, json:messages});
  });
  await page.route('**/api/assistant/engagements/*/threads/*/runs**', async route => {
    const path = new URL(route.request().url()).pathname;
    const match = path.match(/\/engagements\/(\d+)\/threads\/([^/]+)\/runs(?:\/(.*))?$/);
    if (!match) return route.continue();
    const [, eid, tid, action] = match;
    if (route.request().method() === 'GET') return route.fulfill({json:runs.get(tid) || null});
    if (action?.endsWith('/cancel')) {
      cancellations.push(tid);
      const run = await complete(tid, runs.get(tid).content, 'cancelled');
      return route.fulfill({json:run});
    }
    const body = route.request().postDataJSON();
    payloads.push({...body, thread_id:tid});
    const [user] = await append(eid, tid, [{role:'user', content:body.messages.at(-1).content}]);
    const run = {id:`synthetic-run-${++sequence}`, engagement_id:Number(eid), thread_id:tid,
      status:'running', content:'', error:null, lookup:null, user_message_id:user.id, assistant_message_id:-sequence};
    runs.set(tid, run);
    await onStart(body, run, complete);
    return route.fulfill({status:201, json:run});
  });
  return {runs, payloads, cancellations, complete};
};
