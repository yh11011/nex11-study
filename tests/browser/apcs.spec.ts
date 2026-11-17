import {test,expect} from '@playwright/test';
async function login(page:any,name='yh-test') {
  await page.goto('/study/');await page.getByLabel('帳號或 Email').fill(name);await page.getByLabel('密碼',{exact:true}).fill('study-test-password');await page.getByRole('button',{name:'進入 Study'}).click();
  await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();await page.goto('/study/#apcs');
}
test('APCS concepts, Python draft recovery and asynchronous judge',async({page})=>{
  await login(page);await expect(page.getByRole('heading',{name:'程式，一題一題練。'})).toBeVisible();
  await page.getByLabel('題型',{exact:true}).selectOption('concept');await page.getByRole('heading',{name:'測試觀念題'}).click();
  await page.getByLabel('5',{exact:true}).check();await page.getByRole('button',{name:'交卷並檢討'}).click();await expect(page.locator('.apcs-result')).toContainText('通過');
  await page.getByRole('link',{name:'← APCS 題庫'}).click();await page.getByLabel('題型',{exact:true}).selectOption('coding');await page.getByRole('heading',{name:'測試加法'}).click();
  const code='print(sum(map(int, input().split())))';await page.getByLabel('你的程式').fill(code);
  await expect(page.getByRole('status')).toHaveText('草稿已同步');await page.reload();await expect(page.getByLabel('你的程式')).toHaveValue(code);
  await page.getByRole('button',{name:'範例試跑'}).click();await expect(page.locator('.apcs-result')).toContainText('範例通過（不計整題完成）');
  await page.getByRole('button',{name:'提交評測'}).click();await expect(page.locator('.apcs-result')).toContainText('通過 2 / 2 組');
  await page.getByRole('button',{name:'顯示參考解答'}).click();await expect(page.locator('.apcs-solution')).toContainText('參考解答');
  await page.getByRole('link',{name:'← APCS 題庫'}).click();await page.getByLabel('題型',{exact:true}).selectOption('all');await page.getByLabel('進度',{exact:true}).selectOption('solved');await expect(page.locator('.apcs-card')).toHaveCount(2);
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
