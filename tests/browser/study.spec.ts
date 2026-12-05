import { test, expect } from "@playwright/test";
async function handInAndReview(page: any) {
  await page.getByRole('button', {name:'交卷', exact:true}).click();
  await page.getByRole('button', {name:'確認交卷', exact:true}).click();
  await page.getByRole('button', {name:'查看全部已答題', exact:true}).click();
}

async function login(page: any, name = "student") {
  await page.goto("/study/");
  await page.getByLabel("帳號或 Email").fill(name);
  await page.getByLabel("密碼", { exact: true }).fill("study-test-password");
  await page.getByRole("button", { name: "進入 Study" }).click();
  await expect(
    page.getByRole("heading", { name: "今天，往前一點點。" }),
  ).toBeVisible();
  await expect(page.locator(".learning-tracks .subject-card").filter({hasText:"段考"})).toBeVisible();
}
test("desktop: login, drafts, automatic grading, history and concept navigation", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await login(page);
  await page.screenshot({
    path: "test-results/study-home-desktop.png",
    fullPage: true,
  });
  await page.goto("/study/#practice");
  await page.getByRole("button", { name: "開始練習", exact: true }).click();
  await expect(page.locator(".question-panel")).toBeVisible();
  await expect(page.locator(".question-instruction")).toBeVisible();
  await expect(page.getByLabel("內容校對狀態")).toHaveText(/題幹與答案(已校對|待校對)/);
  await expect(page.locator(".question-image")).toHaveCount(0);
  await expect(page.getByText("參考答案", { exact: true })).toHaveCount(0);
  await page
    .locator(".option")
    .filter({ has: page.locator("input[value]") })
    .count();
  await page.locator(".option").nth(3).click();
  await page.getByText("筆記與把握度（選填）", {exact:true}).click();
  await page
    .getByPlaceholder("記下思路，或卡住的地方…")
    .fill("判斷象限再比較。");
  await expect.poll(() => page.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith("study_draft:")).length)).toBeGreaterThan(0);
  await page.reload();
  await page.getByText("筆記與把握度（選填）", {exact:true}).click();
  await expect(page.getByPlaceholder("記下思路，或卡住的地方…")).toHaveValue(
    "判斷象限再比較。",
  );
  await expect(page.locator(".option").nth(3)).toHaveAttribute("aria-checked", "true");
  await handInAndReview(page);
  await expect(page.locator(".result-banner")).toContainText("答對");
  await page.screenshot({
    path: "test-results/study-question-desktop.png",
    fullPage: true,
  });
  await page.getByRole("link", { name: "同觀念再練" }).click();
  await expect(page.getByLabel("知識點", { exact: true })).not.toHaveValue("");
  await page.getByRole("link", { name: "作答紀錄", exact: true }).click();
  await expect(page.locator(".history-row")).toHaveCount(1);
  await page.locator(".history-row").first().click();
  await expect(page.locator(".result-banner")).toContainText("答對");
  expect(errors).toEqual([]);
});
test("school exam uses subject dropdown and exam-or-concept selection", async ({page}) => {
  await login(page,"exam-filter-student");
  await page.goto("/study/#practice");
  await expect(page.getByLabel("選擇科目")).toHaveValue("數學 A");
  await expect(page.getByLabel("選題方式")).toHaveValue("exam");
  await expect(page.getByLabel("段考次別").locator("option")).toHaveCount(4);
  await page.getByLabel("選擇科目").selectOption("物理");
  await page.getByLabel("段考次別").selectOption("1");
  await page.getByLabel("學期", {exact:true}).selectOption("2");
  await page.getByRole("button",{name:"開始練習",exact:true}).click();
  await expect(page.locator(".question-panel")).toBeVisible();
  await expect(page.getByRole("heading",{name:"物理練習"})).toBeVisible();
  await page.goto("/study/#practice");
  await page.getByLabel("選題方式").selectOption("concept");
  await expect(page.getByLabel("知識點")).toBeVisible();
  await expect(page.getByLabel("段考次別")).toHaveCount(0);
});
test("mobile: written self-assessment and text-only layout", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page, "mobile-student");
  await page.screenshot({
    path: "test-results/study-home-mobile.png",
    fullPage: true,
  });
  await page.goto("/study/#practice");
  await page.getByRole("button", { name: "開始練習", exact: true }).click();
  await expect(page.locator(".question-nav button")).toHaveCount(10);
  await page.getByRole("button", { name: "前往第 5 題", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "你的答案" })).toBeVisible();
  await page.getByRole("textbox", { name: "你的答案" }).fill("2");
  await handInAndReview(page);
  await expect(page.locator(".result-banner")).toContainText("待自評");
  await page.getByRole("button", { name: "部分正確", exact: true }).click();
  await expect(page.locator(".result-banner")).toContainText("部分正確");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.screenshot({
    path: "test-results/study-written-mobile.png",
    fullPage: true,
  });
  await expect(page.locator(".question-image")).toHaveCount(0);
  await page.getByRole("link", { name: "學習分析", exact: true }).click();
  await expect(page.locator(".concept-row").filter({ hasText: "部分 1" })).toBeVisible();
  await page.screenshot({
    path: "test-results/study-analysis-mobile.png",
    fullPage: true,
  });
});
test("offline draft survives reload, and incomplete multi-select is wrong", async ({
  page,
  context,
}) => {
  await login(page, "offline-student");
  await page.goto("/study/#practice");
  await page.getByRole("button", { name: "開始練習", exact: true }).click();
  await page.getByRole("button", { name: "前往第 3 題", exact: true }).click();
  await expect(page.locator(".question-instruction")).toBeVisible();
  await context.setOffline(true);
  await page.locator(".option").first().click();
  await page.getByText("筆記與把握度（選填）", {exact:true}).click();
  await page.getByPlaceholder("記下思路，或卡住的地方…").fill("離線筆記");
  await expect(page.getByRole("alert")).toContainText("尚未同步");
  await context.setOffline(false);
  await expect.poll(() => page.evaluate(() => Object.keys(localStorage).filter(k => k.startsWith("study_draft:")).length)).toBeGreaterThan(0);
  await page.reload();
  // Resume selects first unanswered; return explicitly to the draft question.
  await page.getByRole("button", { name: "前往第 3 題", exact: true }).click();
  await page.getByText("筆記與把握度（選填）", {exact:true}).click();
  await expect(page.getByPlaceholder("記下思路，或卡住的地方…")).toHaveValue(
    "離線筆記",
  );
  await handInAndReview(page);
  await expect(page.locator(".result-banner")).toContainText("答錯");
});

test("APCS exercises are answered and graded entirely inside Study", async ({ page }) => {
  await login(page, "apcs-student");
  await page.getByRole("link", {name:"資訊類",exact:true}).click();
  await page.getByRole("button", {name:"APCS 程式識讀、演算法與資料結構"}).click();
  await page.getByRole("link", {name:"24 題原創練習 →"}).click();
  await expect(page.getByLabel("選擇科目")).toHaveValue("APCS");
  await page.getByRole("button", { name: "開始練習", exact: true }).click();
  await expect(page.locator(".question-panel")).toContainText("APCS 類型練習");
  await expect(page.locator(".question-panel a[target='_blank']")).toHaveCount(0);
  await expect(page.locator(".option")).toHaveCount(4);
  await page.locator(".option").first().click();
  await handInAndReview(page);
  await expect(page.locator(".result-banner")).toBeVisible();
  await expect(page.getByText("參考答案", { exact: true })).toBeVisible();
});

test('nex login, GSAT and private CTF boundary', async ({page})=>{
 await page.goto('/study/#gsat');
 await expect(page.getByRole('heading',{name:'使用 nex11 帳號登入'})).toBeVisible();
 await login(page);await page.goto('/study/#gsat');
 await expect(page.getByRole('heading',{name:'學測歷屆原卷'})).toBeVisible();
 await expect(page.locator('.subject-card')).toHaveCount(35);
 await page.locator('.subject-card').first().click();
 await expect(page.getByRole('button',{name:'下載 試題內容'})).toBeVisible();
 await expect(page.getByText('（私人）')).toHaveCount(0);
 await page.goto('/study/#ctf');
 await expect(page.getByText('CTF 題庫目前限 YH 個人帳號使用。')).toBeVisible();
});

test('Markdown autosave uses GitHub SHA',async({page})=>{
 let content='# 初始\n',sha='a'.repeat(40),writes=0;
 await page.route('**/study/api/notes/*',async r=>{
  if(r.request().method()==='PUT'){
   const body=r.request().postDataJSON();expect(body.sha).toBe(sha);content=body.content;sha='b'.repeat(40);writes++;
   await new Promise(resolve=>setTimeout(resolve,200));
   await r.fulfill({json:{sha,commit:'test',synced:true}});
  }else await r.fulfill({json:{name:'筆記.md',content,sha}});
 });
 await page.route('**/study/api/notes/index**',r=>r.fulfill({json:{head:'a'.repeat(40),files:[{name:'筆記.md',content:'',sha}]}}));
 await login(page);await page.goto('/study/editor/');
 await page.getByRole('button',{name:'筆記.md',exact:true}).click();
 await page.getByLabel('Markdown 筆記內容').fill('# 新內容\n\n測試自動同步');
 await expect(page.getByRole('status')).toContainText('已同步 GitHub',{timeout:10000});
 expect(writes).toBe(1);expect(content).toContain('測試自動同步');
 await page.reload();await page.getByRole('button',{name:'筆記.md',exact:true}).click();
 await expect(page.getByLabel('Markdown 筆記內容')).toHaveValue(content);
});

test('Markdown conflict preserves draft and renders remote for merging',async({page})=>{
 let content='# GitHub 原稿',sha='a'.repeat(40);
 await page.route('**/study/api/notes/*',async r=>{
  if(r.request().method()==='PUT') await r.fulfill({status:409,json:{detail:'GitHub 版本已變更'}});
  else await r.fulfill({json:{name:'衝突.md',content,sha}});
 });
 await page.route('**/study/api/notes/index**',r=>r.fulfill({json:{head:'a'.repeat(40),files:[{name:'衝突.md',content:'',sha}]}}));
 await login(page);await page.goto('/study/editor/');await page.getByRole('button',{name:'衝突.md',exact:true}).click();
 await page.getByLabel('Markdown 筆記內容').fill('# 我的未同步筆記');
 content='# Obsidian 的新內容';sha='b'.repeat(40);
 await expect(page.getByRole('status')).toContainText('GitHub 版本已變更',{timeout:10000});
 await page.getByRole('button',{name:'讀取 GitHub 最新版本'}).click();
 await expect(page.locator('pre.library-text')).toContainText('Obsidian 的新內容');
 await expect(page.getByLabel('Markdown 筆記內容')).toHaveValue('# 我的未同步筆記');
 await page.reload();await page.getByRole('button',{name:'衝突.md',exact:true}).click();
 await expect(page.getByLabel('Markdown 筆記內容')).toHaveValue('# 我的未同步筆記');
});


test('owner downloads RSA within series; blocked tasks remain gated',async({page})=>{
 await login(page,'yh-test');await page.goto('/study/#ctf');
 await page.getByRole('button',{name:'瀏覽全部題目',exact:true}).click();
 await expect(page.locator('.series-card')).toHaveCount(7);
 await page.getByRole('button',{name:/CRYPTO ·.*密碼學系列/}).click();
 await expect(page.getByLabel('作答條件')).toHaveValue('ready');
 await page.getByLabel('搜尋題目或年度').fill('obligatory-rsa');
 await page.getByRole('button',{name:'obligatory-rsa',exact:true}).click();
 await expect(page.getByText('原題為純文字參數題', {exact:false})).toBeVisible();
 const downloaded=page.waitForEvent('download');
 await page.getByRole('button',{name:'下載 obligatory-rsa-parameters.json （私人）',exact:true}).click();
 const file=await downloaded;expect(file.suggestedFilename()).toBe('obligatory-rsa-parameters.json');
 await page.getByRole('button',{name:'← 返回清單'}).click();
 await expect(page.getByRole('heading',{name:'密碼學系列',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'全部系列',exact:true}).click();
 await page.getByRole('button',{name:/WEB ·.*Web 安全系列/}).click();
 await page.getByLabel('搜尋題目或年度').fill('scp-terminal');
 await expect(page.locator('.series-question')).toHaveCount(0);
 await page.getByLabel('作答條件').selectOption('blocked');
 await page.getByRole('button',{name:'scp-terminal',exact:true}).click();
 await expect(page.getByText('目前無法完整作答')).toBeVisible();
 await expect(page.getByRole('button',{name:'驗證旗標',exact:true})).toBeDisabled();
});

test('restricted GSAT disappears from navigation and home',async({page})=>{
 await login(page);
 await page.route('**/study/api/access',r=>r.fulfill({json:{authenticated:true,gsat:false,ctf:false}}));
 await page.reload();
 await expect(page.locator('.subject-card')).toHaveCount(7);
 await expect(page.getByRole('link',{name:'學測',exact:true})).toHaveCount(0);
 await page.getByRole('button',{name:'篩選詳細類別'}).click();
 await expect(page.getByRole('dialog',{name:'詳細類別篩選'}).getByRole('tab',{name:'學測原卷'})).toHaveCount(0);
 await page.getByRole('button',{name:'關閉詳細類別篩選'}).click();
 await page.goto('/study/#gsat');
 await expect(page.getByText('此帳號沒有可存取的學測資料。')).toBeVisible();
});


test('series are ordered by difficulty and preserve completed progress',async({page})=>{
 await login(page,'yh-test');await page.goto('/study/#ctf');
 await page.getByRole('button',{name:'瀏覽全部題目',exact:true}).click();
 await expect(page.locator('.series-card')).toHaveCount(7);
 await page.screenshot({path:'test-results/ctf-series-desktop.png',fullPage:true});
 await page.getByRole('button',{name:/CRYPTO ·.*密碼學系列/}).click();
 const ranks=await page.locator('.series-question').evaluateAll(rows=>rows.map(r=>Number(r.getAttribute('data-difficulty-rank'))));
 expect(ranks.length).toBeGreaterThan(1);expect(ranks).toEqual([...ranks].sort((a,b)=>a-b));
 await page.getByLabel('搜尋題目或年度').fill('obligatory-rsa');
 await page.getByRole('button',{name:'obligatory-rsa',exact:true}).click();
 const position=await page.locator('.series-position').textContent();
 await page.getByRole('button',{name:/下一題 →/}).click();
 await expect(page.locator('.series-position')).not.toHaveText(position||'');
 await page.getByRole('button',{name:/← 上一題/}).click();
 await expect(page.getByRole('heading',{name:'obligatory-rsa',exact:true})).toBeVisible();
 await page.locator('.ctf-notes summary').click();
 await page.getByLabel('練習狀態').selectOption('done');
 await page.getByRole('button',{name:'保存進度',exact:true}).click();
 await expect(page.getByText('筆記已儲存',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'← 返回清單'}).click();
 await expect(page.locator('.series-question')).toContainText('已自評完成');
 await page.setViewportSize({width:390,height:844});
 await page.getByLabel('搜尋題目或年度').fill('');
 await page.screenshot({path:'test-results/ctf-series-mobile.png',fullPage:true});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2)).toBe(false);
});

test('MCP setup and private summaries on desktop and mobile', async ({page})=>{
 await login(page,'mcp-student');
 await page.getByRole('link',{name:'AI 連接與摘要',exact:true}).click();
 await expect(page.getByRole('heading',{name:'AI 連接與學習摘要'})).toBeVisible();
 await expect(page.getByLabel('MCP 網址')).toHaveValue('https://nex11.me/study/mcp');
 await expect(page.getByText('尚無摘要。',{exact:false})).toBeVisible();
 await page.route('**/study/api/learning-summaries?*',route=>route.fulfill({json:{items:[{id:'isolated-summary',title:'RSA 學習重點',content:'**模數**與金鑰的關係。',concepts:['RSA'],sources:['private-ctf'],created:1700000000}],total:1,next_offset:null}}));
 await page.getByRole('button',{name:'重新整理摘要'}).click();
 await expect(page.getByRole('heading',{name:'RSA 學習重點'})).toBeVisible();
 await expect(page.locator('article strong')).toHaveText('模數');
 await page.screenshot({path:'test-results/study-mcp-desktop.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});
 await expect(page.getByRole('heading',{name:'AI 連接與學習摘要'})).toBeVisible();
 await page.screenshot({path:'test-results/study-mcp-mobile.png',fullPage:true});
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBeTruthy();
});

test('guest login: can log in as guest, access home, and see guest mode in header', async ({page}) => {
  await page.goto('/study/');
  await expect(page.getByRole('button', { name: '以訪客身分體驗' })).toBeVisible();
  await page.getByRole('button', { name: '以訪客身分體驗' }).click();
  await expect(
    page.getByRole('heading', { name: '今天，往前一點點。' }),
  ).toBeVisible();
  await expect(page.locator('.term-tag')).toContainText('訪客模式');
  await expect(page.locator('.term-tag')).toContainText('訪客');
});

test('question feedback: open modal during practice, submit feedback, see confirmation and history', async ({page}) => {
  await login(page, 'feedback-student');
  await page.goto("/study/#practice");
  await page.getByRole('button', { name: '開始練習', exact: true }).click();
  await expect(page.locator('.question-panel')).toBeVisible();

  // Verify feedback trigger button is present in question tags
  const feedbackBtn = page.getByRole('button', { name: '問題回報' });
  await expect(feedbackBtn).toBeVisible();
  await feedbackBtn.click();

  // Verify feedback modal dialog opens
  const modal = page.getByRole('dialog', { name: '題目問題回饋' });
  await expect(modal).toBeVisible();
  await expect(modal.getByRole('heading', { name: '題目問題回饋' })).toBeVisible();

  // Select category: '選項有誤'
  await modal.getByRole('button', { name: /選項有誤/ }).click();

  // Fill content
  await modal.getByLabel('詳細說明').fill('選項 A 與 B 文字重複，請協助核對。');

  // Submit feedback
  await modal.getByRole('button', { name: '送出回饋' }).click();

  // Verify success confirmation card
  await expect(modal.getByRole('heading', { name: '感謝你的回饋！' })).toBeVisible();

  // Return to answering
  await modal.getByRole('button', { name: '返回答題' }).click();
  await expect(modal).not.toBeVisible();

  // Ensure question panel is still functional and answering can continue
  await expect(page.locator('.question-panel')).toBeVisible();
});

test('source-bound physics diagram is readable before submission without revealing answers',async({page})=>{
 await login(page,'diagram-student');
 const token=await page.evaluate(()=>localStorage.getItem('study_token'));
 const headers={Authorization:`Bearer ${token}`};
 const created=await page.request.post('/study/api/sessions',{headers,data:{subject:'物理',year:112,semester:1,exam:1,count:20}});
 expect(created.ok()).toBe(true);
 const {id}=await created.json();
 const session=await (await page.request.get('/study/api/sessions/'+id,{headers})).json();
 const index=session.questions.findIndex((q:any)=>q.source_id==='physics-112-6');
 expect(index).toBeGreaterThanOrEqual(0);
 await page.goto('/study/#session/'+id);
 await page.getByRole('button',{name:`前往第 ${index+1} 題`,exact:true}).click();
 const image=page.locator('.question-images img').first();
 await expect(image).toBeVisible();
 await expect.poll(()=>image.evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await expect(page.locator('.result-answer')).toHaveCount(0);
 const q=session.questions[index];
 expect((await page.request.get(`/study/api/media/${q.id}/question/0`)).status()).toBe(401);
 expect((await page.request.get(`/study/api/media/${q.id}/answer/0`,{headers})).status()).toBe(403);
 await page.screenshot({path:'test-results/restored-physics-diagram.png',fullPage:true});
});

test('reviewed earth paper binds the correct satellite passage and grades against the source key',async({page})=>{
 await login(page,'earth-review-student');
 const token=await page.evaluate(()=>localStorage.getItem('study_token'));
 const headers={Authorization:`Bearer ${token}`};
 const created=await page.request.post('/study/api/sessions',{headers,data:{subject:'地科',year:114,semester:1,exam:3,concept:'衛星雲圖判讀',count:10}});
 expect(created.ok()).toBe(true);
 const {id}=await created.json();
 const session=await (await page.request.get('/study/api/sessions/'+id,{headers})).json();
 expect(session.questions).toHaveLength(6);
 const index=session.questions.findIndex((q:any)=>q.source_id==='earth-science-11413-單選題-50');
 expect(index).toBeGreaterThanOrEqual(0);
 await page.goto('/study/#session/'+id);
 await page.getByRole('button',{name:`前往第 ${index+1} 題`,exact:true}).click();
 await expect(page.getByLabel('內容校對狀態')).toHaveText('題幹與答案已校對');
 await expect(page.locator('.question-tags')).toContainText('單選題');
 await expect(page.locator('.passage-body')).toContainText('承接第49題');
 await expect(page.locator('.passage-body')).not.toContainText('百葉箱');
 const image=page.locator('.question-images img');
 await expect(image).toHaveCount(1);
 await expect.poll(()=>image.evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await expect(page.locator('.result-answer')).toHaveCount(0);
 await page.locator('.options .option').nth(2).click();
 await page.screenshot({path:'test-results/reviewed-earth-satellite.png',fullPage:true});
 await handInAndReview(page);
 const attempts=await (await page.request.get('/study/api/sessions/'+id,{headers})).json();
 const result=attempts.attempts.find((a:any)=>a.question_id===session.questions[index].id);
 expect(result.result).toBe('correct');
 expect(result.method).toBe('auto');
});

test('reviewed telescope questions retain shared graphical options and keep corrections private before submission',async({page})=>{
 await login(page,'telescope-review-student');
 const token=await page.evaluate(()=>localStorage.getItem('study_token'));
 const headers={Authorization:`Bearer ${token}`};
 const created=await page.request.post('/study/api/sessions',{headers,data:{subject:'地科',year:114,semester:1,exam:2,concept:'望遠鏡構造與成像',count:20}});
 expect(created.ok()).toBe(true);const {id}=await created.json();
 const session=await (await page.request.get('/study/api/sessions/'+id,{headers})).json();
 const index=session.questions.findIndex((q:any)=>q.source_id==='earth-science-11412-單選題-20');expect(index).toBeGreaterThanOrEqual(0);
 await page.goto('/study/#session/'+id);await page.getByRole('button',{name:`前往第 ${index+1} 題`,exact:true}).click();
 await expect(page.locator('.passage-body')).toContainText('望遠鏡操作活動');
 await expect(page.locator('.passage-body')).not.toContainText('星座盤');
 const images=page.locator('.question-images img');await expect(images).toHaveCount(3);
 for(let i=0;i<3;i++)await expect.poll(()=>images.nth(i).evaluate((el:HTMLImageElement)=>el.naturalWidth)).toBeGreaterThan(0);
 await expect(page.locator('.options .option').nth(2)).toContainText('圖 C');
 await page.locator('.options .option').nth(2).click();
 await page.screenshot({path:'test-results/reviewed-telescope-options.png',fullPage:true});
 await handInAndReview(page);
 const checked=await (await page.request.get('/study/api/sessions/'+id,{headers})).json();
 expect(checked.attempts.find((a:any)=>a.question_id===session.questions[index].id).result).toBe('correct');
 const list=await (await page.request.get('/study/api/questions?subject=地科&year=114&semester=1&exam=2&limit=200',{headers})).json();
 const adapted=list.filter((q:any)=>q.content_origin==='adapted');expect(adapted).toHaveLength(5);
 for(const q of adapted){expect(q.source_summary).toContain('原題');expect(q.source_summary).not.toContain('原卷標示');expect(q.explanation).toBeUndefined();}
});
