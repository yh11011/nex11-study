# Study

整合多階段學習與練習的題庫平台（正式入口 `https://nex11.me/study/`），涵蓋高二全學年段考、學測（111–115）、國中教育會考（104–115）、APCS 觀念與實作（含 gVisor Python 3 評測）、CTF 資安練習、國中英文 1200 單字與機車筆試診斷／補強。

網站沿用 nex11 auth 帳號登入，答案比對判分與非選題自評，不呼叫外部 AI API；可透過 MCP 讓 AI 客戶端讀取授權資料、審核題目、派發測驗與紀錄摘要（見 [MCP.md](MCP.md)）。

> **筆記功能已拆分**：原 Markdown 筆記工作區（`#notes`、`/study/editor/` 與舊筆記 API／MCP 工具）已於 2026-12-21 獨立拆分為 `/home/ubuntu/nex11/note`（入口 `https://nex11.me/note/`、`note.service`、loopback `8161`）。

## 目前功能與入口

| 模組 | 路由 | 說明與目前題庫規模（以 `data/study.db` 快照為準） |
| --- | --- | --- |
| 國中 1200 單字 | `/study/#vocab` | 教育部基本 1,262 字／48 主題分組（`vocab.py`、`scripts/import_vocab_1200.py`）；支援單字卡評分、星號、Web Speech API 發音、看英選中／看中選英／聽音選字／混合測驗與錯字本（帳號隔離）。 |
| 段考練習 | `/study/#practice` | 高二全學年段考（國語文、英語文、數學 A/B、物理、化學、地科、歷史、地理、公民、APCS 原創練習）；支援科目／學期／單元與整卷作答（`ready=2,501`）。 |
| 會考歷屆 | `/study/#cap` | 國中教育會考 104–115 年 × 5 科，60 份官方試卷、2,699 `ready`、267 閱讀題組與純插圖裁切（含數學非選、排除英聽音檔；103 年為純掃描檔暫未轉入）。匯入與修復腳本見 `scripts/digitize_cap.py`、`scripts/repair_cap_issues.py`。 |
| 學測刷題與原卷 | `/study/#gsat`、`#gsat-archive` | 111–115 年共 35 份電子化試卷（`ready=1,271`），支援整卷與篩選刷題，並保留 135 份官方原卷 PDF 備查。 |
| APCS 觀念／實作 | `/study/#apcs` | 觀念題依 Python／C 分類（177 `ready`；含 2016–2017 C 轉 Python 改寫題），程式碼以純文字等寬區塊呈現；實作題共 135 題，支援線上編輯與 `.py`／`.txt` 檔案上傳（≤64 KB、UTF-8 與 NUL byte 檢查），透過 gVisor 隔離 worker 執行評測。 |
| CTF 資安練習 | `/study/#ctf` | 預設顯示 9 階段／40 題固定 Learning Path（含 12 題自有教材與 8 道服務題），並保留 7 大分類系列（`ctf.json` 277 題，`ready=93` + 自有教材 12 題）。詳見 [docs/CTF_LEARNING_PATH.md](docs/CTF_LEARNING_PATH.md)。 |
| 機車筆試 | `/study/#motorcycle` | 50 題診斷、50 題弱點補強與 10 題追加練習（`ready=806`）。詳見 [docs/MOTORCYCLE.md](docs/MOTORCYCLE.md)。 |
| 段考原卷備查 | `/study/#term` | 完整段考 PDF 原卷、附件切換、題號定位與帳號隔離進度草稿（私人存取）。 |
| AI 指派測驗 | 首頁與 `?session=<id>` | 支援 MCP 派發一般題庫與單字測驗、倒數計時、「沒把握／猜的」與「題目有誤・略過不計分」（略過題自動標記且不計錯）。 |
| MCP 遠端工具 | `/study/#mcp`、`https://nex11.me/study/mcp` | `study_mcp.py` 提供 **22 個工具**：涵蓋題庫／原卷／CTF／單字／APCS 實作題檢索與讀取、題目批次審核、一般與單字測驗派發及報告查詢、學習摘要保存，以及管理員跨帳號檢視／派卷（非管理員存取他人資料回傳 403）。 |

> 完整題庫驗證狀態、盲測進度、APCS 測資合併進度與待辦事項見 [docs/VERIFICATION_CHECKPOINT_20261228.md](docs/VERIFICATION_CHECKPOINT_20261228.md)。

## 啟動

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci
npm run build
# 由服務環境提供與 auth 相同的 JWT_SECRET_KEY；不可將金鑰寫入版本控制。
.venv/bin/uvicorn app:app --host 127.0.0.1 --port 8160
```

本機入口 `http://127.0.0.1:8160/study/`。開發前端使用 `npm run dev`，代理到 8160。正式部署模板見 deploy/，同一主機使用 auth 的既有 EnvironmentFile，不複製金鑰。

## 題庫維護

```sh
gh repo clone yh11011/obsidian-vault /path/to/source -- --depth=1
.venv/bin/python scripts/build_bank.py --source /path/to/source
.venv/bin/python scripts/extend_all_subjects.py --source /path/to/source
.venv/bin/python scripts/add_apcs.py
.venv/bin/python scripts/extract_question_text.py --source /path/to/source
.venv/bin/python scripts/review_crops.py
```

題目及小題來源 ID 穩定，版本由內容雜湊生成；素材檔名亦包含來源與裁切雜湊。`data/catalog.json` 和 `data/import-report.json` 為可重建的題庫資料；`data/rendered/` 是必要的生成素材，部署時須保留。原始 PDF 不公開。`data/review/` 僅供本機核對，不由網站提供。

`scripts/build_bank.py` 定義經檢查的答案、知識點、裁切座標與疑義。`scripts/extract_question_text.py` 會在題庫匯入 SQLite 前，把可可靠提取的題目文字寫入每題 `body`：優先使用已審核 PDF 裁切範圍，其次沿用可信的逐題 Markdown，再嘗試從原卷定位單題文字；答案／詳解頁永遠不會作為題目文字來源。圖片仍保留給圖表、公式或文字提取失敗時作視覺備援。每題另記錄 `text_origin` 與 `text_status`，方便找出仍依賴圖片的項目。

來源版本若變更，先重新檢視全部裁切與答案，再發布。`data/IMPORT_REPORT.md` 列出原卷清冊及待確認項目。啟動時 `import_catalog()` 會將包含 `body` 的完整題目 JSON 版本化寫入 SQLite `question_versions.content`，所以正式作答讀取的是資料庫中的題目文字，不需要在請求時重新解析 PDF。舊版本及素材不可刪除，因歷史作答會使用；不更新既有作答的題目版本。停用題目不再新出題，歷史紀錄仍可查看。

## 規則與 API

所有 API（除 login、health）驗證 HS256 JWT、到期時間及 sub。

- `GET /study/api/catalog`、`GET /study/api/questions`、`GET /study/api/papers`：範圍、安全題幹與整卷清單（支援 `track=term|gsat|apcs|cap`、`semester`、`offset`/`limit`），不含正解；自動排除無正解／`grading='record'` 的選擇題與 `question_audits.audit_status='flagged'` 題目。
- `POST/GET /study/api/sessions`、`GET /study/api/sessions/{id}`、`GET /study/api/ai-quizzes`：建立、列出與恢復練習（含 AI 指派測驗）。
- `PUT /study/api/sessions/{id}/drafts/{qid}`：revision 樂觀鎖；衝突回傳 409。
- `POST /study/api/sessions/{id}/attempts/{qid}`：submission_id 冪等提交。
- `PATCH /study/api/attempts/{id}`：非選題自評、錯因標記；不能改寫自動判分。
- `GET /study/api/history`、`GET /study/api/analytics`：私有作答與統計。
- `GET /study/api/media/{qid}/{question|answer}/{index}`：需登入；答案素材須先提交該題。
- 專區模組 API：單字 `/study/api/vocab/*`（`vocab.py`）、機車 `/study/api/motorcycle/*`（`motorcycle.py`）、APCS `/study/api/apcs/*`（`apcs.py`、`apcs_worker.py`）、原卷 `/study/api/library/*`（`library.py`）、CTF `/study/api/ctf/*`（`ctf_path.py`、`ctf_learning.py`、`ctf_series.py`）。

單選比對代碼，多選比對集合；部分選對仍判錯，不模擬倒扣。非選填答後自評，pending 不算錯。首次自動判分的不同題目少於 5 題顯示資料不足，至少 5 題且低於 70% 為優先複習。自評、重做、自信與手動錯因分開呈現；無能力診斷推論。

## 驗證

```sh
.venv/bin/python -m pytest -q
npx playwright install chromium
npm run build
npx playwright test
```

API 測試使用臨時資料庫與測試金鑰。瀏覽器測試啟動 8161 隔離服務與模擬登入，不操作真實帳號或正式作答資料。生產服務絕不能使用 `scripts/test_server.py`。

## 部署、備份及復原

公開入口 `https://nex11.me/study/`，Nginx 僅新增 `/study/` 路由到獨立 loopback 8160，不改動現有 Tunnel 或 DNS。正式服務 `study.service` 開機啟動。

部署前備份 `data/study.db`（SQLite backup API，可安全處理 WAL）、題庫 JSON、必要素材及 Nginx 站台設定。正式資料庫僅存業務資料，不存密碼。執行 `scripts/backup.py` 產生含時間的備份。

復原時停止 Study，保留當前資料庫副本，再使用 SQLite backup API 將選定備份還原；還原相應題庫與素材後啟動服務。若需撤回路由，只移除本次新增的 `/study` 與 `/study/` location；執行 `nginx -t` 通過後 reload。不要覆蓋其他服務後續修改的整份 Nginx 設定。

檢查 `systemctl status study`、`journalctl -u study` 及 `/study/api/health`。未登入 `/study/api/catalog` 應為 401，SPA 與 hashed assets 應為 200。API 回應 no-store，hashed assets 才可長期快取。

## 2026-09 ～ 2026-12 架構演進摘要

首頁整合單字、段考、會考、學測、資訊（APCS / CTF）與機車筆試；原本的 Markdown 筆記功能（`#notes`、`/study/editor/` 與筆記 API／MCP 工具）已於 **2026-12-21** 獨立拆分為 `/home/ubuntu/nex11/note`（`https://nex11.me/note/`、`note.service`、loopback `8161`）。

- **統一題庫索引與單卷增量入庫**：`question_bank.py` 建立 `exam_papers`、`question_passages`、`question_catalog`、`taxonomy_tags` 與 `question_fts`（FTS5 全文檢索），搭配 `scripts/bank_cli.py` 支援單卷原子 Upsert 與 `scripts/digitize_cap.py`／`scripts/repair_cap_issues.py` 處理會考歷屆試題與純插圖裁切；另 `app.py` 的 `import_catalog()` 預設僅於空資料庫或顯式設定 `STUDY_AUTO_IMPORT_CATALOG=1` 時執行，避免服務重啟覆蓋正式題庫。
- **APCS 沙盒強化與 `.py` 上傳**：`apcs.py` 拒絕 NUL byte（`\x00`）；`apcs_worker.py` 強化 `--ipc=none`、`--ulimit nproc=32:32`、`fsize=1048576:1048576`、`core=0:0`；`scripts/verify_apcs_tests.py` 支援 `--jobs` 平行驗證、`--only`、`--continue-on-error` 與哨兵負對照組；前端 `src/Apcs.tsx` 支援上傳 `.py`／`.txt` 程式碼（≤64 KB）。沙盒整合測試：`STUDY_TEST_APCS_SANDBOX=1 .venv/bin/python -m pytest -q tests/test_apcs_sandbox.py`。
- **國中英文 1200 單字與跨帳號派卷**：`vocab.py` 與 `scripts/import_vocab_1200.py` 匯入 1,262 筆字彙（48 主題分組）與獨立測驗流程。
- **MCP 擴充至 22 個工具**：在既有讀取／摘要工具之外，新增題目批次審核與檢索（`batch_read_questions`、`set_question_audit`）、一般與單字測驗派發及檢討（`create_quiz_session`、`list_custom_quizzes`、`get_session_report`、`mark_quiz_reviewed`、`list_study_users`、`list_vocab_groups`、`search_vocab_words`、`create_vocab_quiz_session`、`get_vocab_progress`），以及 APCS 實作題專用工具（`list_apcs_coding_problems`、`read_apcs_coding_problem`、`get_apcs_coding_records`）；`search`、`read_content` 與 `read_image` 同步支援 `apcs_coding` 與 `apcs_asset`。
- **既有授權與來源規範**：`GET /study/api/me` 回傳 Study 本地角色；私人資源授權依 owner ID。匯入腳本：`scripts/import_gsat.py`、`scripts/import_ctf.py`、`scripts/digitize_cap.py`、`scripts/import_vocab_1200.py`。來源與清單保留於 `data/private`，不放 `dist`，也不提交版本控制。完整安全與授權判斷見 [docs/SOURCES_AND_RIGHTS.md](docs/SOURCES_AND_RIGHTS.md)、[sandbox/README.md](sandbox/README.md)。

## 從 GitHub checkout 還原

Repository 僅保存程式碼、匯入工具、測試和文件；`data/`（題庫內容、PDF、下載的 CTF repositories、角色設定、筆記設定及作答資料）不提交。新環境須依前述匯入指令重建，或從自己的私人備份還原 `data/`，並自行設定 JWT / GitHub 授權。依賴正式題庫的整合測試也需要先還原題庫資料；不能將未還原題庫的空白 checkout 當成已備妥完整內容的部署。

## 2026-09-14 作答條件與登入修正

Study 全部學習入口現在先使用既有 nex11 帳號登入（包含學測）；`/study/api/access` 依目前題庫可见性決定學測入口是否顯示。現有官方完整原卷仍供 nex11 帳號閱讀，受限答案僅供 YH。若資料本身設為 owner，非擁有者清單、導覽與直接檔案 API 均不可存取。手機頂列可確認帳號並登出／切換。

CTF 匯入會呼叫 `scripts/audit_ctf.py` 核對每題的題幹、參賽附件、SHA256 與環境條件，產生 `data/private/ctf-readiness-report.json`。目前 96 題資料備齊、2 題須先啟動已驗證沙盒、179 題尚未可作答。預設只顯示資料備齊題目；未就緒題仍可查閱缺漏原因，不允許提交旗標。這是材料／環境檢查，不代表每一道題都已解出。

`obligatory-rsa` 已依原始數值修正密文名稱 ct1/ct2，提供不含解答的 JSON／文字附件；匯入及測試會獨立驗證兩組 RSA 密文可還原同一旗標並重新加密吻合。補回 CSAW 的 7 題參賽 handout（不散布 infra 的旗標、解答或禁止提供的源碼）。`scripts/recover_forensings.py` 可從主辦方指定來源下載缺失的約 416 MB 鑑識 ZIP，核對固定 SHA256 且不解壓、不執行；來源檔案和下載證據保存在私人 data/recovered。

候選前端可用 `npm run build -- --outDir /tmp/study-candidate-build` 建置，再以 `STUDY_DIST=/tmp/study-candidate-build npx playwright test` 驗證，通過才發布到 dist。

## CTF 系列練習

`/study/#ctf` 預設為固定 Learning Path；Browse All Challenges 保留七個分類系列與系列題目清單：密碼學、數位鑑識、逆向工程、二進位利用、Web 安全、公開情報、綜合解題。系列卡顯示總題數、資料備齊數、需沙盒數與原有作答進度；系列內由易到難排序，可搜尋及依作答條件篩選，回到清單會更新進度。

`ctf_series.py` 在匯入時為每題指定唯一系列、穩定排序序號及有來源的難度。原作者 Difficulty 優先；無原作者標示時，固定 points ≤100／200／300／400／其餘依序估計為入門／基礎／中階／進階／挑戰，介面明示「估計」。動態配分不作難度依據，缺少可靠資料的題目列為待評級並置後。目前 12 題原作者標示、133 題固定配分估計、132 題待評級。跨年份配分並不等於客觀難度。

題目 ID、權限與作答資料不變；可作答條件仍獨立於難度。排序不會將未就緒環境包裝成可練習題。匯入輸出採暫存檔原子替換，避免線上讀到不完整 JSON。
# Rebuilding the Study question bank

Question Markdown and PDFs are build-time inputs only.  The running API serves
the versioned JSON stored in SQLite (`question_versions.content`) and never
reads the vault, Markdown, or PDFs for a practice request.

Run the complete fail-closed rebuild (production publication uses its configured
SQLite database):

```bash
./scripts/rebuild_questions.sh /home/ubuntu/study-source data/study.db
```

The command builds the catalog, repairs question groups and answerless choice
types, extracts trustworthy text, creates crop review sheets, versions the
catalog without deleting old question versions, and audits the resulting
SQLite database. All raw writes occur in a private candidate directory. The
command checks source/code/input hashes, complete coverage, and any loss of
previously served questions before publication. An original may be retired only
when a source-bound, content-verified adaptation explicitly replaces that source
ID; the original and its historical versions remain present. It stops on the first failure.
A successful final report has
`"failed_ready_questions": 0` and `"passed": true`.

Existing attempts, drafts, and sessions are preserved: old question versions
are deactivated rather than deleted, while new sessions select only active
`ready` rows.

To build and inspect a candidate without changing the deployed catalog or DB:

```bash
./scripts/rebuild_questions.sh /home/ubuntu/study-source data/study.db --candidate-only --output /tmp/study-candidate
# After inspecting the reported candidate and its build.log:
.venv/bin/python scripts/rebuild_questions.py --publish /tmp/study-candidate
```

A complete updated private review ledger can be supplied with `--reviews /private/path/reviews.json` when building a candidate. It is copied into the isolated candidate and published with the catalog only after validation; the live ledger stays unchanged during review. Source-bound reviewed figures are re-rendered from their pinned regions and must match the ledger's PNG hashes before compilation.

`--publish` rejects a candidate if any sealed artifact, source document, code,
private review, live catalog or index has changed. Immutable images are installed
before metadata; existing image names cannot be overwritten with different bytes.
For the configured production working copy, the final publication stops the
running `study.service`, backs up SQLite into `data/private/rebuild-backups/`,
imports versions into the **current** live DB, audits inside that transaction,
and checks every user table and historical question version before commit. It
then starts the service. The candidate DB never replaces live user data. Inspect
`data/private/rebuild-publication.json` for the latest publication evidence.

Metadata recovery stays available until database validation has committed. If a
process is interrupted, normal service startup restores the previous metadata
and reimports that catalog, keeping any historical versions already inserted.
The internal `build_question_candidate.sh` refuses to run in the live working
copy. Candidate logs, source PDFs, and backup DBs remain private and are not
served by the website or committed to Git.

### 題目校對與純文字改編

逐題校對紀錄放在忽略的 `data/private/question-reviews.json`，包含原始來源 SHA、題幹核對及答案推導。`python -m scripts.apply_question_reviews` 可從不可變的 catalog 快照編譯候選題庫，輸出每題 verified／adapted／pending 的私人報告。結構檢查通過不代表內容與答案已核對。

改編題使用獨立 source_id 並記錄 original_source_id；原版保留為待修訂題，舊練習與作答不刪除。校對後更動題幹、選項、答案或來源會使內容指紋失效，匯入時停用至重新核對。重建流程存在私人校對檔時會套用修正；來源 SHA 變動會中止套用，避免沿用過期答案。

候選題庫可用 `STUDY_CATALOG=/absolute/path/catalog.candidate.json` 搭配隔離 `STUDY_DB` 驗證；候選前端用 `npm run build -- --outDir /tmp/study-candidate-dist --emptyOutDir` 建置，瀏覽器測試以 `STUDY_DIST=/tmp/study-candidate-dist npm run test:e2e` 指定，避免驗證過程替換正式 dist。


## 完整原卷與來源索引

`/study/#term` 提供全部已取得的高二段考來源原卷；由段考練習頁或交卷後的來源連結進入。原卷、逐題索引及參考附件維持私人存取。學測沿用 `/study/#gsat`，並保留既有答案附件權限。原卷閱讀支援附件切換、題號定位、逐頁顯示與原有整卷筆記；圖片與公式以原 PDF 為準。逐題文字是輔助索引，不能視為已完成內容校對，也不會自動加入現有刷題題池。

產生資料先使用隔離目錄：

1. `scripts/extract_all_gsat.py --output <private-candidate.json>` 重新擷取 111–115 學測；只有明確傳入 `--db` 才寫入 SQLite，而且一律 `active=0`、`pending_review`，拒絕覆寫活躍題目。
2. 將既有私人 `gsat.json` 與 `gsat/` 複製至候選私人目錄，再執行 `scripts/build_exam_materials.py --private <candidate-private-dir> --gsat-questions <private-candidate.json>`。它保留來源 PDF 原始位元組、SHA256、所有頁面及既有學測 ID／附件權限，建立段考清冊及來源索引。
3. 執行 `scripts/audit_exam_materials.py --private <candidate-private-dir> --output <private-report.json>`。`files_passed` 只代表檔案、頁數、索引與來源雜湊通過；`content_review_complete` 不因此變成 true。缺原始答案／評分依據的試卷須明列待補件。
4. 候選資料測試可設定 `STUDY_LIBRARY_DIR`，配合隔離的 `STUDY_DB` 與 `STUDY_CATALOG`；不要以正式 SQLite 作為測試資料庫。驗證後才以原子替換發布私人清冊，保留資料庫及原清冊備份。

私人 `answer-evidence.json` 記錄答案修復前後的內容指紋、來源 SHA256 與頁碼。`scripts/apply_answer_evidence.py` 僅替換已確認的參考答案，保留題型、grading、可用狀態；來源或題幹變動會中止套用。重建流程會套用該檔，舊作答繼續引用原題版本。

若官方 PDF 本身有題號誤植，可在該科私人下載目錄放置 `answer-heading-corrections.json`，內容必須綁定來源 SHA256、實際頁碼及確切原字串；更換來源後必須重新核對，不修改原始 PDF。

## CTF Learning Path

`/study/#ctf` 現在預設顯示九階段、40 題固定主線，保留 Browse All Challenges。新增 12 題自有銜接練習、三層提示、學習卡與補強題；8 道既有服務題沿用原題固定映像並提供本機啟動／重置。教材準備、readiness 驗收、schema 與限制詳見 [CTF Learning Path](docs/CTF_LEARNING_PATH.md)。私人素材與旗標不提交，還原原題資料後需執行 prepare 與 audit。


### PDF-only 段考補匯與完整性檢查

`scripts/import_pdf_questions.py` 使用私人 `data/private/term-pdf-layouts.json` 中已核對的題號、題型、頁碼與範圍，補匯沒有逐題 Markdown 的原卷。來源 SHA256 不符、範圍超出題目頁、重複題號或原卷／逐題資料缺漏時會中止。來源僅有掃描或公式擷取不完整時，保留原卷與待校對文字，不猜答案、不自動升級為 ready。重複匯入會保留既有題目與後續校對。

```bash
.venv/bin/python scripts/import_pdf_questions.py --check --db data/study.db
```

檢查同時比對原始 PDF 清冊、逐題 Markdown、已核對 PDF 題號與資料庫的 active source IDs，報告位於 `data/private/term-import-coverage.json`。覆蓋完整不代表內容與答案逐題校對完成。重建題庫與原卷索引時，須一併還原私人題號範圍清冊。

### 題目查詢與學期

`GET /study/api/questions` 保持陣列回應，預設每頁 100 題；支援 `offset` 與 `limit`（1–200），回應標頭 `X-Total-Count` 為篩選後總數，`X-Next-Offset` 為下一頁位置（末頁為空字串）。仍需登入，回應不包含答案。`semester=1` / `semester=2` 可分別查上下學期；建立練習同樣支援 `semester`，省略或填 0 時涵蓋全部學期。

原卷清單 `GET /study/api/library?track=term&q=...` 可查題幹、科目與年度；查詢不包含參考答案，也不搜尋無權讀取的私人試卷。原卷進度尚未保存時，瀏覽器依帳號與原卷保留本機草稿；保存失敗或儲存期間的後續編輯不會被清除。

### 附圖與 PDF 發布恢復

`repair_question_materials.py` 從來源雜湊相符、已核對的 `crop_rects` 恢復題目附圖，記錄 `visual_materials` 的原卷範圍與 PNG SHA256。附圖補充文字題幹，不代表答案已逐題校對；未核對圖片與答案頁不可當作題面。匯入與讀取附圖時均檢查完整性。缺少完整題目／音檔的聽力資料保留待補件，不因結構檢查通過就開放作答。

PDF 補匯以 `file_publication.py` 發布預先準備的 catalog、索引與清冊；錯誤時回復原檔，程序中斷時保留私人 journal，正式服務啟動時先恢復再讀取題庫。`--check` 不會執行恢復；若偵測尚未完成的發布，會明確中止驗證。完整重建也使用隔離候選、來源／內容雜湊閘門及同一發布 journal；資料庫驗證完成前不移除恢復紀錄。PDF 補匯取得發布鎖後再次核對輸入，拒絕覆寫並行發布的新版本。


已校對的來源附圖可在私人清冊指定 `figure_redactions`（頁碼與 PDF 座標），排除來源中已填上的解答；裁切與遮除範圍都綁定 PNG 證據及內容指紋。重建會在記憶體中的 PDF 副本重現遮除，不修改來源 PDF，也不覆寫舊版圖片。跨出裁切範圍或沒有對應附圖的遮除會中止。`scripts/pdf_review_text.py` 使用文字基線選取已核對的來源行，避免數學／圈號字型異常大的邊界框打亂題目順序；不據此猜題組或答案。

改編題公開來源說明由年度、科目與原題號產生；可能包含正解或推導的編輯理由只在交卷後的詳解提供，避免作答前由說明文字洩漏答案。

`pytest.ini` 限定只收集 `tests/`，成功測試的隔離暫存會自動刪除，失敗測試依 `tmp_path_retention_count=1` 保留最近資料供除錯，避免每輪題庫整合測試留下數 GB 的 SQLite 副本。
