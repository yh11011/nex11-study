import {test,expect} from '@playwright/test';
async function login(page:any){
 await page.goto('/study/');await page.getByLabel('帳號或 Email').fill('yh-test');await page.getByLabel('密碼',{exact:true}).fill('study-test-password');await page.getByRole('button',{name:'進入 Study',exact:true}).click();await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();await page.goto('/study/#ctf');
}
test('40-node path, independent solve, next, hints, refresh and private solution',async({page})=>{
 await login(page);
 await expect(page.getByRole('heading',{name:'CTF Learning Path',exact:true})).toBeVisible();
 await expect(page.locator('.series-question')).toHaveCount(40);
 await page.getByRole('button',{name:'Encoding Relay',exact:true}).click();
 await expect(page.getByLabel('Learning Card')).toHaveCount(0);
 await expect(page.locator('pre').filter({hasText:'教師驗證旗標'})).toHaveCount(0);
 await page.getByRole('button',{name:'Start Challenge',exact:true}).click();
 await expect(page.getByText('附件可在下方下載',{exact:false})).toBeVisible();
 const answer=await page.evaluate(async()=>{
  const headers={Authorization:'Bearer '+localStorage.getItem('study_token')};
  const q=await (await fetch('/study/api/library/edu-encoding-relay',{headers})).json();
  const text=await (await fetch('/study/api/library/edu-encoding-relay/files/'+q.assets[0].index,{headers})).text();
  const b64=text.match(/.{2}/g)!.map((h:string)=>String.fromCharCode(parseInt(h,16))).join('');return atob(b64);
 });
 await page.getByLabel('Flag',{exact:true}).fill(answer);await page.getByRole('button',{name:'驗證旗標',exact:true}).click();
 await expect(page.getByText('✓ Solved',{exact:false})).toBeVisible();
 await expect(page.getByLabel('Learning Card')).toBeVisible();
 await page.getByRole('button',{name:/Next Challenge/}).click();
 await expect(page.getByRole('heading',{name:'File Triage 101',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Hint 1',exact:true}).click();
 await expect(page.getByText('協助紀錄：hint 1')).toBeVisible();
 await page.reload();await page.getByRole('button',{name:'File Triage 101',exact:true}).click();
 await expect(page.getByText('協助紀錄：hint 1')).toBeVisible();
 await expect(page.getByText('△ Assisted',{exact:false})).toBeVisible();
 await page.getByText('揭露解答（會記錄為已看解答）',{exact:true}).click();
 await expect(page.getByText('! Solution Viewed',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'開始同概念補強題 →',exact:true}).click();
 await expect(page.getByRole('heading',{name:'File Triage 101 · Reinforcement',exact:true})).toBeVisible();
 await page.setViewportSize({width:390,height:844});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)).toBe(false);
 await page.screenshot({path:'test-results/ctf-path-mobile.png',fullPage:true});
});
test('path remains readable on desktop and Browse All Challenges works',async({page})=>{
 await login(page);await expect(page.locator('.series-question')).toHaveCount(40);
 await page.screenshot({path:'test-results/ctf-path-desktop.png',fullPage:true});
 await page.getByRole('button',{name:'Browse All Challenges',exact:true}).click();
 await expect(page.locator('.series-card')).toHaveCount(7);
 await page.getByRole('button',{name:'← CTF Learning Path',exact:true}).click();
 await expect(page.locator('.series-question')).toHaveCount(40);
});

test('real local sandbox starts from UI, connects, resets and stops',async({page,context})=>{
 test.setTimeout(120000);
 await login(page);
 await page.getByRole('button',{name:'no-pass-needed',exact:true}).click();
 await page.getByRole('button',{name:'Start Challenge',exact:true}).click();
 await expect(page.getByText('Health: OK',{exact:false})).toBeVisible({timeout:45000});
 const address=await page.locator('a[href^="http://127.0.0.1:"]').getAttribute('href');
 expect(address).toMatch(/^http:\/\/127\.0\.0\.1:\d+$/);
 const sandbox=await context.newPage();
 await sandbox.route('**/*',route=>new URL(route.request().url()).hostname==='127.0.0.1'?route.continue():route.abort());
 const response=await sandbox.goto(address!);expect(response?.status()).toBeLessThan(500);
 await expect(sandbox.locator('body')).not.toBeEmpty();await sandbox.close();
 await page.getByRole('button',{name:'Reset Sandbox',exact:true}).click();
 await expect(page.getByRole('button',{name:'Start Challenge',exact:true})).toBeEnabled({timeout:45000});
 await expect(page.getByText('Health: OK',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'Stop Sandbox',exact:true}).click();
 await expect(page.getByText('Health: OK',{exact:false})).toHaveCount(0);
});
