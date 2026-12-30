# Study — 專案地圖

路徑相對於本檔目錄。先按功能讀第一站，只有涉及跨模組才擴大；程式與地圖不符時以程式為準並更新。

| 功能 | 第一站 | 需要時再看 | 驗證入口 |
| --- | --- | --- | --- |
| 作答、題目、紀錄及登入 API | `app.py` | `question_bank.py`（統一考卷／題組／題目索引、單卷 Upsert 與 FTS5 全文檢索）、`tests/test_api.py`、`tests/test_batch_submission.py`、`tests/test_question_bank.py` | pytest tests/test_api.py tests/test_batch_submission.py tests/test_question_bank.py |
| 前端主流程與整組交卷／檢討 | `src/main.tsx` | `src/GsatPractice.tsx`（學測電子化整卷／篩選刷題與段考整卷選擇器）、`src/CategoryPicker.tsx`（首頁與全站多層類別篩選彈窗）、`src/presentation.ts`（題組、題幹、APCS 程式碼展開與選項呈現）、`src/sessionWork.ts`（跨題答案與同步佇列）、`src/request.ts`（JSON 回應驗證與逾時保護）、`src/style.css`、`src/MathText.tsx`（公式與 IDE 程式碼顯示） | npm run build；tests/browser/batch.spec.ts、tests/browser/exam_papers_mode.spec.ts、tests/browser/math.spec.ts、tests/browser/presentation.spec.ts |
| 完整段考／學測原卷、逐題索引與進度 | `library.py` | `src/Library.tsx`、`src/libraryDraft.ts`（帳號隔離的原卷進度草稿）、`src/PaperReader.tsx`、`scripts/build_exam_materials.py`、私人清冊 `data/private/` | tests/test_library.py、tests/test_exam_materials.py；tests/browser/papers.spec.ts |
| 機車筆試診斷、弱點補強與官方題庫 | `motorcycle.py`、`src/Motorcycle.tsx` | `scripts/import_motorcycle.py`（私人候選及重建保留）、`scripts/publish_motorcycle.py`（交易發布）、`docs/MOTORCYCLE.md` | tests/test_motorcycle.py；tests/browser/motorcycle.spec.ts |
| APCS 歷屆觀念與實作題庫及 Python 評測 | `apcs.py`、`apcs_worker.py` | `src/Apcs.tsx`、`src/apcs.css`、`scripts/import_apcs.py`（私人候選與交易發布）、`scripts/verify_apcs_tests.py`（gVisor 沙盒測資驗證）、`scripts/add_apcs.py`、`sandbox/apcs.Dockerfile`、`deploy/study-apcs-worker.service`、私人來源 `data/private/apcs/` | tests/test_apcs.py、tests/test_apcs_sandbox.py；tests/browser/apcs.spec.ts |
| CTF 主線、提示、補強與本機 sandbox | `ctf_path.py`、`ctf_learning.py` | `ctf_education.py`（自有教材）、`ctf_readiness.py`、`ctf_runtime.py`、`sandbox/run_verified.py`、`library.py`、`src/CtfLearningPath.tsx`、`src/CtfWorkspace.tsx`（共用作答、Flag、筆記與離開保護）、`src/CtfLearningTools.tsx`（環境與提示）、`src/ctf.css`（響應式工作區）；規格見 `docs/CTF_LEARNING_PATH.md` | tests/test_ctf_learning.py、tests/test_ctf_path_acceptance.py；tests/browser/ctf-path.spec.ts；scripts/audit_ctf_path.py |
| CTF 分類題庫與原題匯入 | `ctf_series.py` | `src/CtfSeries.tsx`、`scripts/import_ctf.py`、`scripts/prepare_ctf_path.py`（保留原題的主線 overlay）、`tests/test_ctf_series.py` | tests/test_ctf_series.py |
| 課文／內容單元分類與篩選 | `curriculum_units.py` | `scripts/classify_curriculum.py`（私人覆蓋報告與僅分類套用）、`scripts/catalog_store.py`（重建同步）、`docs/CURRICULUM_UNITS.md`、`src/main.tsx` | tests/test_curriculum_units.py；tests/browser/curriculum.spec.ts |
| 國中英文 1200 單字獨立模式 | `vocab.py`、`src/Vocab.tsx` | `src/vocab.css`、`scripts/import_vocab_1200.py`（教育部基本 1200 字彙、單字卡 TTS、三種測驗模式、錯字本與帳號隔離） | tests/test_vocab.py |
| 題庫匯入及重建 | `scripts/bank_cli.py`、`question_bank.py` | `.agents/skills/question-bank-ingest/SKILL.md`（原檔入庫專屬 Skill）、`scripts/pdf_digitizer.py`（Symbol/PUA 轉碼、雙欄程式碼與純插圖裁切）、`scripts/digitize_gsat.py`、`scripts/upgrade_term_ready.py`、`scripts/build_bank.py`、`scripts/rebuild_questions.sh`、`scripts/rebuild_questions.py`、`scripts/catalog_store.py`、`tests/test_question_bank.py` | 單卷增量 Upsert、題目品質與匯入安全測試 |
| 學測擷取及完整原卷資料驗證 | `scripts/extract_all_gsat.py` | `scripts/material_inventory.py`（綁定題庫快照的缺件清單與原卷答案標示）、`scripts/audit_exam_materials.py`、`scripts/build_exam_materials.py`、`tests/test_exam_materials.py` | 私人候選資料的雜湊、頁數、題號與權限檢查 |
| 題目校對及改編匯入 | `scripts/apply_question_reviews.py`（從來源範圍重現已核對附圖） | `scripts/question_quality.py`（內容指紋）、`scripts/repair_question_materials.py`（來源裁切與已填解答遮除）、`scripts/pdf_review_text.py`（基線選取已核對 PDF 文字）、`scripts/visual_materials.py`（原卷附圖恢復與雜湊閘門）、`scripts/apply_answer_evidence.py`（只修來源可核對的答案）、`scripts/audit_question_db.py`、私人校對紀錄 `data/private/` | tests/test_question_quality.py；tests/test_authored_answers.py |
| MCP 全資料讀取及對話摘要 | `study_mcp.py` | `src/Mcp.tsx`、`MCP.md`、共用 Auth OAuth | tests/test_mcp.py；tests/browser |
| 測試資料隔離與保留 | `pytest.ini` | `scripts/test_server.py`（瀏覽器隔離服務） | pytest 只收集 tests/，成功暫存自動移除 |
| 部署及反向代理 | `deploy/study.service` | `deploy/nginx-location.conf`、`README.md` | /study/api/health |

## 部署與交付入口

正式入口 https://nex11.me/study/，study.service 工作目錄 /home/ubuntu/nex11/study，loopback 8160。建置已驗證前端後按需重啟 study.service；檢查 /study/api/health、未登入 catalog=401、SPA 與 hashed assets=200。

筆記功能已拆分至獨立服務 `/home/ubuntu/nex11/note`（入口 `https://nex11.me/note/`、`note.service`、loopback `8161`）。

網站稽核修復追蹤：`docs/SITE_REPAIR_PROGRESS.md` 記錄完整範圍、驗收與未完成事項。

## 最近更新

每輪修改後核對並新增一筆，最多 20 筆，最新在前；純討論與唯讀查詢不新增。

- 2026-12-30：更新 [README.md](README.md) 反映現行全模組現況（會考、學測、段考、APCS、CTF、單字、機車筆試與筆記拆分），並同步記錄 `study_mcp.py` 擴充至 22 個工具（新增 `list_apcs_coding_problems`、`read_apcs_coding_problem`、`get_apcs_coding_records`，`search`/`read_content`/`read_image` 支援 `apcs_coding`/`apcs_asset`，並納入 `apcs_submissions`/`apcs_drafts` 使用者統計）。
- 2026-12-28：完成全題庫驗證階段性紀錄 [docs/VERIFICATION_CHECKPOINT_20261228.md](docs/VERIFICATION_CHECKPOINT_20261228.md) 並依指示暫停：後端 `app.py` 排除無正解／`flagged` 選擇題、APCS 沙盒強化（9/9 gVisor 測試）與 `src/Apcs.tsx` `.py` 上傳功能已就緒；第一階段 DB 結構稽核 `integrity_check=ok`（`ready=7,457` 零結構缺陷）；APCS 實作題測資 **135/135 全數產生**（51 題已過 gVisor、14 題已併入待測、70 題待併入待測，DB 仍待發布）；CTF `ready=105`（`ctf.json` 93 + 自有教材 12）、主線 **40/40**；1,262 單字與 806 機車結構檢查通過；子代理盲測累計 **5,285 / 7,457**（`pass=3,766`、`issue_only=1,162`、`wrong=357`、`untested=2,172`）。尚待 APCS 合併發布、補測 2,172 題、審修 1,519 題、`npm run build`、全量 `pytest` 與重啟上線驗收。

- 2026-12-26：完成會考（`cap`）全量瑕疵修復與開卷驗證：修正 `app.py` `exam_coordinates()` 相容 `dict` 型別 `source` 解決開卷 500 錯誤；新增 `scripts/repair_cap_issues.py` 批次修復 121 題（59 題數學缺圖、48 題無圖佔位選項、20 題重複選項／直式分數遺失、2 題過短題幹與 `cap-107-english-q31` 混文）及 `cap-110-math-nc02`，原子更新 42 份試卷。驗證結果：會考 **`ready=2,699/2,699` 全數可出題（`filtered_out=0`）**、`unpack()`/`public()` **2,699/2,699**、`grade_work()` **2,675/2,675 零失敗**、`missing_fts`／`PUA`／缺圖／重複選項／無圖佔位選項／過短題幹全為 **0**。

- 2026-12-26：匯入國中教育會考歷屆試題（104–115 年 × 5 科，共 60 份官方試卷、2,709 題／2,699 `ready`、267 個閱讀題組、919 張純插圖裁切，含數學非選、排除英聽音檔），新增 `scripts/digitize_cap.py` 並升級 `question_bank.py`、`data/study.db`（`CHECK(track IN ..., 'cap')`）、`app.py`（`CAP_SUBJECTS` 與 `/papers`、`/catalog`、`/questions`、`/sessions` 支援 `track='cap'`）及 `src/GsatPractice.tsx`／`src/main.tsx`（「會考歷屆」專區 `#cap`）；同步修復 `scripts/catalog_store.py` 序列化 dict 型別 `source` 欄位。103 年官方試題為純掃描圖片 PDF，目前暫未轉入。

- 2026-12-25：完成全庫 PDF／圖片轉純文字清零與最終作答驗證：清零最後 38 筆 `image_fallback` 與所有 `placeholder_prompt`／`term-pdf-*`／`請依下方原卷`（刪除 12 筆無作答引用之重複／幽靈／截斷列、補齊 4 份國寫與 `112-2-2 數A`、`112-2-2 物#05`、`112-2-3 化#24`、`114-1-2 化非選#02`、`113-2-1 公#03`、`113-1-1 國#38-39`、`113-2-1 國#32-34`、`112-2-1 英#62`、`114-2-1 英#68-71`、`113-2-2 歷加#41/#46` 並誠實標記缺音檔／缺文章／僅答案頁項目）；目視稽核 40 張新裁切純插圖並重裁修正 23 張偏移圖與 `chem11223-q24d.png`；補齊 123 筆 `ready` 缺漏之 `question_fts`（`missing_fts_ready=0`、`fts_total=5,901`）。全庫 7,970 題（`passages=325`、`vocab_words=1,262`、`apcs_versions=572`）驗證：`pending_transcription=0`、`image_fallback=0`、`PUA/ctrl=0`、`dup_opts=0`、`opt_mismatch=0`、`missing_passage=0`、`missing_img=0`、`bad_unpack=0`、`bad_wrong=0`；`verified` **4,780/4,780** 與 `ready` **5,863/5,863** 通過 `unpack()`/`grade_work()` 零錯誤（`gsat` 1,271/1,271、`motorcycle` 806/806、`apcs` 177/178 verified＋1 官方勘誤、`term` 3,608 ready／2,526 verified／2,107 disputed）。`pytest` **28 passed**、`study.service` 重啟後 `/study/api/health`=200（`ready_questions=6138`）、未登入 `/study/api/catalog`=401、`/study/`=200。
- 2026-12-25：修復 `app.py` 兩項關鍵根因缺陷並完成全庫作答驗證與清洗：`import_catalog()` 改為僅於空資料庫或顯式設定 `STUDY_AUTO_IMPORT_CATALOG=1` 時執行，避免每次重啟覆蓋 `data/study.db` 並自 `data/backups/study-20261225-102057.db` 原子還原 294 題 `v2-goal-reparse` 與 302 個題組；`unpack()` 修正舊版 `options` 長度不符／重複時錯位標籤（全庫重複選項標籤 298 → 0）；修復學測 384 題／62 題組頁首頁尾與錯切（含 111–115 英文 #15/#20、112 英文 #46–50 缺題組、115 英文 #49、111–115 數 A/B 矩陣與選項及 114 自然 #5）；修正 `114-2-1 化學`、`113-2-2 歷史`、`113-1-3 化/物`、`114-1-3 物` 與最後 2 題 `113-1-1 化學` PUA 亂碼；移除 `114-1-3 公民` 35 筆空殼重複與 119 筆 `duplicate_or_superseded_slot` 冗餘；完整重建 `112-1-2 英語文`（75 題純文字＋9 題組＋2 純插圖）與目視轉錄掃描檔 `112-2-2 國寫`（2 題純文字＋題組）。全庫 `verified` 4,417/4,417 通過 `unpack()` 與 `grade_work()` 零錯誤，殘餘 PUA=0、`image_fallback` 216→91、`pending_transcription` 326→325。
- 2026-12-25：整合可靠性與行動端修正並讓單字測試自給自足：修正 `scripts/import_vocab_1200.py` 預設字庫路徑回退至封存路徑與環境變數，改寫 `tests/test_vocab.py` 使用暫存合成 fixture SQLite 避免依賴外部倉庫；導入 `src/request.ts`、`src/sessionWork.ts` 草稿衝突與逾時保護、`library.py` 與 `src/Library.tsx` 原卷進度併發比較保存、`src/Mcp.tsx` 分頁去重防護，以及 `src/InstallPrompt.tsx`／`src/main.tsx`／`src/style.css` WebView 獨立安裝偵測與手機版排版修正。
- 2026-12-25：完成獨立「國中 1200 單字」前後端功能與管理員跨帳號 MCP 派卷：`vocab.py` 新增 `vocab_sessions`／`study_users` 與 8 個單字 REST API（主題分組、單字卡評分、星號、看英選中／看中選英／聽音選字／混合測驗、錯字本與嚴格 `user_id` 隔離）；`src/Vocab.tsx`、`src/vocab.css` 與 `src/main.tsx` 新增單字專區、Web Speech API 英聽發音與首頁指派單字卷入口；`study_mcp.py` 擴充至 19 個工具（新增 `list_study_users`、`list_vocab_groups`、`search_vocab_words`、`create_vocab_quiz_session`、`get_vocab_progress`，並支援管理員以 `target_user`／`target_user_ids`／`all` 跨帳號派卷與檢視報告，非管理員嚴格回傳 403）。

- 2026-12-25：新增 `vocab.py`、`scripts/import_vocab_1200.py` 與 `tests/test_vocab.py`，於 `data/study.db` 建立 `vocab_words`、`vocab_user_progress`、`vocab_quiz_attempts` 三張資料表，自 `/home/ubuntu/nex11/word/junior_vocabulary.db` 冪等匯入 1,262 筆教育部基本 1200 單字（48 個主題分組、每組 21–30 字，已排除 52 個縮短形與 2 筆重複縮寫並清理重複釋義）。

- 2026-12-24：擴充 `study_mcp.py` 至 14 個工具（新增 `batch_read_questions`、`set_question_audit`、`create_quiz_session`、`list_custom_quizzes`、`get_session_report`、`mark_quiz_reviewed` 與 `search` 篩選／精簡模式），建立共用冪等 schema 升級 `ensure_quiz_schema`（`sessions` 新欄位、`question_audits` 表、`attempts.skipped_broken`/`uncertain`）；`app.py` 支援 `GET /study/api/ai-quizzes`、一般隨機抽題排除 `flagged`、作答略過跑版題不計錯並自動標記；`src/main.tsx` 與 `src/style.css` 新增 `?session=<id>` 直達連結、首頁「AI 指派測驗」區（今日／待完成與收合歷史題本）、倒數計時與作答快捷鈕（「沒把握／猜的」、「題目有誤・略過不計分」）。

- 2026-12-21：將筆記功能完整拆分至獨立服務 `/home/ubuntu/nex11/note`（`note.service`、port 8161、nginx `/note/`），並從 `study` 移除 `notes.py`、`notes_vault.py`、`notes_mcp.py`、`src/Notes.tsx`、`src/notes.css` 與舊筆記 MCP 工具及測試。

- 2026-12-17：新增 `scripts/build_apcs_python_adapted.py` 將 43 題不重複之 2016–2017 歷屆 APCS C 觀念題等價改寫為 Python 3 並逐題實跑驗證（`歷屆改寫-Python`，APCS 觀念題總計 178 題，其中 Python 73 題、C 105 題），同步整合至 `scripts/import_apcs.py` 與 `data/study.db` 支援單題與整卷互動刷題；`src/Apcs.tsx` 觀念（理論）題預設改為語言入口卡片（Python／C），比照資訊類入口點選語言後才展開場次與題目列表，並提供返回語言選擇。
- 2026-12-17：APCS 理論（觀念）題程式碼改以純文字黑色等寬區塊（`.plain-code-block`）呈現，移除深色終端機視窗樣式（`src/MathText.tsx`、`src/Apcs.tsx`、`src/style.css`、`src/apcs.css`），觀念題列表預設改為優先依程式語言（Python／C）分類與分組；修復 `scripts/pdf_digitizer.py` 的 APCS 雙欄擷取邏輯（濾除頁底頁碼殘留與縮排偏移、分離 `x>=165` 右欄程式碼避免被選項吞噬、保留左欄內嵌函式縮排、還原 2016-03 第 6 題 `data='a'` 資料表與串列圖，並保護題幹中的 `<condition>`、底線變數名與星號圖案免被 Markdown 吃字），重新擷取並發布全部 5 份／135 題 APCS 觀念題。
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
