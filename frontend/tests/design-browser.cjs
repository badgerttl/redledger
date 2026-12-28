// Visual/accessibility acceptance only; deeper workflows live in the other browser suites.
const assert = require('node:assert/strict');
const { chromium, request } = require('playwright');

if (process.env.REDLEDGER_SYNTHETIC_TESTS !== '1' || !process.env.REDLEDGER_TEST_PASSWORD) {
  throw new Error('Use an explicitly isolated synthetic server and password');
}
const baseURL = process.env.REDLEDGER_TEST_URL || 'http://127.0.0.1:8765';
assert(['127.0.0.1', 'localhost', '[::1]'].includes(new URL(baseURL).hostname), 'Design fixtures require a loopback synthetic server');
const password = process.env.REDLEDGER_TEST_PASSWORD;
const image = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAACgAAAAeCAIAAADRv8uKAAAAKklEQVR4nO3NMQEAAAgDILV/51nBzwcK0Enqw7ysYrFYLBaLxWKxWCw+WROiAzmaldhuAAAAAElFTkSuQmCC', 'base64');

async function noOverflow(page, label) {
  const result = await page.evaluate(() => ({
    viewport: innerWidth, document: document.documentElement.scrollWidth,
    body: document.body.scrollWidth,
    main: document.querySelector('#main-content') && {
      width: document.querySelector('#main-content').clientWidth,
      scroll: document.querySelector('#main-content').scrollWidth,
    },
  }));
  assert(result.document <= result.viewport + 1 && result.body <= result.viewport + 1,
    `${label}: document overflow ${JSON.stringify(result)}`);
  assert(!result.main || result.main.scroll <= result.main.width + 1,
    `${label}: main content overflow ${JSON.stringify(result)}`);
}

async function controlsUnobscured(page, label) {
  const hidden = await page.evaluate(() => {
    const main = document.querySelector('#main-content');
    const viewport = main?.getBoundingClientRect();
    return [...document.querySelectorAll('header button, header a, #main-content button, #main-content input, #main-content select')]
      .filter(element => !element.disabled && !element.closest('[inert]'))
      .flatMap(element => {
        const rect = element.getBoundingClientRect();
        if (rect.width < 2 || rect.height < 2 || rect.top < 0 || rect.bottom > innerHeight || rect.left < 0 || rect.right > innerWidth) return [];
        if (main?.contains(element) && (rect.top < viewport.top || rect.bottom > viewport.bottom)) return [];
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        if (hit && (element === hit || element.contains(hit))) return [];
        // Closed disclosures and controls clipped by their own scrollable panels are not visible controls.
        if (!element.checkVisibility({ checkVisibilityCSS: true })) return [];
        let parent = element.parentElement;
        while (parent && parent !== document.body) {
          const style = getComputedStyle(parent), bounds = parent.getBoundingClientRect();
          if (/(auto|scroll|hidden|clip)/.test(style.overflow + style.overflowX + style.overflowY) &&
              (rect.left + rect.width / 2 < bounds.left || rect.left + rect.width / 2 > bounds.right ||
               rect.top + rect.height / 2 < bounds.top || rect.top + rect.height / 2 > bounds.bottom)) return [];
          parent = parent.parentElement;
        }
        return [element.getAttribute('aria-label') || element.getAttribute('title') || element.textContent.trim().slice(0, 60) || element.tagName];
      });
  });
  assert.deepEqual(hidden, [], `${label}: visible controls are overlapped`);
}

async function screenshot(page, name, mode, width) {
  await page.screenshot({ path: `/tmp/redledger-design-${name}-${mode}-${width}.png`, fullPage: true });
}

async function contrastChecks(page, label, dark) {
  const result = await page.evaluate(() => {
    const rgb = value => value.trim().startsWith('#')
      ? value.trim().slice(1).match(/.{2}/g).map(channel => parseInt(channel, 16))
      : value.match(/[\d.]+/g).slice(0, 3).map(Number);
    const luminance = value => rgb(value).map(channel => {
      const normalized = channel / 255;
      return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
    }).reduce((sum, channel, index) => sum + channel * [0.2126, 0.7152, 0.0722][index], 0);
    const contrast = (foreground, background) => {
      const light = luminance(foreground), dark = luminance(background);
      return (Math.max(light, dark) + 0.05) / (Math.min(light, dark) + 0.05);
    };
    const button = document.querySelector('#main-content .btn-primary');
    if (!button) throw new Error('No primary control available to measure contrast');
    const style = getComputedStyle(button), root = getComputedStyle(document.documentElement);
    return {
      primary: contrast(style.color, style.backgroundColor),
      mutedBody: contrast(root.getPropertyValue('--color-text-muted'), root.getPropertyValue('--color-body')),
    };
  });
  assert(result.primary >= 4.5, `${label}: primary button contrast ${result.primary.toFixed(2)}:1 is below 4.5:1`);
  if (dark) assert(result.mutedBody >= 4.5, `${label}: muted dark text contrast ${result.mutedBody.toFixed(2)}:1 is below 4.5:1`);
}

(async () => {
  const api = await request.newContext({ baseURL });
  const login = await api.post('/api/auth/login', { data: { username: 'admin', password } });
  assert(login.ok());
  const csrf = (await login.json()).csrf_token;
  const post = async (path, data) => {
    const result = await api.post('/api' + path, { data, headers: { 'X-CSRF-Token': csrf } });
    assert(result.ok(), await result.text()); return result.json();
  };
  const engagement = await post('/engagements', {
    name: 'Synthetic design review', client_name: 'Northstar Example Company',
    start_date: '2027-01-04', end_date: '2027-01-15',
    in_scope: 'Synthetic customer portal and reporting API under example.invalid.',
    description: 'Demonstration engagement for interface review; no real systems or records.',
  });
  const empty = await post('/engagements', { name: 'Synthetic empty workspace' });
  const asset = await post(`/engagements/${engagement.id}/assets`, { name: 'Synthetic customer portal', asset_type: 'web_page', target: 'https://portal.example.invalid' });
  const finding = await post(`/engagements/${engagement.id}/findings`, {
    title: 'Assign an owner to export approval', severity: 'High', status: 'reported', asset_ids: [asset.id],
    description: 'The synthetic workflow does not identify an approval owner.',
    impact: 'Review decisions may be inconsistent.', remediation: 'Assign an accountable owner and retain each approval decision.',
    remediation_owner: 'Platform team', due_date: '2027-01-12', ticket_reference: 'DEMO-104',
  });
  await post(`/engagements/${engagement.id}/findings`, { title: 'Record evidence capture context', severity: 'Low', status: 'remediated' });
  await post(`/engagements/${engagement.id}/activity-log`, { action: 'Synthetic evidence reviewed', target: 'Customer portal', phase: 'reporting', notes: 'Demonstration only.' });
  const uploaded = await api.post(`/api/findings/${finding.id}/screenshots`, {
    headers: { 'X-CSRF-Token': csrf }, multipart: { file: { name: 'synthetic-design-evidence.png', mimeType: 'image/png', buffer: image }, caption: 'Synthetic approval evidence' },
  });
  assert(uploaded.ok(), await uploaded.text());
  await post(`/engagements/${engagement.id}/report`, {});
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      for (const mode of ['dark', 'light']) {
        const context = await browser.newContext({ viewport: { width, height: 1000 }, reducedMotion: 'reduce' });
        await context.addInitScript(({ mode }) => {
          if (!localStorage.getItem('theme')) localStorage.setItem('theme', mode);
          if (!localStorage.getItem('colorTheme')) localStorage.setItem('colorTheme', 'crimson');
        }, { mode });
        const page = await context.newPage();
        const errors = [], externalFonts = [];
        page.on('pageerror', error => errors.push(error.message));
        page.on('request', request => { if (/^https:\/\/(fonts\.googleapis\.com|fonts\.gstatic\.com)\//.test(request.url())) externalFonts.push(request.url()); });
        let releaseMethods;
        const methodsGate = new Promise(resolve => { releaseMethods = resolve; });
        await page.route('**/api/auth/methods', async route => { await methodsGate; await route.continue(); });
        await page.goto(`${baseURL}/e/${engagement.id}`);
        const username = page.getByLabel('Username', { exact: true });
        const passwordInput = page.getByLabel('Password', { exact: true });
        const submit = page.getByRole('button', { name: 'Sign in', exact: true });
        await username.waitFor(); assert(await submit.isDisabled(), 'Sign-in must be disabled until methods load');
        releaseMethods();
        await page.waitForFunction(() => [...document.querySelectorAll('button')].some(button => button.textContent.trim() === 'Sign in' && !button.disabled));
        await username.fill('admin'); await username.focus(); await page.keyboard.press('Tab');
        assert(await passwordInput.evaluate(element => element === document.activeElement));
        assert(await passwordInput.evaluate(element => {
          const style = getComputedStyle(element);
          return element.matches(':focus-visible') && (parseFloat(style.outlineWidth) > 0 || style.boxShadow !== 'none');
        }), 'Keyboard focus must be visible');
        await noOverflow(page, `sign-in ${mode}/${width}`);
        await screenshot(page, 'signin', mode, width);
        await passwordInput.fill(password); await passwordInput.press('Enter');
        await page.getByRole('heading', { name: engagement.name, exact: true }).waitFor();
        await page.getByRole('heading', { name: 'Report readiness', exact: true }).waitFor();
        assert(await page.getByRole('banner').count() >= 1, 'Workspace header must be a semantic banner');
        const skip = page.getByRole('link', { name: 'Skip to content', exact: true });
        await skip.focus(); await page.keyboard.press('Enter');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'main-content');
        if (width < 768) {
          const open = page.getByRole('button', { name: 'Open navigation', exact: true });
          const panelId = await open.getAttribute('aria-controls');
          await open.click();
          const panel = page.locator('#' + panelId);
          await panel.locator('button, a, select').first().waitFor();
          const eligible = 'button:not([disabled]), a[href], select:not([disabled])';
          const edge = last => panel.evaluate((element, { eligible, last }) => {
            const controls = [...element.querySelectorAll(eligible)].filter(control => control.getClientRects().length && control.checkVisibility());
            (last ? controls.at(-1) : controls[0]).focus();
          }, { eligible, last });
          await edge(true); await page.keyboard.press('Tab');
          assert(await panel.evaluate((element, eligible) => document.activeElement === [...element.querySelectorAll(eligible)].filter(control => control.getClientRects().length && control.checkVisibility())[0], eligible), 'Mobile focus trap must wrap forward');
          await page.keyboard.press('Shift+Tab');
          assert(await panel.evaluate((element, eligible) => document.activeElement === [...element.querySelectorAll(eligible)].filter(control => control.getClientRects().length && control.checkVisibility()).at(-1), eligible), 'Mobile focus trap must wrap backward');
          await page.keyboard.press('Escape');
          assert(await open.evaluate(element => element === document.activeElement), 'Escape must return focus to menu trigger');
        } else {
          await page.getByRole('button', { name: 'Collapse navigation', exact: true }).click();
          await page.getByRole('link', { name: 'Scope', exact: true }).waitFor();
          await page.getByRole('button', { name: 'Expand navigation', exact: true }).click();
        }
        await controlsUnobscured(page, `dashboard ${mode}/${width}`);
        await noOverflow(page, `dashboard ${mode}/${width}`);
        await screenshot(page, 'dashboard', mode, width);

        await page.goto(`${baseURL}/settings`);
        await page.getByRole('heading', { name: 'Appearance', exact: true }).waitFor();
        const accents = [];
        for (const [name, value] of [['Crimson', 'crimson'], ['Blue', 'blue'], ['Green', 'green'], ['Slate', 'slate']]) {
          await page.getByRole('button', { name, exact: true }).click();
          assert.equal(await page.evaluate(() => localStorage.getItem('colorTheme')), value);
          accents.push(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim()));
          await contrastChecks(page, `${name}/${mode}/${width}`, mode === 'dark');
          await controlsUnobscured(page, `accent ${name}/${width}`);
        }
        assert.equal(new Set(accents).size, 4, 'All supported accent presets must remain distinct');
        await page.reload();
        assert.equal(await page.evaluate(() => localStorage.getItem('colorTheme')), 'slate');
        assert.equal(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim()), accents[3]);
        await page.getByRole('button', { name: `Switch to ${mode === 'dark' ? 'light' : 'dark'} mode`, exact: true }).click();
        await page.reload();
        assert.equal(await page.evaluate(() => document.documentElement.classList.contains('dark')), mode !== 'dark');
        await page.getByRole('button', { name: `Switch to ${mode} mode`, exact: true }).click();
        await page.getByRole('button', { name: 'Crimson', exact: true }).click();
        const decrease = page.getByTitle('Decrease font size', { exact: true });
        const increase = page.getByTitle('Increase font size', { exact: true });
        assert(await decrease.isDisabled());
        for (let index = 0; index < 5; index++) await increase.click();
        assert(await increase.isDisabled());
        await page.reload();
        await page.getByRole('heading', { name: 'Appearance', exact: true }).waitFor();
        assert.equal(await page.evaluate(() => localStorage.getItem('fontSizeStep')), '5');
        await noOverflow(page, `150% customization ${mode}/${width}`);
        await controlsUnobscured(page, `150% customization ${mode}/${width}`);
        await screenshot(page, 'large-text', mode, width);
        for (let index = 0; index < 5; index++) await decrease.click();

        await page.goto(`${baseURL}/e/${engagement.id}/findings`);
        await page.getByRole('button', { name: finding.title, exact: true }).click();
        await page.getByRole('complementary', { name: 'Finding workspace', exact: true }).getByRole('heading', { name: finding.title, exact: true }).waitFor();
        await noOverflow(page, `findings ${mode}/${width}`);
        await controlsUnobscured(page, `findings ${mode}/${width}`);
        await screenshot(page, 'findings', mode, width);
        await page.goto(`${baseURL}/e/${engagement.id}/evidence`);
        await page.getByRole('button', { name: /Synthetic approval evidence.*Original/ }).click();
        await page.getByRole('region', { name: 'Evidence details' }).waitFor();
        await noOverflow(page, `evidence ${mode}/${width}`);
        await controlsUnobscured(page, `evidence ${mode}/${width}`);
        await screenshot(page, 'evidence', mode, width);
        await page.goto(`${baseURL}/e/${engagement.id}/report`);
        await page.getByLabel('Version history', { exact: true }).waitFor();
        await noOverflow(page, `report ${mode}/${width}`);
        await controlsUnobscured(page, `report ${mode}/${width}`);
        await screenshot(page, 'report', mode, width);
        await page.goto(`${baseURL}/e/${empty.id}/findings`);
        await page.getByText('No findings yet', { exact: true }).waitFor();
        await noOverflow(page, `empty findings ${mode}/${width}`);
        await screenshot(page, 'empty', mode, width);
        await page.route(`**/api/engagements/${empty.id}/findings`, route => route.fulfill({
          status: 503, contentType: 'application/json', body: JSON.stringify({ detail: 'Synthetic temporary load failure' }),
        }));
        await page.reload();
        await page.getByRole('alert').filter({ hasText: 'Synthetic temporary load failure' }).waitFor();
        await noOverflow(page, `load error ${mode}/${width}`);
        await screenshot(page, 'error', mode, width);
        await page.unroute(`**/api/engagements/${empty.id}/findings`);
        await page.getByRole('button', { name: 'Retry', exact: true }).click();
        await page.getByText('No findings yet', { exact: true }).waitFor();
        assert.deepEqual(errors, []); assert.deepEqual(externalFonts, []);
        console.log(`Design appearance, keyboard, shell, empty/error and layout checks passed: ${mode}, ${width}px`);
        await context.close();
      }
    }
  } finally {
    await browser.close();
    for (const id of [engagement.id, empty.id]) await api.delete(`/api/engagements/${id}`, { headers: { 'X-CSRF-Token': csrf } });
    await api.dispose();
  }
})().catch(error => { console.error(error); process.exit(1); });
