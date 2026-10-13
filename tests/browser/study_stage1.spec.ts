import {test, expect} from '@playwright/test';

test('option text appears once, accessible selection locks after batch submission', async ({page, request}) => {
  expect((await request.get('/study/api/catalog')).status()).toBe(401);
  expect((await request.get('/study/api/questions')).status()).toBe(401);
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('presentation-cards');
  await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
  await page.getByRole('button', {name:'進入 Study'}).click();
  await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice');
  await page.getByRole('button', {name:'開始練習', exact:true}).click();
  const first = page.locator('.option').first();
  await expect(first.locator('.option-badge')).toBeVisible();
  await first.click();
  await expect(first).toHaveAttribute('aria-checked', 'true');
  await expect(first.locator('input')).toHaveCount(0);
  await expect(page.locator('.question-instruction')).not.toContainText('(1)');
  await page.getByRole('button', {name:'交卷', exact:true}).click();
  await page.getByRole('button', {name:'確認交卷', exact:true}).click();
  await page.getByRole('button', {name:'查看全部已答題', exact:true}).click();
  await expect(page.locator('.result-banner')).toBeVisible();
  await expect(page.getByRole('button', {name:'交卷', exact:true})).toHaveCount(0);
  await page.setViewportSize({width:390,height:844});
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({path:'test-results/review-math-mobile.png', fullPage:true});
});
