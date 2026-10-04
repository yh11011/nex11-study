# Study — 專案地圖

路徑相對於本檔目錄。先按功能讀第一站，只有涉及跨模組才擴大；程式與地圖不符時以程式為準並更新。

| 功能 | 第一站 | 需要時再看 | 驗證入口 |
| --- | --- | --- | --- |
| 作答、題目、紀錄及登入 API | `app.py` | `tests/test_api.py` | pytest tests/test_api.py |
| 前端主流程 | `src/main.tsx` | `src/style.css` | npm run build；tests/browser |
| 教材與進度 | `library.py` | `src/Library.tsx`、`tests/test_library.py` | tests/test_library.py |
| 筆記 | `notes.py` | `notes_vault.py`、`src/Notes.tsx`、`src/notes.css`、`tests/test_notes.py` | tests/test_notes.py；tests/browser/notes.spec.ts |
| CTF 系列 | `ctf_series.py` | `src/CtfSeries.tsx`、`tests/test_ctf_series.py` | tests/test_ctf_series.py |
| 題庫匯入及重建 | `scripts/build_bank.py` | `scripts/rebuild_questions.sh`、`tests/test_question_import_safety.py` | 題目結構與匯入安全測試 |
| MCP 全資料讀取、筆記管理及對話摘要 | `study_mcp.py` | `notes_mcp.py`、`src/Mcp.tsx`、`MCP.md`、共用 Auth OAuth | tests/test_mcp.py；tests/browser |
| 部署及反向代理 | `deploy/study.service` | `deploy/nginx-location.conf`、`README.md` | /study/api/health |

## 部署與交付入口

正式入口 https://nex11.me/study/，study.service 工作目錄 /home/ubuntu/nex11/study，loopback 8160。建置已驗證前端後按需重啟 study.service；檢查 /study/api/health、未登入 catalog=401、SPA 與 hashed assets=200。

筆記入口：`/study/#notes` 提供知識檢視與分類；`/study/editor/` 提供獨立編輯工作區。私人 Git bare 快取、索引與遷移預覽位於 `data/private/`，不提交。

## 最近更新

每輪修改後核對並新增一筆，最多 20 筆，最新在前；純討論與唯讀查詢不新增。

- 2026-10-04：MCP 新增完整筆記管理、分類／圖譜查詢及遷移工具；獨立筆記寫入授權。
- 2026-10-04：筆記擴為整個 Vault；新增固定 ID／分類、獨立編輯入口、關係圖與整理儀表板、垃圾桶及預覽式整批遷移。
- 2026-10-03：新增 MCP 全資料讀取、獨立 OAuth 授權與學習摘要；補齊連接頁、手機導覽捲動及 discovery 部署入口。
- 2026-09-29：核對功能入口、驗證與部署方式，建立精簡導航並統一 Codex 工作規則。
