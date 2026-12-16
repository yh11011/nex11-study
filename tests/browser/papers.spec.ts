import {test,expect} from '@playwright/test';

async function login(page:any,name='yh-test') {
 await page.goto('/study/');
 await page.getByLabel('帳號或 Email').fill(name);
 await page.getByLabel('密碼',{exact:true}).fill('study-test-password');
 await page.getByRole('button',{name:'進入 Study'}).click();
 await expect(page.getByRole('heading',{name:'今天，往前一點點。'})).toBeVisible();
}

test('owner reads previously missing term paper, navigates pages and saves paper progress',async({page})=>{
 const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await login(page);
 await page.goto('/study/#practice');
 await page.getByRole('link',{name:'閱讀全部段考原卷與逐題索引 →'}).click();
 await expect(page.getByRole('heading',{name:'段考歷屆原卷'})).toBeVisible();
 await expect(page.locator('.subject-card')).toHaveCount(155);
 await page.getByLabel('搜尋題目或年度').fill('112 學年度高二數學 B');
 await page.locator('.subject-card').first().click();
 await expect(page.getByRole('region',{name:'完整原卷閱讀'})).toBeVisible();
 await expect(page.locator('.paper-sheet img')).toBeVisible();
 await expect.poll(()=>page.locator('.paper-sheet img').evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await page.getByRole('button',{name:'原卷下一頁',exact:true}).click();
 await expect(page.getByLabel('原卷頁次')).toHaveValue('2');
 await expect(page.locator('.paper-sheet img')).toHaveAttribute('alt',/第 2 頁/);
 await expect.poll(()=>page.locator('.paper-sheet img').evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await page.getByLabel('練習筆記').fill('isolated paper progress');
 await page.getByRole('button',{name:'保存進度'}).click();
 await expect(page.getByRole('status')).toContainText('筆記已儲存');
 await page.screenshot({path:'test-results/term-original-paper-desktop.png',fullPage:true});
 expect(errors).toEqual([]);
});

test('GSAT writing retains real prompt and owner can read rubric',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await login(page);
 await page.goto('/study/#gsat-archive');
 await page.getByLabel('搜尋題目或年度').fill('115');
 await page.getByLabel('分類').selectOption('國寫');
 await page.locator('.subject-card').click();
 await expect(page.locator('.paper-sheet img')).toBeVisible();
 const select=page.getByLabel('定位題目');
 await expect(select.locator('option')).toHaveCount(3);
 await select.selectOption({index:1});
 await page.getByText('逐題文字（輔助定位）',{exact:true}).click();
 await expect(page.locator('.paper-question')).toContainText('愛的迫降');
 await page.getByRole('button',{name:'查看參考答案'}).click();
 await expect(page.locator('.paper-answer')).toContainText('評分');
 await page.getByLabel('原卷縮放').selectOption('200');
 await expect(page.locator('.paper-sheet img')).toHaveAttribute('style',/200%/);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
 await page.screenshot({path:'test-results/gsat-original-paper-mobile.png',fullPage:true});
});

test('student cannot access private term materials or GSAT answers',async({page})=>{
 await login(page,'student');
 await page.goto('/study/#term');
 await expect(page.locator('.subject-card')).toHaveCount(0);
 await page.goto('/study/#gsat-archive');
 await page.locator('.subject-card').first().click();
 await expect(page.locator('.paper-sheet img')).toBeVisible();
 await expect(page.getByLabel('閱讀附件').locator('option')).toHaveCount(1);
 await expect(page.getByRole('button',{name:'查看參考答案'})).toHaveCount(0);
});

test('late answer response is discarded after changing the selected question',async({page})=>{
 await login(page);
 await page.goto('/study/#gsat-archive');
 await page.getByLabel('分類').selectOption('國寫');
 await page.getByLabel('搜尋題目或年度').fill('115');
 await page.locator('.subject-card').click();
 const select=page.getByLabel('定位題目');
 await expect(select.locator('option')).toHaveCount(3);
 await select.selectOption({index:1});
 let release:()=>void=()=>{};
 const waiting=new Promise<void>(resolve=>{release=resolve});
 let entered:()=>void=()=>{};
 const started=new Promise<void>(resolve=>{entered=resolve});
 await page.route('**/questions/*/answer',async route=>{
  entered();await waiting;
  await route.fulfill({json:{answer:'OLD QUESTION ANSWER',explanation:''}});
 });
 await page.getByRole('button',{name:'查看參考答案'}).click();
 await started;
 await select.selectOption({index:2});
 const reply=page.waitForResponse(r=>r.url().endsWith('/answer'));
 release();
 await (await reply).finished();
 await page.evaluate(()=>new Promise<void>(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
 await expect(page.locator('.paper-answer')).toHaveCount(0);
 await expect(page.getByText('OLD QUESTION ANSWER',{exact:true})).toHaveCount(0);
});

test('PDF-only scanned paper has real question numbers and preserves pending review',async({page})=>{
 await login(page);
 await page.goto('/study/#term');
 await page.getByLabel('搜尋題目或年度').fill('112');
 await page.getByLabel('分類').selectOption('公民');
 await page.locator('.subject-card').filter({hasText:'下學期第 3 次段考'}).click();
 const select=page.getByLabel('定位題目');
 // Fifty actual questions, plus the whole-paper option; never five scanned pages.
 await expect(select.locator('option')).toHaveCount(51);
 await select.selectOption({index:35});
 await expect(page.getByLabel('原卷頁次')).toHaveValue('3');
 await expect(page.locator('.paper-question')).toContainText('尚待逐題校對');
 await expect(page.locator('.paper-answer')).toHaveCount(0);
 await select.selectOption({index:50});
 await expect(page.getByLabel('原卷頁次')).toHaveValue('4');
 await expect.poll(()=>page.locator('.paper-sheet img').evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await page.screenshot({path:'test-results/pdf-only-question-index.png',fullPage:true});
});

test('paper progress draft survives back navigation and reload; save clears only accepted draft',async({page})=>{
 await login(page);
 await page.goto('/study/#term');
 await page.locator('.subject-card').first().click();
 await page.getByLabel('練習筆記').fill('未保存的原卷筆記');
 await page.getByRole('button',{name:'← 返回清單',exact:true}).click();
 await page.locator('.subject-card').first().click();
 await expect(page.getByLabel('練習筆記')).toHaveValue('未保存的原卷筆記');
 await expect(page.getByText('已還原未保存的練習草稿。')).toBeVisible();
 page.on('dialog',d=>d.accept());
 await page.reload();
 await page.locator('.subject-card').first().click();
 await expect(page.getByLabel('練習筆記')).toHaveValue('未保存的原卷筆記');
 let release:()=>void=()=>{},entered:()=>void=()=>{};
 const waiting=new Promise<void>(r=>{release=r}),started=new Promise<void>(r=>{entered=r});
 await page.route('**/library/*/progress',async route=>{entered();await waiting;await route.continue()});
 await page.getByRole('button',{name:'保存進度',exact:true}).click();
 await started;
 await page.getByLabel('練習筆記').fill('儲存期間新增的內容');
 release();
 await expect(page.getByText('筆記已儲存',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'← 返回清單',exact:true}).click();
 await page.locator('.subject-card').first().click();
 await expect(page.getByLabel('練習筆記')).toHaveValue('儲存期間新增的內容');
 await page.unroute('**/library/*/progress');
 await page.getByRole('button',{name:'保存進度',exact:true}).click();
 await expect(page.getByText('筆記已儲存',{exact:true})).toBeVisible();
 expect(await page.evaluate(()=>Object.keys(localStorage).filter(k=>k.startsWith('study_library_draft:')).length)).toBe(0);
});

test('failed paper save preserves local draft and search matches question text',async({page})=>{
 await login(page);
 await page.goto('/study/#term');
 await page.locator('.subject-card').first().click();
 await page.getByLabel('練習筆記').fill('離線時仍要保留');
 await page.route('**/library/*/progress',route=>route.fulfill({status:503,json:{detail:'isolated save failed'}}));
 await page.getByRole('button',{name:'保存進度',exact:true}).click();
 await expect(page.getByRole('status')).toContainText('isolated save failed');
 await page.getByRole('button',{name:'← 返回清單',exact:true}).click();
 await page.locator('.subject-card').first().click();
 await expect(page.getByLabel('練習筆記')).toHaveValue('離線時仍要保留');
 await page.getByRole('button',{name:'← 返回清單',exact:true}).click();
 const searched=page.waitForResponse(r=>r.url().includes('/api/library?')&&r.url().includes('q=%E5%BD%88%E7%B0%A7'));
 await page.getByLabel('搜尋題目或年度').fill('彈簧');
 await searched;
 await expect.poll(()=>page.locator('.subject-card').count()).toBeGreaterThan(0);
 await expect(page.locator('.subject-card').filter({hasText:'物理'}).first()).toBeVisible();
});

test('term reader labels missing source answers explicitly',async({page})=>{
 await login(page);
 await page.goto('/study/#term');
 await page.getByLabel('搜尋題目或年度').fill('112 學年度高二國寫');
 await page.locator('.subject-card').first().click();
 await expect(page.getByRole('region',{name:'完整原卷閱讀'})).toBeVisible();
 await expect(page.getByLabel('閱讀附件').locator('option').first()).toHaveText('完整原卷（來源未附答案）');
 await expect(page.getByText('來源未附答案或評分原則，仍待補件',{exact:true})).toBeVisible();
 await expect(page.locator('.paper-sheet img')).toBeVisible();
 await expect.poll(()=>page.locator('.paper-sheet img').evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await page.screenshot({path:'test-results/term-source-answer-missing.png',fullPage:true});
});
