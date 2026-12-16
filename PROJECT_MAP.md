# Study — 專案地圖

路徑相對於本檔目錄。先按功能讀第一站，只有涉及跨模組才擴大；程式與地圖不符時以程式為準並更新。

| 功能 | 第一站 | 需要時再看 | 驗證入口 |
| --- | --- | --- | --- |
| 作答、題目、紀錄及登入 API | `app.py` | `question_bank.py`（統一考卷／題組／題目索引、單卷 Upsert 與 FTS5 全文檢索）、`tests/test_api.py`、`tests/test_batch_submission.py`、`tests/test_question_bank.py` | pytest tests/test_api.py tests/test_batch_submission.py tests/test_question_bank.py |
| 前端主流程與整組交卷／檢討 | `src/main.tsx` | `src/GsatPractice.tsx`（學測電子化整卷／篩選刷題與段考整卷選擇器）、`src/CategoryPicker.tsx`（首頁與全站多層類別篩選彈窗）、`src/presentation.ts`（題組、題幹、APCS 程式碼展開與選項呈現）、 `src/sessionWork.ts`（跨題答案與同步佇列）、`src/style.css`、`src/MathText.tsx`（公式與 IDE 程式碼顯示） | npm run build；tests/browser/batch.spec.ts、tests/browser/exam_papers_mode.spec.ts、tests/browser/math.spec.ts、tests/browser/presentation.spec.ts |
| 完整段考／學測原卷、逐題索引與進度 | `library.py` | `src/Library.tsx`、`src/libraryDraft.ts`（帳號隔離的原卷進度草稿）、`src/PaperReader.tsx`、`scripts/build_exam_materials.py`、私人清冊 `data/private/` | tests/test_library.py、tests/test_exam_materials.py；tests/browser/papers.spec.ts |
| 機車筆試診斷、弱點補強與官方題庫 | `motorcycle.py`、`src/Motorcycle.tsx` | `scripts/import_motorcycle.py`（私人候選及重建保留）、`scripts/publish_motorcycle.py`（交易發布）、`docs/MOTORCYCLE.md` | tests/test_motorcycle.py；tests/browser/motorcycle.spec.ts |
| APCS 歷屆觀念與實作題庫及 Python 評測 | `apcs.py`、`apcs_worker.py` | `src/Apcs.tsx`、`src/apcs.css`、`scripts/import_apcs.py`（私人候選與交易發布）、`scripts/verify_apcs_tests.py`（gVisor 沙盒測資驗證）、`scripts/add_apcs.py`、`sandbox/apcs.Dockerfile`、`deploy/study-apcs-worker.service`、私人來源 `data/private/apcs/` | tests/test_apcs.py、tests/test_apcs_sandbox.py；tests/browser/apcs.spec.ts |
| 筆記 | `notes.py` | `notes_vault.py`、`src/Notes.tsx`、`src/notes.css`、`tests/test_notes.py` | tests/test_notes.py；tests/browser/notes.spec.ts |
| CTF 主線、提示、補強與本機 sandbox | `ctf_path.py`、`ctf_learning.py` | `ctf_education.py`（自有教材）、`ctf_readiness.py`、`ctf_runtime.py`、`sandbox/run_verified.py`、`library.py`、`src/CtfLearningPath.tsx`、`src/CtfWorkspace.tsx`（共用作答、Flag、筆記與離開保護）、`src/CtfLearningTools.tsx`（環境與提示）、`src/ctf.css`（響應式工作區）；規格見 `docs/CTF_LEARNING_PATH.md` | tests/test_ctf_learning.py、tests/test_ctf_path_acceptance.py；tests/browser/ctf-path.spec.ts；scripts/audit_ctf_path.py |
| CTF 分類題庫與原題匯入 | `ctf_series.py` | `src/CtfSeries.tsx`、`scripts/import_ctf.py`、`scripts/prepare_ctf_path.py`（保留原題的主線 overlay）、`tests/test_ctf_series.py` | tests/test_ctf_series.py |
| 課文／內容單元分類與篩選 | `curriculum_units.py` | `scripts/classify_curriculum.py`（私人覆蓋報告與僅分類套用）、`scripts/catalog_store.py`（重建同步）、`docs/CURRICULUM_UNITS.md`、`src/main.tsx` | tests/test_curriculum_units.py；tests/browser/curriculum.spec.ts |
| 題庫匯入及重建 | `scripts/bank_cli.py`、`question_bank.py` | `.agents/skills/question-bank-ingest/SKILL.md`（原檔入庫專屬 Skill）、`scripts/pdf_digitizer.py`（Symbol/PUA 轉碼、雙欄程式碼與純插圖裁切）、`scripts/digitize_gsat.py`、`scripts/upgrade_term_ready.py`、`scripts/build_bank.py`、`scripts/rebuild_questions.sh`、`scripts/rebuild_questions.py`、`scripts/catalog_store.py`、`tests/test_question_bank.py` | 單卷增量 Upsert、題目品質與匯入安全測試 |
| 學測擷取及完整原卷資料驗證 | `scripts/extract_all_gsat.py` | `scripts/material_inventory.py`（綁定題庫快照的缺件清單與原卷答案標示）、`scripts/audit_exam_materials.py`、`scripts/build_exam_materials.py`、`tests/test_exam_materials.py` | 私人候選資料的雜湊、頁數、題號與權限檢查 |
| 題目校對及改編匯入 | `scripts/apply_question_reviews.py`（從來源範圍重現已核對附圖） | `scripts/question_quality.py`（內容指紋）、`scripts/repair_question_materials.py`（來源裁切與已填解答遮除）、`scripts/pdf_review_text.py`（基線選取已核對 PDF 文字）、`scripts/visual_materials.py`（原卷附圖恢復與雜湊閘門）、`scripts/apply_answer_evidence.py`（只修來源可核對的答案）、`scripts/audit_question_db.py`、私人校對紀錄 `data/private/` | tests/test_question_quality.py；tests/test_authored_answers.py |
| MCP 全資料讀取、筆記管理及對話摘要 | `study_mcp.py` | `notes_mcp.py`、`src/Mcp.tsx`、`MCP.md`、共用 Auth OAuth | tests/test_mcp.py；tests/browser |
| 測試資料隔離與保留 | `pytest.ini` | `scripts/test_server.py`（瀏覽器隔離服務） | pytest 只收集 tests/，成功暫存自動移除 |
| 部署及反向代理 | `deploy/study.service` | `deploy/nginx-location.conf`、`README.md` | /study/api/health |

## 部署與交付入口

正式入口 https://nex11.me/study/，study.service 工作目錄 /home/ubuntu/nex11/study，loopback 8160。建置已驗證前端後按需重啟 study.service；檢查 /study/api/health、未登入 catalog=401、SPA 與 hashed assets=200。

筆記入口：`/study/#notes` 提供知識檢視與分類；`/study/editor/` 提供獨立編輯工作區。私人 Git bare 快取、索引與遷移預覽位於 `data/private/`，不提交。

網站稽核修復追蹤：`docs/SITE_REPAIR_PROGRESS.md` 記錄完整範圍、驗收與未完成事項。

## 最近更新

每輪修改後核對並新增一筆，最多 20 筆，最新在前；純討論與唯讀查詢不新增。

- 2026-12-16：重整題庫 DB 為統一關聯索引層（`question_bank.py`：`exam_papers`、`question_passages`、`question_catalog`、`taxonomy_tags`、`question_fts`），新增單卷增量管理 CLI（`scripts/bank_cli.py`）與原檔入庫 Skill（`.agents/skills/question-bank-ingest/SKILL.md`）；全面電子化 APCS 觀念題 135 題（移除原版截圖）與學測 111–115 共 35 份／1,271 題（僅必看圖題裁切純插圖），並批次修復升級 832 題段考題為 `ready`；前後端新增段考／學測／APCS 原考卷順序整份作答與多維度篩選介面（`src/GsatPractice.tsx`、`app.py`、`src/main.tsx`、`src/Apcs.tsx`）。
- 2026-12-05：精簡首頁題組入口為最常用的 APCS、段考、CTF 與前 4 個常用段考科目，新增多層詳細類別篩選彈窗（`src/CategoryPicker.tsx`）支援直達各細分類；APCS 新增觀念（理論）／實作與初級／中級／中高級／高級分級衍生欄位（`apcs.py`）及階層分組篩選面板，CTF 系列補齊難度分級篩選與深層連結。
- 2026-11-17：補全 APCS 歷屆觀念（程式識讀 135 題，含逐題原卷裁切與去紅字版面）與實作題庫（135 題，補入 2018-06、2018-10 及 2026-06 初／中級試題、解題核心思路與 41 題 gVisor 沙盒驗證評測），整合 IDE 程式碼檢視並保留 24 題原創練習。
- 2026-11-17：APCS 題目含程式碼與單行分號／迴圈敘述改以 IDE 視窗（檔名標頭、行號欄、4 空白縮排輔助線、語法高亮與換行符號 `↵`）呈現，保留既有題目版本與作答草稿，無路徑變動。
- 2026-11-01：筆記新增未連結提及、正文摘錄與安全定位／建立固定 ID 連結，排除程式碼及既有連結；支援 [[ 行內連結補全與鍵盤選取，保留版本與草稿防護，功能入口不變。
- 2026-11-01：筆記新增依共同標籤、分類及連結探索尚未連結筆記與推薦原因；新增 Ctrl/⌘ O 快速切換、鍵盤選取與標題／路徑搜尋，支援粗體／斜體及編輯預覽快捷鍵；沿用草稿與同步保護，功能路徑不變。
- 2026-10-31：完成 Study 手機 App 原生化與掃碼直載：網頁版中心展示專屬下載 QR Code，手機相機掃描即以 Content-Disposition 直接啟動 APK 自動下載（零額外操作）；完成 Study.apk 簽章打包、PWA 獨立安裝、離線 Service Worker、手機底部 App 導覽列與 Safe Area 適配、左右滑動切題手勢。
- 2026-10-31：新增獨立課文／單元編號與多對多題目關聯、內容分類稽核及練習篩選；重建同步分類，保留題目版本、原卷與選題排序及作答紀錄。
- 2026-10-27：強化作答穩定度防護閘門：過濾依賴外部圖表但缺附圖、殘存答案解析或題幹截斷之問題，空題幹自動回退 body；維持全庫 155 份原卷與 6,729 筆題目完整收錄，確保出題練習 100% 具備可解題條件。
- 2026-10-25：新增機車筆試 50 題診斷、50 題依弱點補強及 10 題追加練習，沿用草稿、交卷與圖片保護；官方原題與附圖留私人資料，段考重建保留機車題庫。
- 2026-10-22：主線與分類題庫共用 CTF 作答工作區，題目／Flag 雙欄與手機單欄、操作回饋及重試、收合提示與筆記、草稿離開保護；沿用既有 API 與隔離 sandbox。
- 2026-10-21：新增同快照素材缺件清單與發布驗證，已停用聽力仍列缺音檔；原卷答案區分未附／待核對／來源附答案，補匯同步清冊。既有原卷 API 與閱讀介面沿用；修正 notes_vault.py 背景索引快速完成時的輪詢競態。
- 2026-10-21：核對 11412 地科題組、圖形選項與來源標示；有矛盾的原題以獨立改編版替換，保留來源與歷史。新增 PDF 基線選取、綁定範圍的解答遮除，改編說明不在作答前洩漏詳解；pytest 成功資料自動清理、失敗資料限量保留。
- 2026-10-21：作答題型標籤將 single／multiple／written 等既有代碼轉為中文，沿用既有呈現入口，無路徑變更。
- 2026-10-21：核對 11413 地科原卷，修復 49 題的答案殘字、題組、跨頁選項與附圖，原卷缺文題保留待補件，前端優先呈現明確綁定的題組文字；私人校對清冊可隨候選發布，重建重現附圖並核對圖片雜湊。
- 2026-10-21：完整重建改為隔離候選與雜湊封存，發布保留恢復紀錄至資料庫交易驗證完成；新增並行發布防護，使用者資料及歷史題目版本不替換。
- 2026-10-21：作答介面與公開題目欄位新增內容綁定的校對狀態；確認第二批正式附圖、權限與歷史資料保留，現有功能路徑不變。
- 2026-10-21：恢復 36 題來源附圖並綁定原卷／圖片雜湊，6 筆缺題目及音檔的聽力說明保留待補件；PDF 補匯加入整批發布與中斷恢復，同步原卷索引報告。尚有 396 題圖表候選、校對、完整重建與素材缺件待處理。
- 2026-10-21：新增原卷進度本機草稿與未存提醒、上下學期選題、保護權限的題幹全文搜尋；題庫介面延遲載入並拆分 React／公式資源。新增網站修復驗收追蹤，題庫內容與素材仍另行處理。
- 2026-10-20：補齊 17 份 PDF-only 段考的 326 筆實際題號，總題庫 5,918 筆；155 份原卷與 5,257 份 Markdown 覆蓋檢查通過。新增題目維持待校對，原有 ready 2,403 題不變；重建加入逐題／資料庫完整性閘門，私人 PDF 題號範圍在重建原卷索引時保留。
