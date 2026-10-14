import {test, expect, Page} from '@playwright/test';

async function start(page: Page, name: string) {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill(name);
  await page.getByLabel('密碼', {exact: true}).fill('study-test-password');
  await page.getByRole('button', {name: '進入 Study'}).click();
  await expect(page.getByRole('heading', {name: '今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice');
  const response = page.waitForResponse(r => /\/api\/sessions\/[^/]+$/.test(new URL(r.url()).pathname) && r.request().method() === 'GET');
  await page.getByRole('button', {name: '開始練習', exact: true}).click();
  const session = await (await response).json();
  await expect(page.locator('.question-panel')).toBeVisible();
  return session;
}
async function go(page: Page, n: number) {
  await page.getByRole('button', {name: `前往第 ${n + 1} 題`, exact: true}).click();
  await expect(page.locator('.progress-meta')).toContainText(`第 ${n + 1} /`);
}
async function handIn(page: Page) {
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
}

test('single selects directly; multiple locates then toggles; arrows retain editable answers', async ({page}) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  const session = await start(page, 'batch-keys');
  const single = session.questions.findIndex((q: any) => q.kind === 'single');
  const multiple = session.questions.findIndex((q: any) => q.kind === 'multiple');
  await go(page, single);
  // Clicking an already-current question button leaves native button focus; focus the stem.
  await page.locator('.question-panel').focus();
  const options = page.locator('.option');
  await page.keyboard.press('b');
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('ArrowDown');
  await expect(options.nth(2)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('1');
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('ArrowUp');
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('.progress-meta')).toContainText(`第 ${single + 2} /`);
  await page.keyboard.press('ArrowLeft');
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('2');
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await go(page, multiple);
  await page.locator('.question-panel').focus();
  await page.keyboard.press('a');
  await expect(options.nth(0)).toBeFocused();
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'false');
  await page.keyboard.press('Space');
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('ArrowDown');
  await expect(options.nth(1)).toBeFocused();
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'false');
  await page.keyboard.press('Space');
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('1');
  await page.keyboard.press('Space');
  await expect(options.nth(0)).toHaveAttribute('aria-checked', 'false');
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await expect(page.locator('.result-banner')).toHaveCount(0);
  await expect(page.getByText('參考答案', {exact: true})).toHaveCount(0);
  await page.reload();
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await page.screenshot({path: 'test-results/batch-keyboard-desktop.png', fullPage: true});
  await handIn(page);
  await page.getByRole('button', {name: '查看全部已答題', exact: true}).click();
  await expect(options.nth(1)).toHaveAttribute('aria-disabled', 'true');
  await expect(page.getByText('參考答案', {exact: true})).toBeVisible();
  await page.locator('.question-panel').focus();
  await page.keyboard.press('a');
  await expect(options.nth(1)).toHaveAttribute('aria-checked', 'true');
  await page.keyboard.press('ArrowRight');
  await expect(page.locator('.progress-meta')).toContainText('第 2 / 2');
  expect(errors).toEqual([]);
});

test('lost submission response retries the same batch across reload without duplicates', async ({page}) => {
  await start(page, 'batch-retry');
  await page.locator('.question-panel').focus();
  await page.keyboard.press('a');
  const submissions: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    const response = await route.fetch();
    if (submissions.length === 1) await route.abort('failed');
    else await route.fulfill({response});
  });
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await expect(page.getByRole('button', {name: '返回作答', exact: true})).toBeDisabled();
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  expect(submissions).toHaveLength(2);
  expect(submissions[0]).toEqual(submissions[1]);
  await page.reload();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  await expect(page.locator('.summary')).toContainText('已作答 1 /');
});

test('blank questions, input guards, final boundary and mobile self assessment', async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  const session = await start(page, 'batch-written');
  await expect(page.getByRole('button', {name: '交卷', exact: true})).toBeDisabled();
  const written = session.questions.findIndex((q: any) => q.kind === 'written');
  await go(page, written);
  const answer = page.getByRole('textbox', {name: '你的答案', exact: true});
  await answer.fill('abc');
  await answer.press('ArrowLeft');
  await answer.press('Enter');
  await expect(page.locator('.progress-meta')).toContainText(`第 ${written + 1} /`);
  await expect(answer).toHaveValue('ab\nc');
  await go(page, session.questions.length - 1);
  await page.locator('.question-panel').focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText(`未填答 ${session.questions.length - 1} 題`);
  await page.keyboard.press('ArrowLeft');
  await expect(page.locator('.progress-meta')).toContainText(`第 ${session.questions.length} /`);
  await page.getByRole('button', {name: '前往第一題未答'}).click();
  await expect(page.locator('.progress-meta')).toContainText('第 1 /');
  await handIn(page);
  await page.getByRole('button', {name: '開始檢討', exact: true}).click();
  await expect(page.locator('.result-banner')).toContainText('待自評');
  let patches = 0;
  await page.route('**/api/attempts/*', async route => {
    patches++;
    if (patches === 1) await route.fulfill({status: 503, json: {detail: '測試自評失敗'}});
    else await route.continue();
  });
  await page.getByRole('button', {name: '部分正確', exact: true}).click();
  await expect(page.getByRole('alert')).toContainText('測試自評失敗');
  await page.getByRole('button', {name: '重試儲存'}).click();
  await expect(page.locator('.result-banner')).toContainText('部分正確');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/batch-review-mobile.png', fullPage: true});
});

test('offline hand-in snapshot survives reload; validation failure returns to editing', async ({page}) => {
  await start(page, 'batch-offline-reload');
  await page.keyboard.press('a');
  const requests: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    requests.push(route.request().postDataJSON());
    if (requests.length === 1) await route.abort('failed');
    else await route.fulfill({status: 422, json: {detail: '請修正答案'}});
  });
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await page.reload();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('請修正答案');
  expect(requests[0]).toEqual(requests[1]);
  await page.getByRole('button', {name: '返回作答', exact: true}).click();
  await page.locator('.question-panel').focus();
  await page.keyboard.press('b');
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
  await page.unroute('**/api/sessions/*/submit');
  await handIn(page);
});

test('notes, repeat and IME keys do not hijack input or skip questions', async ({page}) => {
  await start(page, 'batch-key-guards');
  await page.keyboard.press('a');
  await page.locator('.question-panel').dispatchEvent('keydown', {key: 'ArrowRight', repeat: true, bubbles: true});
  await page.locator('.question-panel').dispatchEvent('keydown', {key: 'ArrowRight', isComposing: true, bubbles: true});
  await expect(page.locator('.progress-meta')).toContainText('第 1 /');
  await page.locator('summary').click();
  const note = page.getByPlaceholder('記下思路，或卡住的地方…');
  await note.fill('note');
  await note.press('ArrowLeft');
  await note.press('b');
  await note.press('Enter');
  await expect(note).toHaveValue('notb\ne');
  await expect(page.locator('.option').nth(0)).toHaveAttribute('aria-checked', 'true');
  await expect(page.locator('.progress-meta')).toContainText('第 1 /');
  await page.reload();
  await expect(note).toHaveValue('notb\ne');
  await page.locator('.question-panel').focus();
  await page.keyboard.press('ArrowRight');
  await page.keyboard.press('ArrowLeft');
  await expect(note).toHaveValue('notb\ne');
});

test('history deep link opens the submitted question and survives reload', async ({page}) => {
  const session = await start(page, 'batch-history');
  const target = session.questions.findIndex((q: any) => q.kind === 'single');
  await go(page, target);
  await page.locator('.option').first().click();
  await handIn(page);
  await page.goto('/study/#history');
  await page.locator('.history-row').first().click();
  await expect(page.locator('.result-banner')).toBeVisible();
  await expect(page.locator('.question-panel')).toContainText(session.questions[target].number);
  await page.reload();
  await expect(page.locator('.result-banner')).toBeVisible();
  await expect(page.getByRole('button', {name: '回到成果'})).toBeVisible();
});

test('answer edits advance a timer-only save without later ticks delaying it', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'batch-save-deadline');
  const q = session.questions[0];
  const saves: any[] = [];
  await page.route(`**/api/sessions/${session.id}/drafts/${q.id}`, async route => {
    saves.push(route.request().postDataJSON());
    await route.fulfill({json: {revision: saves.length}});
  });
  // The first elapsed tick schedules a low-frequency save.
  await page.clock.runFor(1000);
  expect(saves).toHaveLength(0);
  await page.locator('.option').first().click();
  await page.clock.runFor(650);
  await expect.poll(() => saves.length).toBe(1);
  expect(saves[0].answer).toEqual([q.options[0]]);

  // Another elapsed tick must not force a request every second.
  await page.clock.runFor(1000);
  expect(saves).toHaveLength(1);
  await page.locator('.option').nth(1).click();
  // Cross the next elapsed tick before the answer deadline.
  await page.clock.runFor(650);
  await expect.poll(() => saves.length).toBe(2);
  expect(saves[1].answer).toEqual([q.options[1]]);
  await page.clock.runFor(16000);
  await expect.poll(() => saves.length).toBe(3);
});

test('lost draft response preserves newer local edits after reload and resolves explicitly', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'draft-lost-response');
  const q = session.questions[0];
  const url = `**/api/sessions/${session.id}/drafts/${q.id}`;
  let writes = 0;
  await page.route(url, async route => {
    if (++writes === 1) await route.fetch(); // Save A, but lose the acknowledgement.
    await route.abort('failed');
  });
  await page.locator('.option').first().click();
  await page.clock.runFor(650);
  await expect(page.getByRole('alert')).toContainText('答案尚未同步');
  await page.locator('.option').nth(1).click(); // B exists only locally.
  await page.reload();
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
  const conflict = page.getByRole('group', {name: '第 1 題草稿衝突'});
  await expect(conflict).toContainText('本機與伺服器草稿不同');
  await expect(page.getByRole('button', {name: '交卷', exact: true})).toBeDisabled();
  await page.unroute(url);
  const saved = page.waitForResponse(r => r.url().endsWith(`/drafts/${q.id}`) && r.request().method() === 'PUT' && r.status() === 200);
  await conflict.getByRole('button', {name: '保留本機內容並同步'}).click();
  expect((await saved).request().postDataJSON().answer).toEqual([q.options[1]]);
  await expect(conflict).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
  await handIn(page);
});

test('another device update blocks background overwrites and can be loaded on mobile', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'draft-other-device');
  const q = session.questions[0];
  const token = await page.evaluate(() => localStorage.getItem('study_token'));
  const headers = {Authorization: `Bearer ${token}`};
  const path = `/study/api/sessions/${session.id}/drafts/${q.id}`;
  const remote = {answer: [q.options[2]], note: '另一裝置的解題筆記', confidence: 'sure', elapsed: 12, revision: 0};
  expect((await page.request.put(path, {headers, data: remote})).status()).toBe(200);
  await page.locator('.option').nth(1).click();
  await page.clock.runFor(650); // Revision 0 cannot overwrite revision 1.
  const conflict = page.getByRole('group', {name: '第 1 題草稿衝突'});
  await expect(conflict).toBeVisible();
  await expect(conflict).toContainText(remote.note);
  await page.locator('.option').first().click(); // Editing is still possible locally.
  await page.clock.runFor(20000);
  const source = await (await page.request.get(`/study/api/sessions/${session.id}`, {headers})).json();
  expect(source.drafts[q.id].answer).toEqual(remote.answer);
  expect(source.drafts[q.id].revision).toBe(1);
  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/draft-conflict-mobile.png', fullPage: true});
  // A second update while the comparison is open must still be protected by
  // the server revision check when the user chooses their local answer.
  const newer = {...remote, answer: [q.options[3]], note: '比較期間再次更新', revision: 1};
  expect((await page.request.put(path, {headers, data: newer})).status()).toBe(200);
  await conflict.getByRole('button', {name: '保留本機內容並同步'}).click();
  await expect(conflict).toContainText(newer.note);
  await expect(page.locator('.option').first()).toHaveAttribute('aria-checked', 'true');
  const latest = await (await page.request.get(`/study/api/sessions/${session.id}`, {headers})).json();
  expect(latest.drafts[q.id].answer).toEqual(newer.answer);
  expect(latest.drafts[q.id].revision).toBe(2);
  await conflict.getByRole('button', {name: '使用伺服器草稿'}).click();
  await expect(page.locator('.option').nth(3)).toHaveAttribute('aria-checked', 'true');
  await expect(conflict).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.option').nth(3)).toHaveAttribute('aria-checked', 'true');
  await page.locator('summary').click();
  await expect(page.getByPlaceholder('記下思路，或卡住的地方…')).toHaveValue(newer.note);
});

test('an acknowledged identical draft reloads without a conflict after a lost response', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'draft-identical');
  const q = session.questions[0];
  await page.route(`**/api/sessions/${session.id}/drafts/${q.id}`, async route => {
    await route.fetch();
    await route.abort('failed');
  });
  await page.locator('.option').first().click();
  await page.clock.runFor(650);
  await expect(page.getByRole('alert')).toContainText('答案尚未同步');
  await page.reload();
  await expect(page.locator('.option').first()).toHaveAttribute('aria-checked', 'true');
  await expect(page.getByRole('group', {name: '第 1 題草稿衝突'})).toHaveCount(0);
});

test('a stalled draft cannot keep hand-in frozen indefinitely', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'draft-stalled');
  const q = session.questions[0];
  let started = false;
  let draftRequests = 0;
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route(`**/api/sessions/${session.id}/drafts/${q.id}`, async route => {
    draftRequests++;
    started = true;
    await blocked;
    await route.abort('failed').catch(() => {});
  });
  try {
    await page.locator('.option').first().click();
    await page.clock.runFor(650);
    await expect.poll(() => started).toBe(true);
    await page.locator('.option').nth(1).click();
    await page.clock.runFor(650); // A second save queues behind the stalled one.
    await page.getByRole('button', {name: '交卷', exact: true}).click();
    await page.getByRole('button', {name: '確認交卷', exact: true}).click();
    await page.clock.runFor(15000);
    await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
    await expect(page.locator('.summary')).toContainText('已作答 1 /');
    expect(draftRequests).toBe(1);
    await page.getByRole('button', {name: '查看全部已答題', exact: true}).click();
    await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
  } finally { release(); }
});

test('a stalled hand-in response times out and retries the identical submission', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  await start(page, 'submission-stalled');
  const submissions: any[] = [];
  let received = false;
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    const response = await route.fetch();
    if (submissions.length === 1) {
      received = true;
      await blocked;
      await route.abort('failed').catch(() => {});
    } else await route.fulfill({response});
  });
  try {
    await page.locator('.option').first().click();
    await page.getByRole('button', {name: '交卷', exact: true}).click();
    await page.getByRole('button', {name: '確認交卷', exact: true}).click();
    await expect.poll(() => received).toBe(true);
    await page.clock.runFor(15000);
    await expect(page.getByRole('dialog')).toContainText('等待逾時');
    await expect(page.getByRole('button', {name: '返回作答', exact: true})).toBeDisabled();
    await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
    await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
    expect(submissions).toHaveLength(2);
    expect(submissions[1]).toEqual(submissions[0]);
    await expect(page.locator('.summary')).toContainText('已作答 1 /');
  } finally { release(); }
});

test('a frozen submission can retry after another device changes the draft', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  const session = await start(page, 'submission-retry-conflict');
  const q = session.questions[0];
  const submissions: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    if (submissions.length === 1) await route.abort('failed');
    else await route.continue();
  });
  await page.locator('.option').nth(1).click();
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  const token = await page.evaluate(() => localStorage.getItem('study_token'));
  const headers = {Authorization: `Bearer ${token}`};
  const draftPath = `/study/api/sessions/${session.id}/drafts/${q.id}`;
  const latest = await (await page.request.get(`/study/api/sessions/${session.id}`, {headers})).json();
  expect((await page.request.put(draftPath, {headers, data: {
    answer: [q.options[0]], note: '另一裝置的新草稿', revision: latest.drafts[q.id]?.revision || 0,
  }})).status()).toBe(200);
  const other = session.questions.find((item: any) => item.id !== q.id && item.kind === 'single');
  expect((await page.request.put(`/study/api/sessions/${session.id}/drafts/${other.id}`, {headers, data: {
    answer: [other.options[0]], revision: 0,
  }})).status()).toBe(200);
  await page.reload();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await expect(page.getByRole('dialog')).toContainText('已填答 1 題');
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
  await expect(page.getByRole('group', {name: '第 1 題草稿衝突'})).toHaveCount(0);
  await page.screenshot({path: 'test-results/submission-retry-snapshot.png', fullPage: true});
  // Reconnection must not save drafts while a frozen submission awaits retry.
  let draftWrites = 0;
  await page.route(`**/api/sessions/${session.id}/drafts/*`, async route => {
    draftWrites++;
    await route.continue();
  });
  await page.evaluate(() => window.dispatchEvent(new Event('online')));
  await page.clock.runFor(20000);
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  expect(draftWrites).toBe(0);
  expect(submissions).toHaveLength(2);
  expect(submissions[1]).toEqual(submissions[0]);
  await page.getByRole('button', {name: '查看全部已答題', exact: true}).click();
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
});

test('unavailable local writes allow hand-in and preserve an identical retry in memory', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  await start(page, 'submission-storage-full');
  await page.evaluate(() => {
    const original = Storage.prototype.setItem;
    (window as any).restoreStorageWrites = () => {Storage.prototype.setItem = original;};
    Storage.prototype.setItem = function(key, value) {
      if (key.startsWith('study_draft:') || key.startsWith('study_submission:')) throw new DOMException('Storage full', 'QuotaExceededError');
      original.call(this, key, value);
    };
  });
  const submissions: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    if (submissions.length === 1) await route.abort('failed');
    else await route.continue();
  });
  await page.locator('.option').nth(1).click();
  await expect(page.getByRole('alert')).toContainText('本機儲存');
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await expect(page.getByRole('dialog')).toContainText('快照只保留於本頁');
  await expect(page.getByRole('button', {name: '返回作答', exact: true})).toBeDisabled();
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  expect(submissions).toHaveLength(2);
  expect(submissions[1]).toEqual(submissions[0]);
  await page.getByRole('button', {name: '查看全部已答題', exact: true}).click();
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked', 'true');
});

test('recovered storage saves the same snapshot so retry survives reload', async ({page}) => {
  await page.clock.install();
  await page.clock.pauseAt(new Date());
  await start(page, 'submission-storage-recovered');
  await page.evaluate(() => {
    const original = Storage.prototype.setItem;
    (window as any).restoreStorageWrites = () => {Storage.prototype.setItem = original;};
    Storage.prototype.setItem = function(key, value) {
      if (key.startsWith('study_submission:')) throw new DOMException('Storage full', 'QuotaExceededError');
      original.call(this, key, value);
    };
  });
  const submissions: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    if (submissions.length < 3) await route.abort('failed');
    else await route.continue();
  });
  await page.locator('.option').first().click();
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('快照只保留於本頁');
  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/submission-storage-mobile.png', fullPage: true});
  await page.evaluate(() => (window as any).restoreStorageWrites());
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect.poll(() => submissions.length).toBe(2);
  await expect(page.getByRole('dialog')).not.toContainText('快照只保留於本頁');
  await expect(page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true})).toBeEnabled();
  await page.reload();
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  expect(submissions).toHaveLength(3);
  expect(submissions[1]).toEqual(submissions[0]);
  expect(submissions[2]).toEqual(submissions[0]);
});

test('failed local cleanup cannot hide confirmed completion after reconciliation or reload', async ({page}) => {
  await start(page, 'submission-cleanup-failure');
  const blockCleanup = () => {
    const original = Storage.prototype.removeItem;
    Storage.prototype.removeItem = function(key) {
      if (key.startsWith('study_submission:')) throw new DOMException('Storage unavailable', 'SecurityError');
      original.call(this, key);
    };
  };
  await page.evaluate(blockCleanup);
  await page.addInitScript(blockCleanup);
  await page.route('**/api/sessions/*/submit', async route => {
    await route.fetch(); // The server transaction is complete, regardless of client cleanup.
    await route.fulfill({status: 409, json: {detail: '此練習已交卷'}});
  });
  await page.locator('.option').first().click();
  await handIn(page);
  await page.reload();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.locator('.summary')).toContainText('已作答 1 /');
});
