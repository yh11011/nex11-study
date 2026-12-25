import {test,expect} from '@playwright/test';
async function login(page:any,name='yh-test') {
  await page.goto('/study/');await page.getByLabel('帳號或 Email').fill(name);await page.getByLabel('密碼',{exact:true}).fill('study-test-password');await page.getByRole('button',{name:'進入 Study'}).click();
  await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();await page.goto('/study/#apcs');
}
test('APCS concepts, Python draft recovery and asynchronous judge',async({page})=>{
  await login(page);await expect(page.getByRole('heading',{name:'程式，一題一題練。'})).toBeVisible();
  await page.getByRole('tab',{name:/觀念（理論）/}).click();
  await expect(page.getByRole('heading',{name:'選擇觀念（理論）題語言'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'測試觀念題'})).toHaveCount(0);
  await page.locator('.apcs-lang-card').first().click();
  await page.getByRole('heading',{name:'測試觀念題'}).click();
  await page.getByLabel('5',{exact:true}).check();await page.getByRole('button',{name:'交卷並檢討'}).click();await expect(page.locator('.apcs-result')).toContainText('通過');
  await page.getByRole('link',{name:/^← /}).click();
  await expect(page.getByRole('button',{name:'← 選擇語言'})).toBeVisible();
  await page.getByRole('tab',{name:/^實作/}).click();
  await expect(page.getByRole('group',{name:'實作難度分組'})).toBeVisible();
  await page.getByRole('group',{name:'實作難度分組'}).getByRole('button',{name:/初級/}).click();
  await page.getByRole('heading',{name:'測試加法'}).click();
  const code='print(sum(map(int, input().split())))';await page.getByLabel('你的程式').fill(code);
  await expect(page.getByRole('status')).toHaveText('草稿已同步');await page.reload();await expect(page.getByLabel('你的程式')).toHaveValue(code);
  await page.getByRole('button',{name:'範例試跑'}).click();await expect(page.locator('.apcs-result')).toContainText('範例通過（不計整題完成）');
  await page.getByRole('button',{name:'提交評測'}).click();await expect(page.locator('.apcs-result')).toContainText('通過 2 / 2 組');
  await page.getByRole('button',{name:'顯示參考解答'}).click();await expect(page.locator('.apcs-solution')).toContainText('參考解答');
  await page.getByRole('link',{name:'← APCS 題庫'}).click();
  await page.getByRole('tab',{name:/^全部/}).click();
  await page.getByRole('button',{name:/詳細篩選/}).click();
  await page.getByLabel('進度',{exact:true}).selectOption('solved');
  await expect(page.locator('.apcs-card')).toHaveCount(2);
});
test('Home category picker routes into APCS level grouping and filters cleanly',async({page})=>{
  await page.goto('/study/');await page.getByLabel('帳號或 Email').fill('yh-test');await page.getByLabel('密碼',{exact:true}).fill('study-test-password');await page.getByRole('button',{name:'進入 Study'}).click();
  await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();
  await expect(page.locator('.subject-card')).toHaveCount(7);
  await page.getByRole('button',{name:'篩選詳細類別'}).click();
  const dialog=page.getByRole('dialog',{name:'詳細類別篩選'});
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button',{name:/實作 · 初級/}).click();
  await expect(page.getByRole('heading',{name:'程式，一題一題練。'})).toBeVisible();
  await expect(page.locator('.apcs-card')).toHaveCount(1);
  await expect(page.getByRole('heading',{name:'測試加法'})).toBeVisible();
  await page.getByRole('group',{name:'實作難度分組'}).getByRole('button',{name:/^高級/}).click();
  await expect(page.getByText('目前篩選條件沒有符合的題目。')).toBeVisible();
  await page.getByRole('button',{name:'清除篩選，查看全部 APCS 題目'}).click();
  await expect(page.locator('.apcs-lang-card')).toHaveCount(1);
  await expect(page.locator('.apcs-card')).toHaveCount(1);
  await page.screenshot({path:'test-results/apcs-grouped-desktop.png',fullPage:true});
});
test('APCS private bank is unavailable to another account',async({page})=>{
  await login(page,'student');await expect(page.getByText('此帳號目前沒有可存取的歷屆題目，仍可使用原創練習。')).toBeVisible();
  await page.goto('/study/#apcs/fixture-code');await expect(page.getByRole('alert')).toContainText('找不到題目');
});
test('APCS mobile workspace fits and preserves local draft on navigation',async({page})=>{
  await page.setViewportSize({width:390,height:844});await login(page);await page.getByRole('heading',{name:'測試加法'}).click();await page.getByLabel('你的程式').fill('print(9)');
  await page.getByRole('link',{name:'← APCS 題庫'}).click();await page.getByRole('heading',{name:'測試加法'}).click();await expect(page.getByLabel('你的程式')).toHaveValue('print(9)');
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
  await page.screenshot({path:'test-results/apcs-mobile.png',fullPage:true});
});
