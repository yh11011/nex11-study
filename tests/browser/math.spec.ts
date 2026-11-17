import {test, expect} from '@playwright/test';
import {splitMath} from '../../src/MathText';

test('inline/display delimiters, literal dollars and incomplete formulas retain text', () => {
  const parts = splitMath(String.raw`價格 \$5；$x^2$ 與 $$\frac{1}{2}$$、\(y\)、\[z\]；未完成 $a`);
  expect(parts.filter(p => p.formula).map(p => [p.text, !!p.display])).toEqual([
    ['x^2', false], [String.raw`\frac{1}{2}`, true], ['y', false], ['z', true],
  ]);
  expect(parts[0].text).toContain('$5');
  expect(parts.at(-1)?.text).toContain('$a');
});

test('unsupported math stays visible; plain HTML and unsafe links cannot execute', async ({page}) => {
  await page.route('**/study/api/sessions/*', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const data = await response.json();
    if (data.questions) data.questions[0].stem = String.raw`<script>alert(1)</script> $\badcommand{x}$ $\href{javascript:alert(1)}{click}$ $$x^2$$`;
    await route.fulfill({response, json: data});
  });
  let dialogs = 0;
  page.on('dialog', async dialog => {dialogs++; await dialog.dismiss();});
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('math-render-student');
  await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
  await page.getByRole('button', {name:'進入 Study'}).click();
  await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice');
  await page.getByRole('button', {name:'開始練習', exact:true}).click();
  await expect(page.locator('.math-invalid').first()).toContainText('公式待確認');
  await expect(page.locator('.question-instruction')).toContainText('<script>alert(1)</script>');
  await expect(page.locator('.question-instruction script')).toHaveCount(0);
  await expect(page.locator('a[href^="javascript:"]')).toHaveCount(0);
  await expect(page.locator('.math-block .katex-display')).toBeVisible();
  expect(dialogs).toBe(0);
});

test('APCS code questions render IDE-like code view with numbered lines and clear line breaks', async ({page}) => {
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('apcs-ide-student');
  await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
  await page.getByRole('button', {name:'進入 Study'}).click();
  await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice/APCS/' + encodeURIComponent('程式識讀'));
  await page.getByRole('button', {name:'開始練習', exact:true}).click();
  const ideBlock = page.locator('.ide-code-block').first();
  await expect(ideBlock).toBeVisible();
  await expect(ideBlock.locator('.ide-code-header')).toContainText('main.py');
  await expect(ideBlock.locator('.ide-code-header')).toContainText('Python 3');
  const lines = ideBlock.locator('.ide-code-line');
  expect(await lines.count()).toBeGreaterThanOrEqual(3);
  await expect(lines.nth(0)).toHaveAttribute('data-line', '1');
  await expect(lines.nth(1)).toHaveAttribute('data-line', '2');
  await expect(lines.nth(2)).toHaveAttribute('data-line', '3');
});
