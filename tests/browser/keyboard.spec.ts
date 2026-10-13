import {test, expect} from '@playwright/test';

test('last question Enter does not submit and confirmation can be cancelled by Escape', async ({page}) => {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('keyboard-final');
  await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
  await page.getByRole('button', {name:'進入 Study'}).click();
  await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice');
  await page.getByRole('button', {name:'開始練習', exact:true}).click();
  await page.locator('.option').first().click();
  await page.locator('.question-nav button').last().click();
  await page.locator('.question-panel').focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('.question-panel')).toBeVisible();
  await expect(page.getByRole('heading', {name:'這一組，練習完成。'})).toHaveCount(0);
  await page.getByRole('button', {name:'交卷', exact:true}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.locator('.question-nav button').first().click();
  await expect(page.locator('.option').first()).toHaveAttribute('aria-checked', 'true');
});
