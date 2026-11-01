import { test, expect, Page } from "@playwright/test";
const A = "11111111-1111-4111-8111-111111111111",
  B = "22222222-2222-4222-8222-222222222222";
async function setup(page: Page, related = false, withMentions = false) {
  let rows: any[] = [
    {
      name: "學習/RSA.md",
      id: A,
      title: "RSA",
      content: `---\nstudy_id: ${A}\n---\n# RSA\n\n[[id:${B}|質數]]\n\n## 公式\n\n測試全文檢索`,
      sha: "a".repeat(40),
      categories: ["密碼學"],
      tags: ["crypto"],
      links: [
        { name: "學習/質數.md", id: B, target: "id:" + B, status: "resolved" },
      ],
      backlinks: [],
      updated: "2026-10-04",
    },
    {
      name: "學習/質數.md",
      id: B,
      title: "質數",
      content: `---\nstudy_id: ${B}\n---\n# 質數\n\n素數內容`,
      sha: "b".repeat(40),
      categories: [],
      tags: [],
      links: [],
      backlinks: [{ name: "學習/RSA.md", title: "RSA", id: A }],
      updated: "2026-10-03",
    },
  ];
  if (related) rows.push({ name: "整理/模運算.md", id: "33333333-3333-4333-8333-333333333333",
    title: "模運算", content: "# 模運算", sha: "f".repeat(40), tags: ["crypto"], categories: ["密碼學"], links: [], backlinks: [] });
  if (withMentions) rows.push({ name: "整理/來源.md", id: "44444444-4444-4444-8444-444444444444",
    title: "來源", content: "---\nstudy_id: 44444444-4444-4444-8444-444444444444\n---\n# 來源\n😀 RSA 的應用", sha: "f".repeat(40), tags: [], categories: [], links: [], backlinks: [] });
  await page.route("**/study/api/notes/**", async (route) => {
    const url = new URL(route.request().url()),
      path = decodeURIComponent(url.pathname.slice("/study/api/notes/".length));
    const method = route.request().method();
    if (path === "mentions") {
      const source = rows.find(n => n.name === "整理/來源.md");
      const start = source?.content.indexOf("RSA") ?? -1;
      await route.fulfill({ json: withMentions && url.searchParams.get("path") === "學習/RSA.md" ? {
        total: 1, mentions: [{ name: source.name, title: source.title, sha: source.sha, text: "RSA", before: "😀 ", after: " 的應用", start, end: start + 3 }],
      } : { total: 0, mentions: [] } });
      return;
    }
    if (path === "index") {
      const q = url.searchParams.get("q") || "";
      await route.fulfill({
        json: {
          head: "c".repeat(40),
          files: rows.map((n) => ({
            ...n,
            content: "",
            match: (n.name + n.content).includes(q),
          })),
        },
      });
      return;
    }
    if (path.startsWith("categories/")) {
      const n = rows.find((n) => n.name === path.slice(11));
      n.categories = route.request().postDataJSON().values;
      n.sha = "d".repeat(40);
      await route.fulfill({ json: { values: n.categories } });
      return;
    }
    if (path === "operation") {
      const op = route.request().postDataJSON(),
        n = rows.find((n) => n.name === op.path);
      if (op.action === "move") {
        const before = n.name;
        n.name = op.destination;
        rows.forEach((r) =>
          r.links?.forEach((l: any) => {
            if (l.name === before) l.name = n.name;
          }),
        );
        await route.fulfill({ json: { name: n.name } });
      } else if (op.action === "delete") {
        n.name = "Study-Trash/trash/" + n.name;
        await route.fulfill({ json: { name: n.name } });
      } else {
        n.name = n.name.split("/").slice(2).join("/");
        await route.fulfill({ json: { name: n.name } });
      }
      return;
    }
    if (path === "migration/preview") {
      await route.fulfill({
        json: {
          token: "preview",
          head: "c".repeat(40),
          report: [
            {
              name: "Legacy.md",
              id: A,
              links: 1,
              before: "# old",
              after: "# updated",
            },
          ],
        },
      });
      return;
    }
    if (path === "migration/apply") {
      await route.fulfill({
        json: { changed: 1, before: "c".repeat(40), commit: "d".repeat(40) },
      });
      return;
    }
    if (method === "PUT") {
      const body = route.request().postDataJSON();
      let n = rows.find((n) => n.name === path);
      if (!n) {
        n = {
          name: path,
          id: body.content.match(/study_id: (.+)/)?.[1],
          title: path,
          links: [],
          backlinks: [],
        };
        rows.push(n);
      }
      if (n.id)
        expect(body.content).toMatch(
          new RegExp("^---\\nstudy_id: " + n.id + "\\n"),
        );
      n.content = body.content;
      n.sha = "e".repeat(40);
      await route.fulfill({ json: n });
      return;
    }
    const n = rows.find((n) => n.name === path);
    await route.fulfill(
      n ? { json: n } : { status: 404, json: { detail: "找不到筆記" } },
    );
  });
  await page.goto("/study/#login");
  await page.getByLabel("帳號或 Email").fill("yh-test");
  await page.getByLabel("密碼", { exact: true }).fill("study-test-password");
  await page.getByRole("button", { name: "進入 Study", exact: true }).click();
  return () => rows;
}
test("knowledge views are read-only, search fulltext, edit categories and follow fixed ID", async ({
  page,
}) => {
  const rows = await setup(page);
  await page.goto("/study/#notes");
  await expect(page.getByRole("heading", { name: "整理儀表板" })).toBeVisible();
  await expect(page.getByLabel("Markdown 筆記內容")).toHaveCount(0);
  await page.getByLabel("搜尋筆記").fill("測試全文");
  await expect(page.locator(".vault-note-list button")).toHaveCount(1);
  await page.locator(".vault-note-list button").click();
  await expect(page.locator(".vault-markdown")).toContainText("測試全文檢索");
  await page.getByLabel("筆記分類").fill("密碼學, 複習");
  await page.getByRole("button", { name: "儲存分類" }).click();
  await expect(page.getByRole("status")).toContainText("分類已儲存");
  expect(rows()[0].categories).toEqual(["密碼學", "複習"]);
  await page
    .locator(".vault-markdown")
    .getByRole("link", { name: "質數" })
    .click();
  await expect(page.locator(".vault-markdown")).toContainText("素數內容");
  await expect(
    page.getByRole("link", { name: "開啟編輯工作區 ↗" }),
  ).toHaveAttribute("href", new RegExp(B));
  await page.getByLabel("搜尋筆記").fill("");
  await page.getByRole("button", { name: "關係圖", exact: true }).click();
  await expect(page.getByRole("img", { name: "筆記關係圖" })).toBeVisible();
  await page.getByText("關係清單（", { exact: false }).click();
  await page
    .getByRole("button", { name: "閱讀 RSA", exact: true })
    .press("Enter");
  await expect(page.locator(".vault-markdown")).toContainText("測試全文檢索");
  await page.screenshot({
    path: "test-results/notes-viewer.png",
    fullPage: true,
  });
});
test("editor tabs preserve drafts and file moves preserve stable links", async ({
  page,
}) => {
  const rows = await setup(page);
  await page.goto("/study/editor/?note=" + A);
  await expect(page.getByLabel("Markdown 筆記內容")).toHaveValue(/RSA/);
  await page.getByRole("button", { name: "插入筆記連結" }).click();
  await page.getByLabel("尋找連結筆記").fill("質數");
  await page
    .locator(".vault-picker")
    .getByRole("button", { name: "質數" })
    .click();
  await expect(page.getByLabel("Markdown 筆記內容")).toHaveValue(new RegExp(B));
  await expect(page.getByRole("status")).toContainText("已同步 GitHub", {
    timeout: 10000,
  });
  await page.getByRole("button", { name: "改名／搬移" }).click();
  await page.getByLabel("目的筆記路徑").fill("主題/RSA 重點.md");
  await page.getByRole("button", { name: "確認搬移" }).click();
  await expect(page.locator(".vault-note-heading small")).toHaveText(
    "主題/RSA 重點.md",
  );
  expect(rows()[0].id).toBe(A);
  await page.getByRole("button", { name: "移至垃圾桶", exact: true }).click();
  await page.getByRole("button", { name: "確認移至垃圾桶" }).click();
  await page.getByRole("button", { name: "垃圾桶", exact: true }).click();
  await page.getByRole("button", { name: "恢復", exact: true }).click();
  await expect(page.locator(".vault-note-heading small")).toHaveText(
    "主題/RSA 重點.md",
  );
  expect(rows()[0].id).toBe(A);
  await page.getByRole("button", { name: "固定 ID 導入" }).click();
  await page.getByRole("button", { name: "產生遷移預覽" }).click();
  await expect(page.getByText("Legacy.md", { exact: false })).toBeVisible();
  await expect(
    page.getByRole("button", { name: "確認預覽並套用至 Vault" }),
  ).toBeVisible();
  await page.screenshot({
    path: "test-results/notes-editor.png",
    fullPage: true,
  });
});
test("mobile editor panels allow reading and category management", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await setup(page);
  await page.goto("/study/editor/?note=" + A);
  await expect(page.getByLabel("Markdown 筆記內容")).toBeVisible();
  await page.getByRole("button", { name: "屬性與關聯" }).click();
  await expect(page.getByLabel("筆記分類")).toBeVisible();
  await page.getByRole("button", { name: "檔案與檢視" }).click();
  await expect(page.getByLabel("新筆記路徑")).toBeVisible();
  await page.getByRole("button", { name: "筆記", exact: true }).click();
  await page.screenshot({
    path: "test-results/notes-mobile.png",
    fullPage: true,
  });
});

test("both tabs autosave even when the first is inactive", async ({ page }) => {
  const rows = await setup(page);
  await page.goto("/study/editor/?note=" + A);
  const first = page.locator(".vault-edit:visible textarea");
  await expect(first).toHaveValue(/RSA/);
  await first.fill(`# RSA\n\n第一篇的新草稿`);
  await page
    .locator(".vault-tree summary")
    .getByText("學習", { exact: true })
    .click();
  await page
    .locator(".vault-tree")
    .getByRole("button", { name: "質數.md", exact: true })
    .click();
  await expect(page.getByRole("tab")).toHaveCount(2);
  await page
    .locator(".vault-edit:visible textarea")
    .fill(`# 質數\n\n第二篇的新草稿`);
  await expect.poll(() => rows()[0].content).toContain("第一篇的新草稿");
  await expect.poll(() => rows()[1].content).toContain("第二篇的新草稿");
  await page.getByRole("tab", { name: "RSA", exact: true }).click();
  await expect(page.locator(".vault-edit:visible textarea")).toHaveValue(
    /第一篇的新草稿/,
  );
});

test("keyboard switcher and formatting retain note identity and drafts", async ({ page }) => {
  await setup(page);
  await page.goto("/study/editor/?note=" + A);
  const editor = page.getByLabel("Markdown 筆記內容");
  await expect(editor).toHaveValue(/RSA/);
  await editor.fill("草稿文字");
  await editor.selectText();
  await editor.press("Control+b");
  await expect(editor).toHaveValue("**草稿文字**");
  await editor.press("Control+e");
  await expect(page.locator(".vault-markdown strong")).toHaveText("草稿文字");
  await page.getByRole("button", { name: "編輯", exact: true }).click();
  await editor.press("Control+o");
  await page.getByLabel("快速尋找筆記").fill("質數");
  await page.getByLabel("快速尋找筆記").press("Enter");
  await expect(page.getByLabel("Markdown 筆記內容").filter({ visible: true })).toHaveValue(/素數內容/);
  await page.keyboard.press("Control+o");
  await page.getByLabel("快速尋找筆記").fill("RSA");
  await page.getByLabel("快速尋找筆記").press("Enter");
  await expect(page.getByLabel("Markdown 筆記內容").filter({ visible: true })).toHaveValue("**草稿文字**");
  await page.screenshot({ path: "test-results/notes-keyboard.png", fullPage: true });
});

test("related notes explain shared properties and open unlinked knowledge", async ({ page }) => {
  await setup(page, true);
  await page.goto("/study/editor/?note=" + A);
  const related = page.getByRole("region", { name: "探索相關筆記" });
  await expect(related).toContainText("標籤 #crypto");
  await expect(related).toContainText("分類「密碼學」");
  await expect(related.getByRole("button")).toHaveCount(1);
  await related.getByRole("button", { name: /模運算/ }).click();
  await expect(page.getByLabel("Markdown 筆記內容").filter({ visible: true })).toHaveValue("# 模運算");
});

test("typing wiki links completes stable IDs with keyboard and preserves trailing text", async ({ page }) => {
  await setup(page);
  await page.goto("/study/editor/?note=" + A);
  const editor = page.getByLabel("Markdown 筆記內容");
  await expect(editor).toHaveValue(/RSA/);
  await editor.fill("");
  await editor.pressSequentially("[[");
  await expect(page.getByRole("listbox", { name: "行內連結建議" })).toBeVisible();
  await editor.press("ArrowDown");
  await editor.press("Enter");
  await expect(editor).toHaveValue(`[[id:${B}|質數]]`);
  await editor.fill("前文 [[質數]] 後文");
  await editor.press("End");
  for (let i = 0; i < 5; i++) await editor.press("ArrowLeft");
  await expect(page.getByRole("listbox", { name: "行內連結建議" })).toBeVisible();
  await editor.press("Enter");
  await expect(editor).toHaveValue(`前文 [[id:${B}|質數]] 後文`);
  await editor.fill("[[不存在");
  await expect(page.getByText("沒有符合的固定 ID 筆記", { exact: false })).toBeVisible();
  await editor.press("Escape");
  await expect(page.getByRole("listbox", { name: "行內連結建議" })).toHaveCount(0);
  await expect(editor).toHaveValue("[[不存在");
});

test("unlinked mentions open and select source text for stable linking", async ({ page }) => {
  await setup(page, false, true);
  await page.goto("/study/editor/?note=" + A);
  const mentions = page.getByRole("region", { name: "未連結提及", exact: true });
  await expect(mentions).toContainText("😀 RSA 的應用");
  await mentions.getByRole("button", { name: "開啟並選取提及" }).click();
  const editor = page.getByLabel("Markdown 筆記內容").filter({ visible: true });
  await expect(editor).toHaveValue(/來源/);
  await expect.poll(() => editor.evaluate((el: HTMLTextAreaElement) => el.value.slice(el.selectionStart, el.selectionEnd))).toBe("RSA");
  await page.getByRole("button", { name: "將提及連結至 RSA", exact: true }).click();
  expect(await editor.inputValue()).toContain(`😀 [[id:${A}|RSA]] 的應用`);
});

test("mobile mention navigation preserves an existing local draft", async ({ page }) => {
  await setup(page, false, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => localStorage.setItem("study-note:1:44444444-4444-4444-8444-444444444444", JSON.stringify({
    content: "---\nstudy_id: 44444444-4444-4444-8444-444444444444\n---\n# 來源\n尚未同步的草稿", sha: "f".repeat(40),
  })));
  await page.goto("/study/editor/?note=" + A);
  await page.getByRole("button", { name: "屬性與關聯" }).click();
  const mentions = page.getByRole("region", { name: "未連結提及", exact: true });
  await expect(mentions).toContainText("😀 RSA 的應用");
  await page.screenshot({ path: "test-results/notes-mentions-mobile.png", fullPage: true });
  await mentions.getByRole("button", { name: "開啟並選取提及" }).click();
  const editor = page.getByLabel("Markdown 筆記內容").filter({ visible: true });
  await expect(editor).toHaveValue(/尚未同步的草稿/);
  await expect(page.getByRole("status").filter({ visible: true })).toContainText("有草稿或版本已更新");
  await expect(page.getByRole("button", { name: "將提及連結至 RSA", exact: true })).toBeDisabled();
});
