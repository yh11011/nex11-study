import {test,expect,Page} from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const catalog=JSON.parse(fs.readFileSync(process.env.STUDY_CATALOG||path.resolve('data/catalog.json'),'utf8'));
const bank=new Map<string,any>(catalog.questions.filter((q:any)=>q.subject==='機車筆試').map((q:any)=>[q.source_id,q]));
async function login(page:Page,name:string){
  await page.goto('/study/');
  await page.getByLabel('帳號或 Email').fill(name);
  await page.getByLabel('密碼',{exact:true}).fill('study-test-password');
  await page.getByRole('button',{name:'進入 Study'}).click();
  await page.getByRole('link',{name:'機車筆試',exact:true}).click();
  await expect(page.getByRole('heading',{name:'先找弱點，再把分數補起來。'})).toBeVisible();
}
async function start(page:Page,label:string){
  const response=page.waitForResponse(r=>/\/api\/sessions\/[^/]+$/.test(new URL(r.url()).pathname)&&r.request().method()==='GET');
  await page.getByRole('button',{name:label,exact:true}).click();
  const s=await(await response).json();
  await expect(page.locator('.question-panel')).toBeVisible();return s;
}
async function answer(page:Page,s:any,wrong:number){
  for(let i=0;i<s.questions.length;i++){
    await page.getByRole('button',{name:`前往第 ${i+1} 題`,exact:true}).click();
    if(s.questions[i].images.length){
      const img=page.locator('.question-panel img').first();
      await expect(img).toBeVisible();
      await expect.poll(()=>img.evaluate((e:HTMLImageElement)=>e.naturalWidth)).toBeGreaterThan(0);
    }
    const key=Number(bank.get(s.questions[i].source_id).correct[0])-1;
    await page.locator('.option').nth(i<wrong?(key+1)%3:key).click();
    if(i===0)await page.getByRole('button',{name:'不確定',exact:true}).click();
  }
  await page.getByRole('button',{name:'交卷',exact:true}).click();
  await page.getByRole('button',{name:'確認交卷',exact:true}).click();
  await expect(page.getByRole('heading',{name:'這一組，練習完成。'})).toBeVisible();
  await page.getByRole('button',{name:'查看弱點與下一步'}).click();
}

test('motorcycle diagnostic, adaptive paper, private answers and mobile resume',async({page})=>{
  test.setTimeout(150000);
  expect(bank.size).toBeGreaterThanOrEqual(100);
  const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
  await login(page,'motorcycle-flow');
  const first=await start(page,'開始 50 題診斷');
  expect(first.questions).toHaveLength(50);
  expect(first.questions[0].answer).toBeUndefined();
  await page.locator('.option').nth(1).click();
  await page.reload();
  await expect(page.locator('.option').nth(1)).toHaveAttribute('aria-checked','true');
  await answer(page,first,12);
  await expect(page.getByRole('heading',{name:'診斷完成，先看弱點再做第二份'})).toBeVisible();
  await page.locator('.motorcycle-page details').first().locator('summary').click();
  await expect(page.locator('.motorcycle-explanation').first()).toBeVisible();
  await page.screenshot({path:'test-results/motorcycle-diagnostic-desktop.png',fullPage:true});
  const second=await start(page,'開始第二份 50 題');
  expect(second.questions.every((q:any)=>!first.questions.some((p:any)=>p.source_id===q.source_id))).toBeTruthy();
  await page.setViewportSize({width:390,height:844});
  await page.reload();
  await expect(page.locator('.question-panel')).toBeVisible();
  await answer(page,second,0);
  await expect(page.getByRole('heading',{name:'達本站練習目標',exact:true})).toBeVisible();
  await expect(page.getByRole('link',{name:'危險感知影片練習'})).toHaveAttribute('href','https://hpt.thb.gov.tw/');
  await page.screenshot({path:'test-results/motorcycle-result-mobile.png',fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
  expect(errors).toEqual([]);
});
