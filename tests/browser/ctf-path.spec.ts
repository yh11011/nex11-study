import {test,expect} from '@playwright/test';
async function login(page:any){
 await page.goto('/study/');await page.getByLabel('帳號或 Email').fill('yh-test');await page.getByLabel('密碼',{exact:true}).fill('study-test-password');await page.getByRole('button',{name:'進入 Study',exact:true}).click();await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();await page.goto('/study/#ctf');
}
test('40-node path, independent solve, next, hints, refresh and private solution',async({page})=>{
 await login(page);
 await expect(page.getByRole('heading',{name:'CTF 學習主線',exact:true})).toBeVisible();
 await expect(page.locator('.series-question')).toHaveCount(40);
 await page.getByRole('button',{name:'Encoding Relay',exact:true}).click();
 await expect(page.getByLabel('學習卡')).toHaveCount(0);
 await expect(page.locator('pre').filter({hasText:'教師驗證旗標'})).toHaveCount(0);
 await page.getByRole('button',{name:'開始練習',exact:true}).click();
 await expect(page.getByText('附件可在題目區下載',{exact:false})).toBeVisible();
 const answer=await page.evaluate(async()=>{
  const headers={Authorization:'Bearer '+localStorage.getItem('study_token')};
  const q=await (await fetch('/study/api/library/edu-encoding-relay',{headers})).json();
  const text=await (await fetch('/study/api/library/edu-encoding-relay/files/'+q.assets[0].index,{headers})).text();
  const b64=text.match(/.{2}/g)!.map((h:string)=>String.fromCharCode(parseInt(h,16))).join('');return atob(b64);
 });
 await page.getByLabel('Flag',{exact:true}).fill(answer);await page.getByRole('button',{name:'驗證旗標',exact:true}).click();
 await expect(page.getByText('✓ 已解出',{exact:false})).toBeVisible();
 await expect(page.getByLabel('學習卡')).toBeVisible();
 await page.getByRole('button',{name:/下一題/}).click();
 await expect(page.getByRole('heading',{name:'File Triage 101',exact:true})).toBeVisible();
 await page.getByText('提示與協助紀錄',{exact:true}).click();
 await page.getByRole('button',{name:'提示 1',exact:true}).click();
 await expect(page.getByText('協助紀錄：提示 1')).toBeVisible();
 await page.reload();await page.getByRole('button',{name:'File Triage 101',exact:true}).click();
 await page.getByText('提示與協助紀錄',{exact:true}).click();
 await expect(page.getByText('協助紀錄：提示 1')).toBeVisible();
 await expect(page.getByText('△ 已使用提示',{exact:false})).toBeVisible();
 await page.getByText('揭露解答（會記錄為已看解答）',{exact:true}).click();
 await expect(page.getByText('! 已看解答',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'開始同概念補強題 →',exact:true}).click();
 await expect(page.getByRole('heading',{name:'File Triage 101 · Reinforcement',exact:true})).toBeVisible();
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)).toBe(false);
 await page.screenshot({path:'test-results/ctf-path-mobile.png',fullPage:true});
});
test('path remains readable on desktop and 瀏覽全部題目 works',async({page})=>{
 await login(page);await expect(page.locator('.series-question')).toHaveCount(40);
 await page.screenshot({path:'test-results/ctf-path-desktop.png',fullPage:true});
 await page.getByRole('button',{name:'瀏覽全部題目',exact:true}).click();
 await expect(page.locator('.series-card')).toHaveCount(7);
 await page.getByRole('button',{name:'← CTF 學習主線',exact:true}).click();
 await expect(page.locator('.series-question')).toHaveCount(40);
});

test('real local sandbox starts from UI, connects, resets and stops',async({page,context})=>{
 test.setTimeout(120000);
 await login(page);
 await page.getByRole('button',{name:'no-pass-needed',exact:true}).click();
 await page.getByRole('button',{name:'開始練習',exact:true}).click();
 await expect(page.getByText('環境狀態：正常',{exact:false})).toBeVisible({timeout:45000});
 const address=await page.locator('a[href^="http://127.0.0.1:"]').getAttribute('href');
 expect(address).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
 const sandbox=await context.newPage();
 await sandbox.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 const response=await sandbox.goto(address!);expect(response?.status()).toBeLessThan(500);
 await expect(sandbox.locator('body')).not.toBeEmpty();await sandbox.close();
 await page.getByRole('button',{name:'重設沙盒',exact:true}).click();
 await expect(page.getByRole('button',{name:'開始練習',exact:true})).toBeEnabled({timeout:45000});
 await expect(page.getByText('環境狀態：正常',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'停止沙盒',exact:true}).click();
 await expect(page.getByText('環境狀態：正常',{exact:false})).toHaveCount(0);
});

test('workspace submits once with Enter, keeps errors local and retries refresh',async({page})=>{
 await login(page);await page.getByRole('button',{name:'Encoding Relay',exact:true}).click();
 const flag=page.getByLabel('Flag',{exact:true});
 await flag.fill('   ');await expect(page.getByRole('button',{name:'驗證旗標',exact:true})).toBeDisabled();
 let requests=0;let release:()=>void=()=>{};
 const pending=new Promise<void>(resolve=>{release=resolve});
 await page.route('**/library/edu-encoding-relay/flag',async route=>{requests++;await pending;await route.fulfill({json:{correct:false}})});
 await flag.fill('flag{wrong}');await flag.press('Enter');
 await expect(page.getByRole('button',{name:'驗證中…'})).toBeDisabled();await flag.press('Enter');release();
 await expect(page.getByText('旗標不正確，請再檢查',{exact:true})).toBeVisible();expect(requests).toBe(1);
 await expect(flag).toHaveValue('flag{wrong}');
 await expect(page.getByRole('button',{name:'驗證旗標',exact:true})).toBeEnabled();
 await page.unroute('**/library/edu-encoding-relay/flag');
 await page.route('**/library/edu-encoding-relay/flag',r=>r.abort());await flag.press('Enter');
 await expect(page.locator('#ctf-flag-result')).not.toHaveText('旗標不正確，請再檢查');
 await expect(page.getByRole('button',{name:'驗證旗標',exact:true})).toBeEnabled();await expect(flag).toHaveValue('flag{wrong}');
 await expect(page.getByRole('button',{name:'驗證旗標',exact:true})).toBeEnabled();
 await page.unroute('**/library/edu-encoding-relay/flag');
 await page.route('**/library/edu-encoding-relay/flag',r=>r.fulfill({json:{correct:true}}));
 await page.route('**/ctf/path',r=>r.abort());await flag.press('Enter');
 await expect(page.getByText('旗標正確，已記錄解出！',{exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'重試更新',exact:true})).toBeVisible();
 await page.unroute('**/ctf/path');await page.getByRole('button',{name:'重試更新',exact:true}).click();
 await expect(page.getByRole('button',{name:'重試更新',exact:true})).toHaveCount(0);
 await page.screenshot({path:'test-results/ctf-workspace-desktop.png',fullPage:true});
 await page.getByRole('button',{name:/下一題/}).click();await expect(flag).toHaveValue('');await expect(page.locator('#ctf-flag-result')).toBeEmpty();
 await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'前往提交 Flag ↓'}).click();await expect(flag).toBeFocused();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)).toBe(false);
 await page.screenshot({path:'test-results/ctf-workspace-mobile.png',fullPage:true});
});

test('workspace restores notes, guards lost drafts and retries solution loading',async({page})=>{
 await login(page);await page.getByRole('button',{name:'Encoding Relay',exact:true}).click();
 await page.locator('.ctf-notes summary').click();await page.getByLabel('練習筆記',{exact:true}).fill('草稿跨題保留');
 await page.getByRole('button',{name:/下一題/}).click();await page.getByRole('button',{name:'← 返回清單',exact:true}).click();
 await page.getByRole('button',{name:'Encoding Relay',exact:true}).click();
 await expect(page.getByLabel('練習筆記',{exact:true})).toHaveValue('草稿跨題保留');
 await page.getByRole('button',{name:'保存進度',exact:true}).click();await expect(page.getByText('筆記已儲存',{exact:true})).toBeVisible();
 await expect(page.locator('.ctf-notes summary')).toHaveText('練習筆記 · 已保存');
 await page.evaluate(()=>{const original=Storage.prototype.setItem;Storage.prototype.setItem=function(key,value){if(key.startsWith('study_library_draft:'))throw new Error('quota');return original.call(this,key,value)}});
 await page.getByLabel('練習筆記',{exact:true}).fill('無法寫入本機');
 await expect(page.getByText('無法儲存本機草稿，請先保存進度再離開。',{exact:true})).toBeVisible();
 page.once('dialog',dialog=>dialog.dismiss());await page.getByRole('button',{name:/下一題/}).click();
 await expect(page.getByRole('heading',{name:'Encoding Relay',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'保存進度',exact:true}).click();await expect(page.locator('.ctf-notes summary')).toHaveText('練習筆記 · 已保存');
 await page.route('**/library/edu-encoding-relay/solution',r=>r.abort());
 await page.getByText('揭露解答（會記錄為已看解答）',{exact:true}).click();
 await expect(page.getByRole('button',{name:'重試讀取解答',exact:true})).toBeVisible();
 await page.unroute('**/library/edu-encoding-relay/solution');await page.getByRole('button',{name:'重試讀取解答',exact:true}).click();
 await expect(page.getByRole('button',{name:'重試讀取解答',exact:true})).toHaveCount(0);
 await expect(page.getByText('! 已看解答',{exact:true})).toBeVisible();
});
