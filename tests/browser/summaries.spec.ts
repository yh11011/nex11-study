import {test, expect, Page} from '@playwright/test';

async function open(page: Page) {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('summary-pagination');
  await page.getByLabel('密碼', {exact: true}).fill('study-test-password');
  await page.getByRole('button', {name: '進入 Study'}).click();
  await expect(page.getByRole('heading', {name: '今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#mcp');
}
const summary = (id: string) => ({id, title: `摘要 ${id}`, content: '測試內容', concepts: [], sources: [], created: 1});

test('pending summary reads do not show an empty state or request a page twice', async ({page}) => {
  let release!: () => void;
  const initial = new Promise<void>(resolve => {release = resolve;});
  let moreRelease!: () => void;
  const more = new Promise<void>(resolve => {moreRelease = resolve;});
  const requests: number[] = [];
  await page.route('**/api/learning-summaries?*', async route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    requests.push(offset);
    await (offset ? more : initial);
    await route.fulfill({json: {items: [summary(offset ? 'B' : 'A')], next_offset: offset ? null : 1}});
  });
  try {
    await open(page);
    await expect(page.getByRole('status')).toContainText('正在載入摘要');
    await expect(page.getByText('尚無摘要。', {exact: false})).toHaveCount(0);
    await expect(page.getByRole('button', {name: '重新整理摘要'})).toBeDisabled();
    release();
    await expect(page.getByRole('heading', {name: '摘要 A', exact: true})).toBeVisible();
    await page.getByRole('button', {name: '載入更多摘要'}).evaluate(button => {
      (button as HTMLButtonElement).click();
      (button as HTMLButtonElement).click();
    });
    await expect.poll(() => requests.length).toBe(2);
    await expect(page.getByRole('button', {name: '重新整理摘要'})).toBeDisabled();
    await expect(page.getByRole('button', {name: '載入更多摘要'})).toBeDisabled();
    moreRelease();
    await expect(page.getByRole('heading', {name: '摘要 B', exact: true})).toHaveCount(1);
    await expect(page.getByRole('button', {name: '載入更多摘要'})).toHaveCount(0);
    expect(requests).toEqual([0, 1]);
  } finally { release(); moreRelease(); }
});

test('failed pagination keeps existing summaries, retries its cursor, and refresh replaces the list', async ({page}) => {
  const requests: number[] = [];
  let failed = false;
  await page.route('**/api/learning-summaries?*', async route => {
    const offset = Number(new URL(route.request().url()).searchParams.get('offset'));
    requests.push(offset);
    if (offset && !failed) {
      failed = true;
      await route.fulfill({status: 503, json: {detail: '測試摘要讀取失敗'}});
    } else if (offset) {
      // A newly added summary may shift an offset page and repeat an existing ID.
      await route.fulfill({json: {items: [summary('A'), summary('B')], next_offset: null}});
    } else {
      await route.fulfill({json: {items: [summary(requests.length === 1 ? 'A' : 'C')], next_offset: requests.length === 1 ? 1 : null}});
    }
  });
  await open(page);
  await expect(page.getByRole('heading', {name: '摘要 A', exact: true})).toBeVisible();
  await page.getByRole('button', {name: '載入更多摘要'}).click();
  await expect(page.getByRole('alert')).toContainText('測試摘要讀取失敗');
  await expect(page.getByRole('heading', {name: '摘要 A', exact: true})).toHaveCount(1);
  await page.getByRole('button', {name: '載入更多摘要'}).click();
  await expect(page.getByRole('heading', {name: '摘要 B', exact: true})).toHaveCount(1);
  await expect(page.getByRole('heading', {name: '摘要 A', exact: true})).toHaveCount(1);
  await expect(page.getByRole('alert')).toHaveCount(0);
  await page.getByRole('button', {name: '重新整理摘要'}).click();
  await expect(page.getByRole('heading', {name: '摘要 C', exact: true})).toBeVisible();
  await expect(page.getByRole('heading', {name: '摘要 A', exact: true})).toHaveCount(0);
  await expect(page.getByRole('heading', {name: '摘要 B', exact: true})).toHaveCount(0);
  expect(requests).toEqual([0, 1, 1, 0]);
});

test('a stalled summary read times out and can recover to a real empty state', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  let requests = 0;
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route('**/api/learning-summaries?*', async route => {
    if (++requests === 1) {
      await blocked;
      await route.abort('failed').catch(() => {});
    } else await route.fulfill({json: {items: [], next_offset: null}});
  });
  try {
    await open(page);
    await expect.poll(() => requests).toBe(1);
    await page.clock.runFor(15000);
    await expect(page.getByRole('alert')).toContainText('等待逾時');
    await expect(page.getByText('尚無摘要。', {exact: false})).toHaveCount(0);
    await page.setViewportSize({width: 390, height: 844});
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
    await page.screenshot({path: 'test-results/summary-timeout-mobile.png', fullPage: true});
    await page.getByRole('button', {name: '重新整理摘要'}).click();
    await expect(page.getByText('尚無摘要。', {exact: false})).toBeVisible();
    await expect(page.getByRole('alert')).toHaveCount(0);
    expect(requests).toBe(2);
  } finally { release(); }
});
