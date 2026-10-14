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

test('login and plain text do not load formula code; delayed formula rendering retains the prompt', async ({page}) => {
  let imports = 0;
  let release!: () => void;
  const blocked = new Promise<void>(resolve => {release = resolve;});
  await page.route('**/study/assets/FormulaText-*.js', async route => {
    imports++;
    await blocked;
    await route.continue();
  });
  let sessions = 0;
  await page.route('**/study/api/sessions/*', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const data = await response.json();
    if (data.questions) {
      data.questions[0].stem = sessions++ === 0 ? '純文字題目，價格 \\$5。' : String.raw`比較 $x^2$ 與 $$\frac{1}{2}$$`;
      data.questions[0].body = '';
      data.questions[0].option_texts = {};
      for (const field of ['option_a', 'option_b', 'option_c', 'option_d', 'option_e']) data.questions[0][field] = '普通選項';
    }
    await route.fulfill({response, json: data});
  });
  try {
    await page.goto('/study/');
    await page.getByLabel('帳號或 Email').fill('math-deferred');
    await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
    expect(imports).toBe(0);
    await page.getByRole('button', {name:'進入 Study'}).click();
    await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
    await page.goto('/study/#practice');
    await page.getByRole('button', {name:'開始練習', exact:true}).click();
    await expect(page.locator('.question-instruction')).toContainText('價格 $5');
    expect(imports).toBe(0);
    await page.reload();
    await expect.poll(() => imports).toBe(1);
    await expect(page.locator('.question-instruction')).toContainText('$x^2$');
    await expect(page.locator('.option').first()).toBeVisible();
    release();
    await expect(page.locator('.math-inline .katex')).toBeVisible();
    await expect(page.locator('.math-block .katex-display')).toBeVisible();
  } finally { release(); }
});

test('a failed formula download preserves raw text and leaves answering usable', async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await page.route('**/study/assets/FormulaText-*.js', route => route.abort('failed'));
  await page.route('**/study/api/sessions/*', async route => {
    if (route.request().method() !== 'GET') return route.continue();
    const response = await route.fetch();
    const data = await response.json();
    if (data.questions) data.questions[0].stem = String.raw`題目 $x^2$ <script>alert(1)</script>`;
    await route.fulfill({response, json: data});
  });
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill('math-import-failure');
  await page.getByLabel('密碼', {exact:true}).fill('study-test-password');
  await page.getByRole('button', {name:'進入 Study'}).click();
  await expect(page.getByRole('heading', {name:'今天，往前一點點。'})).toBeVisible();
  await page.goto('/study/#practice');
  await page.getByRole('button', {name:'開始練習', exact:true}).click();
  await expect(page.getByRole('note', {name:'公式排版載入失敗'})).toContainText('$x^2$');
  await expect(page.locator('.question-instruction script')).toHaveCount(0);
  await page.locator('.option').first().click();
  await expect(page.locator('.option').first()).toHaveAttribute('aria-checked', 'true');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  await page.screenshot({path: 'test-results/formula-failure-mobile.png', fullPage: true});
});
