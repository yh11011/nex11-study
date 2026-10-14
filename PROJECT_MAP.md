# Study — 專案地圖

路徑相對於本檔目錄。先按功能讀第一站，只有涉及跨模組才擴大；程式與地圖不符時以程式為準並更新。

| 功能 | 第一站 | 需要時再看 | 驗證入口 |
| --- | --- | --- | --- |
| 作答、題目、紀錄及登入 API | `app.py` | `tests/test_api.py`、`tests/test_batch_submission.py` | pytest tests/test_api.py tests/test_batch_submission.py |
| 前端主流程與整組交卷／檢討 | `src/main.tsx` | `src/sessionWork.ts`（跨題答案與同步佇列）、`src/request.ts`（JSON 回應解析／互動請求逾時）、`src/style.css`、`src/MathText.tsx`（分段／延後載入與失敗備援）、`src/FormulaText.tsx`（KaTeX 排版） | npm run build；tests/browser/batch.spec.ts、tests/browser/math.spec.ts、tests/browser/api-response.spec.ts |
| 教材與進度 | `library.py` | `src/Library.tsx`、`tests/test_library.py` | tests/test_library.py；tests/browser/library-loading.spec.ts、tests/browser/library-progress.spec.ts |
| 筆記 | `notes.py` | `notes_vault.py`、`src/Notes.tsx`、`src/notes.css`、`tests/test_notes.py` | tests/test_notes.py；tests/browser/notes.spec.ts |
| CTF 系列 | `ctf_series.py` | `src/CtfSeries.tsx`、`tests/test_ctf_series.py` | tests/test_ctf_series.py |
| 題庫匯入及重建 | `scripts/build_bank.py` | `scripts/rebuild_questions.sh`、`tests/test_question_import_safety.py` | 題目結構與匯入安全測試 |
| 題目校對及改編匯入 | `scripts/apply_question_reviews.py` | `scripts/question_quality.py`（內容指紋）、`scripts/audit_question_db.py`、私人校對紀錄 `data/private/` | tests/test_question_quality.py；tests/test_authored_answers.py |
| MCP 全資料讀取、筆記管理及對話摘要 | `study_mcp.py` | `notes_mcp.py`、`src/Mcp.tsx`、`MCP.md`、共用 Auth OAuth | tests/test_mcp.py；tests/browser/summaries.spec.ts、tests/browser/study.spec.ts |
| 自主演進紀錄 | `docs/PROJECT_EVOLUTION.md` | 工作分支、各輪證據及後續候選 | Git 歷史與各輪驗證 |
| 部署及反向代理 | `deploy/study.service` | `deploy/nginx-location.conf`、`README.md` | /study/api/health |

## 部署與交付入口

正式入口 https://nex11.me/study/，study.service 工作目錄 /home/ubuntu/nex11/study，loopback 8160。建置已驗證前端後按需重啟 study.service；檢查 /study/api/health、未登入 catalog=401、SPA 與 hashed assets=200。

筆記入口：`/study/#notes` 提供知識檢視與分類；`/study/editor/` 提供獨立編輯工作區。私人 Git bare 快取、索引與遷移預覽位於 `data/private/`，不提交。

## 最近更新

每輪修改後核對並新增一筆，最多 20 筆，最新在前；純討論與唯讀查詢不新增。

- 2026-10-14：教材筆記／進度以原內容比對保存，衝突保留本頁內容供明確選擇，保存與旗標確認防止並行；新增 library-progress.spec.ts 與後端比對測試，資料表不變。
- 2026-10-14：共用 API 對無效 JSON 明確回報失敗，保留 HTTP 錯誤狀態與交卷未知結果的重試快照；新增 tests/browser/api-response.spec.ts。
- 2026-10-14：教材與 CTF 清單統一載入／錯誤／重試及逾時處理，返回清單刷新保留既有資料，忽略舊回應；新增 tests/browser/library-loading.spec.ts。
- 2026-10-14：摘要列表區分載入／空清單／錯誤，防止重複請求與重複 ID，支援逾時及原分頁重試；新增 tests/browser/summaries.spec.ts。
- 2026-10-14：本機儲存寫入失敗時保留記憶體交卷快照，支援同頁重試及恢復持久保存；快照清理錯誤不遮蔽已確認的結果，入口路徑不變。
- 2026-10-14：公式排版與字型樣式改為遇到公式才載入；新增 FormulaText.tsx，登入與純文字題目不下載 KaTeX，載入延遲／失敗保留原文。
- 2026-10-14：修正恢復交卷快照時被較新草稿衝突攔住的問題；重試沿用凍結答案並停止背景保存，相關入口路徑不變。
- 2026-10-14：草稿保存與交卷新增 15 秒請求逾時，交卷略過未開始的草稿同步，避免無回應連線永久鎖住流程；新增 request.ts 與卡住請求回歸測試。
- 2026-10-14：草稿版本衝突保留本機內容，新增兩份內容比較及明確選擇；sessionWork.ts 暫停衝突題同步，main.tsx 在處理後才允許交卷，入口路徑不變。
- 2026-10-14：修正筆記背景索引快速完成時回傳舊清單卻標示完成的競態；notes_vault.py 與既有測試入口職責不變。
- 2026-10-14：修正計時保存排程延後答案同步；sessionWork.ts 依較早期限保存，新增受控時鐘回歸測試與演進紀錄。
- 2026-10-13：刷題改為左右自由切題、單選直接選定、多選定位後空白勾選與整組交卷；新增 sessionWork.ts 統一背景保存，交卷使用資料庫交易與冪等重試，成果頁提供集中檢討；Nginx 請求上限調為 1 MB 以容納整組答案。
- 2026-10-13：新增純文字題目校對匯入、原題／改編來源標示與內容指紋檢查；公式分為行內及獨立顯示，不支援的公式保留原文提示。校對及來源證據留在 data/private/，歷史作答仍引用原題版本。
- 2026-10-07：答題頁面新增題目問題回饋功能；支援於作答中及自評結果區直接回報題目出錯、選項、答案、詳解或排版異常，提供浮層回饋介面、歷史提報檢視，不中斷做題草稿與計時。
- 2026-10-07：新增訪客登入功能；提供免帳號直接體驗題庫練習、提交答題與學習分析，支援獨立訪客 session/草稿隔離、訪客 JWT 簽發及訪客模式狀態標示。
- 2026-10-07：強化題庫穩定度與零缺漏防護；修復緊湊／行內／數字選項解析與非選題題型判定，加入題幹與選項結構稽核閘門，確保上線服務試題 100% 具備有效題幹與完整選項。
- 2026-10-07：題庫資料結構重構為獨立欄位（題目類型、題幹、選項A~E五欄位、答案、詳解、純數字難度），答題頁面加大文字字體、難度採純數字顯示、各選項欄位內容直接呈現。
- 2026-10-04：MCP 新增完整筆記管理、分類／圖譜查詢及遷移工具；獨立筆記寫入授權。
- 2026-10-04：筆記擴為整個 Vault；新增固定 ID／分類、獨立編輯入口、關係圖與整理儀表板、垃圾桶及預覽式整批遷移。
- 2026-10-03：新增 MCP 全資料讀取、獨立 OAuth 授權與學習摘要；補齊連接頁、手機導覽捲動及 discovery 部署入口。
