import { test, expect } from '@playwright/test';

async function login(page: any, name = 'yh-test') {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill(name);
  await page.getByLabel('密碼', { exact: true }).fill('study-test-password');
  await page.getByRole('button', { name: '進入 Study' }).click();
  await expect(page.getByRole('heading', { name: '今天，往前一點點。' })).toBeVisible();
}

test('GSAT electronic practice launches full ordered paper without PDF scans and grades on submit', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await login(page);
  await page.goto('/study/#gsat');
  await expect(page.getByRole('heading', { name: '學測電子化刷題' })).toBeVisible();
  await expect(page.locator('.paper-sheet')).toHaveCount(0);

  await page.getByRole('group', { name: '篩選學年度' }).getByRole('button', { name: '114 學測' }).click();
  await page.getByRole('group', { name: '篩選學測科目' }).getByRole('button', { name: /數學 A/ }).click();
  await expect(page.locator('.paper-exam-card')).toHaveCount(1);
  await page.locator('.paper-exam-card').first().getByRole('button', { name: /按原卷順序寫整卷/ }).click();

  await expect(page.getByRole('heading', { name: /114 學年度學測 · 數學 A/ })).toBeVisible();
  // Verify original exam paper order: 20 questions numbered 1..20
  await expect(page.locator('.question-nav button')).toHaveCount(20);
  await expect(page.locator('.question-nav button').first()).toHaveText('1');
  await expect(page.locator('.question-nav button').last()).toHaveText('20');
  // Pure text/formula question 1 should have no original page image
  await expect(page.locator('.paper-sheet')).toHaveCount(0);

  // Answer Q1 and submit whole paper
  await page.locator('.option').first().click();
  await page.getByRole('button', { name: '交卷', exact: true }).click();
  await page.getByRole('button', { name: '確認交卷' }).click();
  await expect(page.getByRole('heading', { name: '這一組，練習完成。' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('School term practice switches to whole-paper mode and opens ordered 50-question paper', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await login(page);
  await page.goto('/study/#practice');
  await page.getByRole('tab', { name: /整份考卷（原考卷順序）/ }).click();

  await page.getByLabel('整卷科目').selectOption('地科');
  await page.getByLabel('整卷年度').selectOption('114');
  await page.getByLabel('整卷學期').selectOption('1');
  await page.getByLabel('整卷段考次別').selectOption('2');
  await expect(page.locator('.paper-exam-card')).toHaveCount(1);
  await page.locator('.paper-exam-card').first().getByRole('button', { name: /按原卷順序寫整卷/ }).click();

  await expect(page.locator('.question-nav button')).toHaveCount(50);
  await expect(page.locator('.question-nav button').first()).toHaveText('1');
  await expect(page.locator('.question-nav button').last()).toHaveText('50');
  await page.screenshot({ path: 'test-results/term-whole-paper-desktop.png', fullPage: true });
  expect(errors).toEqual([]);
});

test('GSAT mobile layout fits cleanly without horizontal overflow', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await page.goto('/study/#gsat');
  await expect(page.getByRole('heading', { name: '學測電子化刷題' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: 'test-results/gsat-electronic-mobile.png', fullPage: true });
});
