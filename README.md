# Study

高二全學年段考與 APCS 類型練習網站：國語文、英語文、數學 A、數學 B、物理、化學、地科、歷史、地理、公民、APCS；另提供國寫完整原卷。使用 nex11 auth 帳號，答案比對判分與非選題自評，網站不呼叫外部 AI API；可透過 MCP 讓 AI 客戶端讀取授權資料並新增學習摘要，見 [MCP.md](MCP.md)。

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

- `GET /study/api/catalog`、`GET /study/api/questions`：範圍與安全題幹，不含正解。
- `POST/GET /study/api/sessions`、`GET /study/api/sessions/{id}`：建立、列出與恢復練習。
- `PUT /study/api/sessions/{id}/drafts/{qid}`：revision 樂觀鎖；衝突回傳 409。
- `POST /study/api/sessions/{id}/attempts/{qid}`：submission_id 冪等提交。
- `PATCH /study/api/attempts/{id}`：非選題自評、錯因標記；不能改寫自動判分。
- `GET /study/api/history`、`GET /study/api/analytics`：私有作答與統計。
- `GET /study/api/media/{qid}/{question|answer}/{index}`：需登入；答案素材須先提交該題。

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

## 2026-09 學習系統擴充

首頁三類：段考、學測、資訊（APCS / CTF），另有 Markdown 筆記。

- `/study/#gsat`：匿名可讀完整學測原卷；111–115 年共 35 份、135 個 PDF。其他參考附件只供 YH。
- `/study/#ctf`：289 題（含 12 題自有教材）、分類／環境篩選、參賽附件、旗標比對、私有筆記與解答揭露紀錄；目前限 YH。
- `/study/#notes`：整個私人 Vault 的知識檢視入口：閱讀、全文搜尋、資料夾／標籤／網站分類、全域及鄰近關係圖、最近更新／未分類／孤立筆記／待整理連結。只有分類操作會修改 YAML，正文編輯前往獨立工作區。
- `/study/editor/`：Obsidian 風格工作區，支援資料夾樹、多筆記分頁、Markdown 編輯／預覽、大綱、反向連結、連結選擇器及改名／搬移／垃圾桶恢復。停筆 2 秒自動同步；每個分頁各自保存草稿，以帳號與固定 ID 隔離，沿用舊路徑草稿。`Ctrl/Cmd+S` 手動同步；預設編輯正文，切換「完整 Markdown」可編輯 YAML。圖片／附件僅呈現文字連結，HTML 不執行。Obsidian 本機仍需既有 Git 同步工具拉取。

- `GET /study/api/me`：Study 本地角色；YH 的 auth sub=1 已登記 admin。私人資源授權依 owner ID，不是所有 admin 或登入者。

匯入腳本：`scripts/import_gsat.py`（需 requests / beautifulsoup4）、`scripts/import_ctf.py`（標準庫）。來源與清單保留於 `data/private`，不放 dist，也不提交版本控制。完整安全與授權判斷見 `docs/SOURCES_AND_RIGHTS.md`、`sandbox/README.md`。

整理與連結探索：屬性與關聯面板依共同標籤、分類及對外連結推薦尚未連結的筆記，並顯示原因；「未連結提及」搜尋其他筆記正文中的標題／檔名，排除 YAML、程式碼、既有連結與垃圾桶，最多顯示 50 處。工作區可開啟並選取提及，再按「將提及連結至…」轉為固定 ID 連結；若已有草稿或來源版本改變，停用此操作並保留草稿。這些探索只讀取 Vault，同意轉換後才會透過既有自動同步儲存。

編輯時輸入 `[[` 可搜尋標題／路徑，以 ↑ ↓ 選擇、Enter 插入、Esc 關閉；僅補全已有固定 ID 的有效筆記。`Ctrl/Cmd+O` 快速切換筆記，`Ctrl/Cmd+B`／`I` 加入粗體／斜體，`Ctrl/Cmd+E` 切換編輯／預覽。

筆記後端使用既有 `gh` 系統授權；GitHub token 不傳給瀏覽器。repo / branch / owner 存於 `data/private/notes-config.json`，原 folder 設定保留但收錄範圍已擴為整個 Vault。非隱藏 `.md` 遞迴收錄，UTF-8 上限 200,000 bytes，排除 symlink 與保留目錄 `Study-Trash`。GitHub 截斷清單不更新索引；離線可看上次索引，不能寫入。

索引及 Git bare 快取存於 `data/private/notes-index.json`、`data/private/notes-vault.git`；不檢出或執行 Vault 程式。Git 全歷史提供每篇最近提交時間，首次建立在背景進行，之後每 15 秒檢查遠端版本。前端只載入索引，正文按需讀取，全文搜尋在後端執行。關係圖用 Canvas，列表與遷移預覽分頁呈現。

固定 ID 存於 YAML `study_id`（UUID），網站分類存於 `study_categories`（字串陣列）；其餘屬性與正文保留。網站新增連結格式 `[[id:UUID|標題]]`，可帶 `#標題` 錨點；改名／搬移不變更 ID。既有 Wiki 與相對 Markdown 連結仍可解析，重名／未找到目標顯示待整理。**ID 連結由網站解析，Obsidian 原生不會自動解析此自訂格式。**

工作區的「固定 ID 導入」先產生差異預覽，確認後才整批套用。無法解析的連結保持原文；重複／無效 ID、無法安全更新的 YAML 與超限筆記不自動修改。多檔案操作建立一個 Git tree／commit，再以 `force:false` 更新分支，衝突不覆寫遠端。整批套用採背景工作，可返回頁面查看結果。保留原／新 commit；需要回復時在本機 Vault 對遷移 commit 執行 `git revert <commit>`，不要強制推送。未完成 ID 導入、仍有路徑反向連結的筆記不能搬移，避免失效。

刪除採軟刪除至 `Study-Trash/<操作UUID>/<原路徑>`，恢復保留 ID，目的路徑已存在時拒絕覆寫。私人索引、預覽、背景工作狀態與 Vault 不提交至 Study repository。測試用隔離資料與 GitHub mock，不寫正式 Vault。

筆記 API（全部要求 Vault 擁有者登入）：

- `GET /study/api/notes`、`GET/PUT /study/api/notes/{path}`：相容檔案清單及安全子路徑讀寫，PUT 保留 SHA 衝突檢查。舊單層檔名仍對應原 folder；新工作區以 `vault_root=true` 明確指定根目錄語意。
- `GET /study/api/notes/index?q=...&refresh=true`：metadata、圖關係、全文比對及背景更新狀態，無正文；`GET /study/api/notes/by-id/{id}`：ID 讀取。
- `GET /study/api/notes/mentions?path=...`：未連結提及的正文摘錄、來源 SHA 及 UTF-16 定位範圍；只讀取擁有者的 Vault。
- `PUT /study/api/notes/categories/{path}`：`{sha, values}`；`POST /study/api/notes/operation`：`{head, action, path, destination}`，action 為 move／delete／restore。
- `POST /study/api/notes/migration/preview`：基準 commit、token 與變更摘要；`GET /study/api/notes/migration/diff?token=...&path=...`：單篇差異。
- `POST /study/api/notes/migration/apply?background=true`：`{token}`；`GET /study/api/notes/migration/status?job=...`：進度及原／新 commit。

新增資料表只包含 Study 角色與 library_progress，不更動既有作答。遷移及回復計畫見 `docs/EXPANSION_PLAN.md`。所有 pytest 僅收集 `tests/`，避免執行下載題庫裡的測試檔。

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
