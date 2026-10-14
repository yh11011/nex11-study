import {test, expect, Page} from '@playwright/test';

async function login(page: Page) {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('yh-test');
  await page.getByLabel('密碼', {exact: true}).fill('study-test-password');
  await page.getByRole('button', {name: '進入 Study'}).click();
  await expect(page.getByRole('heading', {name: '今天，往前一點點。'})).toBeVisible();
}
const paper = {id: 'mock-paper', title: '測試學測原卷', subject: '數學', year: 114, description: '測試教材', rights: '測試', source_url: 'https://example.com', can_grade: false, assets: []};
const task = {...paper, id: 'mock-ctf', title: '測試密碼題', mode: 'offline', readiness: 'ready', series: {id: 'crypto', title: '密碼學系列', description: '測試系列', order: 1}};

test('GSAT initial failure offers a retry and replaces the error with the loaded list', async ({page}) => {
  let requests = 0;
  await page.route('**/api/library?track=gsat', route => ++requests === 1
    ? route.fulfill({status: 503, json: {detail: '測試教材讀取失敗'}})
    : route.fulfill({json: [paper]}));
  await login(page);
  await page.goto('/study/#gsat');
  await expect(page.getByRole('alert')).toContainText('測試教材讀取失敗');
  await page.setViewportSize({width: 390, height: 844});
  await page.screenshot({path: 'test-results/library-gsat-error-mobile.png', fullPage: true});
  await page.getByRole('button', {name: '重新載入清單', exact: true}).click();
  await expect(page.getByRole('heading', {name: paper.title, exact: true})).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(requests).toBe(2);
});

test('CTF waits for its list without implying a permissions problem and refresh can recover', async ({page}) => {
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  let requests = 0;
  await page.route('**/api/library?track=ctf', async route => {
    const attempt = ++requests;
    if (attempt === 1) await blocked;
    if (attempt === 2) await route.fulfill({status: 503, json: {detail: '測試刷新失敗'}});
    else await route.fulfill({json: [task]});
  });
  try {
    await login(page);
    await page.goto('/study/#ctf');
    await expect(page.getByRole('status')).toContainText('正在載入教材清單');
    await expect(page.getByText('CTF 題庫目前限 YH 個人帳號使用。', {exact: true})).toHaveCount(0);
    release();
    await page.locator('.series-card').click();
    await page.getByRole('button', {name: task.title, exact: true}).click();
    await page.getByRole('button', {name: '← 返回清單', exact: true}).click();
    await expect(page.getByRole('alert')).toContainText('測試刷新失敗');
    await expect(page.getByRole('button', {name: task.title, exact: true})).toBeVisible();
    await page.getByRole('button', {name: '重新載入清單', exact: true}).click();
    await expect(page.getByRole('alert')).toHaveCount(0);
    await expect(page.getByRole('button', {name: task.title, exact: true})).toBeVisible();
    expect(requests).toBe(3);
  } finally {release();}
});

for (const track of ['gsat', 'ctf'] as const) {
  test(`${track} stalled list releases retry after a timeout`, async ({page}) => {
    await page.clock.install();
    await page.clock.pauseAt(new Date());
    let requests = 0;
    let release!: () => void;
    const blocked = new Promise<void>(resolve => {release = resolve;});
    await page.route(`**/api/library?track=${track}`, async route => {
      if (++requests === 1) {
        await blocked;
        await route.abort('failed').catch(() => {});
      } else await route.fulfill({json: [track === 'gsat' ? paper : task]});
    });
    try {
      await login(page);
      await page.goto(`/study/#${track}`);
      await expect.poll(() => requests).toBe(1);
      await page.clock.runFor(15000);
      await expect(page.getByRole('alert')).toContainText('等待逾時');
      await page.setViewportSize({width: 390, height: 844});
      await page.clock.runFor(100); // Paint the resized page while its clock is paused.
      await page.clock.resume();
      await expect(page.getByRole('alert')).toContainText('等待逾時');
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
      await page.screenshot({path: `test-results/library-${track}-timeout-mobile.png`, fullPage: true});
      await page.getByRole('button', {name: '重新載入清單', exact: true}).click();
      if (track === 'gsat') await expect(page.getByRole('heading', {name: paper.title, exact: true})).toBeVisible();
      else await expect(page.locator('.series-card')).toHaveCount(1);
      await expect(page.getByRole('alert')).toHaveCount(0);
      expect(requests).toBe(2);
    } finally {release();}
  });
}

test('an older return-to-list response cannot replace a newer refresh', async ({page}) => {
  let requests = 0;
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route('**/api/library?track=gsat', async route => {
    const attempt = ++requests;
    if (attempt === 2) await blocked;
    await route.fulfill({json: [{...paper, title: attempt === 3 ? '更新後原卷' : paper.title}]});
  });
  try {
    await login(page);
    await page.goto('/study/#gsat');
    await page.getByRole('button', {name: new RegExp(paper.title)}).click();
    await page.getByRole('button', {name: '← 返回清單', exact: true}).click();
    await expect.poll(() => requests).toBe(2);
    await page.getByRole('button', {name: new RegExp(paper.title)}).click();
    await page.getByRole('button', {name: '← 返回清單', exact: true}).click();
    await expect(page.getByRole('heading', {name: '更新後原卷', exact: true})).toBeVisible();
    release();
    await page.waitForLoadState('networkidle');
    await expect(page.getByRole('heading', {name: '更新後原卷', exact: true})).toBeVisible();
    await expect(page.getByRole('heading', {name: paper.title, exact: true})).toHaveCount(0);
    expect(requests).toBe(3);
  } finally {release();}
});
