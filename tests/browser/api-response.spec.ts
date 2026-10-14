import {test, expect, Page} from '@playwright/test';
async function login(page: Page) {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('yh-test');
  await page.getByLabel('密碼', {exact: true}).fill('study-test-password');
  await page.getByRole('button', {name: '進入 Study'}).click();
  await expect(page.getByRole('heading', {name: '今天，往前一點點。'})).toBeVisible();
}

test('a non-JSON successful list response is a recoverable error rather than a render crash', async ({page}) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  let requests = 0;
  await page.route('**/api/library?track=gsat', route => ++requests === 1
    ? route.fulfill({status: 200, contentType: 'text/html', body: '<html>Unexpected proxy response</html>'})
    : route.fulfill({json: []}));
  await login(page);
  await page.goto('/study/#gsat');
  await expect(page.getByRole('alert')).toContainText('伺服器回應異常');
  await page.getByRole('button', {name: '重新載入清單', exact: true}).click();
  await expect(page.getByText('目前沒有符合條件的學測原卷。', {exact: true})).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(requests).toBe(2);
  expect(errors).toEqual([]);
});

test('a truncated successful hand-in response keeps the original snapshot for idempotent retry', async ({page}) => {
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  await login(page);
  await page.goto('/study/#practice');
  await page.getByRole('button', {name: '開始練習', exact: true}).click();
  await page.locator('.option').first().click();
  const submissions: any[] = [];
  await page.route('**/api/sessions/*/submit', async route => {
    submissions.push(route.request().postDataJSON());
    const response = await route.fetch();
    if (submissions.length === 1) await route.fulfill({status: 200, contentType: 'application/json', body: '{"completed":true,'});
    else await route.fulfill({response});
  });
  await page.getByRole('button', {name: '交卷', exact: true}).click();
  await page.getByRole('button', {name: '確認交卷', exact: true}).click();
  await expect(page.getByRole('dialog')).toContainText('伺服器回應異常');
  await expect(page.getByRole('dialog')).toContainText('上次交卷尚未確認成功');
  await expect(page.getByRole('button', {name: '返回作答', exact: true})).toBeDisabled();
  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/api-response-retry-mobile.png', fullPage: true});
  await page.getByRole('dialog').getByRole('button', {name: '重試交卷', exact: true}).click();
  await expect(page.getByRole('heading', {name: '這一組，練習完成。'})).toBeVisible();
  await expect(page.locator('.summary')).toContainText('已作答 1 /');
  expect(submissions).toHaveLength(2);
  expect(submissions[1]).toEqual(submissions[0]);
  expect(errors).toEqual([]);
});

test('a non-JSON 401 still displays the sign-in recovery flow', async ({page}) => {
  await login(page);
  await page.route('**/api/library?track=gsat', route => route.fulfill({status: 401, contentType: 'text/html', body: '<html>Unauthorized</html>'}));
  await page.goto('/study/#gsat');
  await expect(page.getByRole('heading', {name: '重新登入，接著練習', exact: true})).toBeVisible();
});

test('API decoding preserves rejection statuses and server details without fabricating success data', async () => {
  const {readApiResponse} = await import('../../src/request');
  for (const status of [401, 413, 422, 503]) {
    await expect(readApiResponse(new Response('<html>Error</html>', {status}))).rejects.toMatchObject({status, message: '伺服器回應異常，請稍後重試。'});
  }
  await expect(readApiResponse(new Response('{"detail":"版本衝突"}', {status: 409}))).rejects.toMatchObject({status: 409, message: '版本衝突'});
  await expect(readApiResponse(new Response('null', {status: 400}))).rejects.toMatchObject({status: 400, message: '請確認輸入內容'});
  await expect(readApiResponse(new Response('{"incomplete":', {status: 200}))).rejects.toMatchObject({status: undefined});
  await expect(readApiResponse(new Response('[1,2,3]', {status: 200}))).resolves.toEqual([1,2,3]);
});
