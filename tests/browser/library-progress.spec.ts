import {test, expect, Page} from '@playwright/test';

const paper = {id: 'mock-progress', title: '測試進度原卷', subject: '數學', year: 114, description: '測試資料', rights: '測試', source_url: 'https://example.com', can_grade: false, assets: []};
async function open(page: Page, ctf = false) {
  const item = ctf ? {...paper, mode: 'offline', readiness: 'ready', can_grade: true, series: {id: 'crypto', title: '密碼學系列', order: 1}} : paper;
  await page.route(`**/api/library?track=${ctf ? 'ctf' : 'gsat'}`, route => route.fulfill({json: [item]}));
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('yh-test');
  await page.getByLabel('密碼', {exact: true}).fill('study-test-password');
  await page.getByRole('button', {name: '進入 Study'}).click();
  await expect(page.getByRole('heading', {name: '今天，往前一點點。'})).toBeVisible();
  await page.goto(ctf ? '/study/#ctf' : '/study/#gsat');
  if (ctf) await page.locator('.series-card').click();
  await page.getByRole('button', {name: new RegExp(paper.title)}).click();
}

test('saving is serialized and edits made during a save remain visibly unsaved', async ({page}) => {
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  const writes: any[] = [];
  await page.route('**/api/library/*/progress', async route => {
    writes.push(route.request().postDataJSON());
    if (writes.length === 1) await blocked;
    await route.fulfill({json: {saved: true}});
  });
  try {
    await open(page);
    await page.getByLabel('練習筆記').fill('A');
    await page.getByRole('button', {name: '保存進度', exact: true}).evaluate(button => {
      (button as HTMLButtonElement).click(); (button as HTMLButtonElement).click();
    });
    await expect.poll(() => writes.length).toBe(1);
    await expect(page.getByRole('button', {name: '保存中…', exact: true})).toBeDisabled();
    await page.getByLabel('練習筆記').fill('B');
    release();
    await expect(page.getByRole('status')).toContainText('目前還有未保存變更');
    await page.getByRole('button', {name: '保存進度', exact: true}).click();
    await expect(page.getByRole('status')).toContainText('筆記已儲存');
    expect(writes).toHaveLength(2);
    expect(writes[0].note).toBe('A'); expect(writes[0].base).toBeNull();
    expect(writes[1].note).toBe('B'); expect(writes[1].base.note).toBe('A');
  } finally {release();}
});

test('a conflict preserves local work and adopts server content only after explicit choice', async ({page}) => {
  await page.route('**/api/library/*/progress', route => route.fulfill({status: 409, json: {detail: '進度已在另一個頁面更新'}}));
  await page.route('**/api/library/mock-progress', route => route.fulfill({json: {...paper, progress: {status: 'done', note: '伺服器筆記', minutes: 7, solved: 0, revealed: 0}}}));
  await open(page);
  await page.getByLabel('練習筆記').fill('本頁筆記');
  await page.getByRole('button', {name: '保存進度', exact: true}).click();
  const conflict = page.getByRole('group', {name: '進度保存衝突'});
  await expect(conflict).toContainText('伺服器筆記');
  await expect(page.getByLabel('練習筆記')).toHaveValue('本頁筆記');
  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/library-progress-conflict-mobile.png', fullPage: true});
  await conflict.getByRole('button', {name: '使用伺服器進度', exact: true}).click();
  await expect(page.getByLabel('練習筆記')).toHaveValue('伺服器筆記');
  await expect(page.getByLabel('練習狀態')).toHaveValue('done');
  await expect(page.getByLabel('花費分鐘')).toHaveValue('7');
  await expect(conflict).toHaveCount(0);
});

test('keeping local progress uses the compared server base and handles another change', async ({page}) => {
  const writes: any[] = [];
  let reads = 0;
  const remote = (n: number) => ({status: 'working', note: `伺服器 ${n}`, minutes: n});
  await page.route('**/api/library/mock-progress', route => route.fulfill({json: {...paper, progress: {...remote(++reads), solved: 0, revealed: 0}}}));
  await page.route('**/api/library/*/progress', async route => {
    writes.push(route.request().postDataJSON());
    await route.fulfill(writes.length < 3 ? {status: 409, json: {detail: '再次更新'}} : {json: {saved: true}});
  });
  await open(page);
  await page.getByLabel('練習筆記').fill('保留本頁');
  await page.getByRole('button', {name: '保存進度', exact: true}).click();
  const conflict = page.getByRole('group', {name: '進度保存衝突'});
  await expect(conflict).toContainText('伺服器 1');
  await conflict.getByRole('button', {name: '保留本頁內容並儲存'}).click();
  await expect(conflict).toContainText('伺服器 2');
  await expect(page.getByLabel('練習筆記')).toHaveValue('保留本頁');
  await conflict.getByRole('button', {name: '保留本頁內容並儲存'}).click();
  await expect(page.getByRole('status')).toContainText('筆記已儲存');
  expect(writes[0].base).toBeNull(); expect(writes[1].base).toEqual(remote(1)); expect(writes[2].base).toEqual(remote(2));
  expect(writes.every(w => w.note === '保留本頁')).toBeTruthy();
});

test('a stalled save releases controls and preserves its base for retry', async ({page}) => {
  await page.clock.install(); await page.clock.pauseAt(new Date());
  const writes: any[] = [];
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route('**/api/library/*/progress', async route => {
    writes.push(route.request().postDataJSON());
    if (writes.length === 1) {await blocked; await route.abort('failed').catch(() => {});}
    else await route.fulfill({json: {saved: true}});
  });
  try {
    await open(page);
    await page.getByLabel('練習筆記').fill('逾時仍保留');
    await page.getByRole('button', {name: '保存進度', exact: true}).click();
    await expect.poll(() => writes.length).toBe(1);
    await page.clock.runFor(15000);
    await expect(page.getByRole('alert')).toContainText('等待逾時');
    await expect(page.getByLabel('練習筆記')).toHaveValue('逾時仍保留');
    await page.getByRole('button', {name: '保存進度', exact: true}).click();
    await expect(page.getByRole('status')).toContainText('筆記已儲存');
    expect(writes[1]).toEqual(writes[0]);
  } finally {release();}
});

test('flag confirmation blocks a competing save and advances only the known status base', async ({page}) => {
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  let flags = 0;
  const writes: any[] = [];
  await page.route('**/api/library/*/flag', async route => {
    flags++; await blocked; await route.fulfill({json: {correct: true}});
  });
  await page.route('**/api/library/*/progress', async route => {
    writes.push(route.request().postDataJSON()); await route.fulfill({json: {saved: true}});
  });
  try {
    await open(page, true);
    await page.getByLabel('Flag', {exact: true}).fill('test-flag');
    await page.getByRole('button', {name: '驗證旗標', exact: true}).click();
    await expect.poll(() => flags).toBe(1);
    await expect(page.getByRole('button', {name: '保存進度', exact: true})).toBeDisabled();
    await page.getByLabel('練習筆記').fill('解出後筆記');
    release();
    await expect(page.getByLabel('練習狀態')).toHaveValue('done');
    await page.getByRole('button', {name: '保存進度', exact: true}).click();
    await expect(page.getByRole('status')).toContainText('筆記已儲存');
    expect(writes[0].base).toEqual({status: 'done', note: '', minutes: 0});
    expect(writes[0].note).toBe('解出後筆記');
  } finally {release();}
});
