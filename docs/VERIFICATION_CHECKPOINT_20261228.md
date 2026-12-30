# Study 全題庫驗證階段性紀錄（2026-12-28）

> **狀態：依使用者指示暫停於階段性里程碑**（僅記錄目前已確認沒問題、剛剛完成待合併／審修、與下次接續項目；**尚未執行最終建置、全量 `pytest`、服務重啟與上線驗收**）。

- 彙整後的盲測續跑快照：[blind_qa_checkpoint_20261228.json](file:///home/ubuntu/.gemini/antigravity/brain/47d96644-947c-4a98-a2a0-57f7b78eaf48/scratch/blind_qa_checkpoint_20261228.json)（3 份計分檔 + 159 份原始作答檔，`source_errors=[]`）
- 統計摘要檔：[checkpoint_stats_20261228.json](file:///home/ubuntu/.gemini/antigravity/brain/47d96644-947c-4a98-a2a0-57f7b78eaf48/scratch/checkpoint_stats_20261228.json)
- 異動前完整備份：
  - DB：`data/backups/study-goal-20261227.db`（121,753,600 bytes）
  - 私人設定：`data/private/backups/test-overlays.goal-20261227.json`、`ctf.goal-20261227.json`、`ctf-learning-overrides.goal-20261227.json`、`ctf-service-verification.goal-20261227.json`

---

## 一、已經確認沒問題的項目

### 1. 後端防線與沙盒強化（單元／沙盒測試已通過）
- **`app.py` 過濾強化 & `tests/test_api.py` 回歸測試**：
  - 排除 `single`/`multiple` 但無正解或 `grading='record'` 的選擇題，並於 `_query_catalog_rows(only_ready=True)`、`list_papers()`、`catalog()` 排除 `question_audits.audit_status = 'flagged'`。
  - 基線測試（`test_api.py`、`test_apcs.py`、`test_question_bank.py`、`test_ctf_learning.py`、`test_vocab.py`）：**46 passed**（新增回歸測試前）；新增 `answerless` / `flagged` 目標測試：**2 passed**。
- **APCS 沙盒隔離與 `.py` 上傳程式碼**：
  - `apcs.py` 新增 NUL byte (`\x00`) 驗證；`apcs_worker.py` 強化 `--ipc=none`、`--ulimit nproc=32:32`、`fsize=1048576:1048576`、`core=0:0`；`scripts/verify_apcs_tests.py` 改用 `__WRONG_OUTPUT_SENTINEL__` 作為負對照組。
  - `src/Apcs.tsx` 已加入 `.py` / `.txt` 檔案上傳按鈕（≤64 KB、UTF-8 嚴格解碼、NUL 檢查）——*註：前端程式碼尚待執行 `npm run build` 打包上線*。
  - `STUDY_TEST_APCS_SANDBOX=1 .venv/bin/python -m pytest -q tests/test_apcs_sandbox.py`：**9 passed**（涵蓋 `/tmp` 寫爆、`/dev/shm`、宿主探測、深遞迴、網路/DNS 封鎖、fork bomb、NUL byte 拒絕）。

### 2. 第一階段資料庫結構清洗（`data/study.db`）
- `PRAGMA integrity_check` = **`ok`**；`question_catalog` 共 **10,682** 題（`ready=7,457`、`disputed=3,225`）；`exam_papers` 共 **263** 份（`SUM(ready_count)=7,457`）。
- 結構稽核全數清零：`flagged_in_ready=0`、`missing_fts=0`、`pua=0`、`leak=0`、`dup_opts=0`、`choice_no_key=0`、`missing_img=0`、`swallowed=0`（僅保留 `history-11312-單選題-18` 的合法阿拉伯文）。
- `question_audits`（對接 `questions.id`）：`active=1` 中 `verified=4,435`、`unverified=2,699`、`flagged=3,191`、`none=376`。各軌 `ready` 審核狀態：
  - `apcs`：`verified=177`
  - `gsat`：`verified=1,271`
  - `motorcycle`：`verified=806`
  - `term`：`verified=2,181`、`none=320`
  - `cap`：`unverified=2,699`、`none=3`

### 3. APCS 實作題已通過 gVisor 驗證
- `data/private/apcs/test-overlays.json` 中已有 **51 / 135 題**完成 gVisor 沙盒驗證（`judge_ready=true`、`sandbox="verified"`），其餘待合併／驗證見第二節。

### 4. CTF 題庫與學習主線（磁碟快照驗證）
- `data/private/ctf.json` 共 **277 題**：`ready=93`（全為 `offline`，`ready_no_hash=0`）、`setup=169`、`blocked=15`（`all_modes`: `offline=100`、`service=176`、`vm-required=1`）。
- 搭配 `ctf_education.py` 自有教材 **12 題**，合計 **105 題 `ready`**。
- `data/private/ctf-path-readiness.json`（`tested_at: 2026-12-28T02:10:56Z`）：學習主線 **40 / 40 通過**（`failed=[]`，含 13 題 service 啟動／健康檢查／重置／loopback 驗證通過）。

### 5. 國中 1200 單字與機車筆試結構
- **國中 1200 單字（`vocab_words`）**：共 **1,262 字 / 48 組**；`empty_word=0`、`empty_meaning=0`、`dup_words=0`、`paginated_verified=1262`、`topic_groups_quiz_ok=48`；`en_to_zh` / `zh_to_en` / `listening` / `mixed` 四種測驗模式與錯字本／星號複習均 `pass`（註：`empty_example=1262`，目前資料庫無例句欄位內容）。
- **機車筆試（`motorcycle`）**：806 題 `ready` 結構檢查缺選項／缺正解 **`bad=0`**；盲測已通過 **641 題**。

### 6. 子代理盲測已通過（`pass`）：**3,766 / 7,457 題**
> 以下總表統計自 [blind_qa_checkpoint_20261228.json](file:///home/ubuntu/.gemini/antigravity/brain/47d96644-947c-4a98-a2a0-57f7b78eaf48/scratch/blind_qa_checkpoint_20261228.json)，共已作答 **5,285 / 7,457 題**（`pass=3,766`、`issue_only=1,162`、`wrong=357`、`untested=2,172`）。

| 軌道 | 科目 | Ready | Pass (OK) | IssueOnly | Wrong | Untested |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| apcs | APCS | 177 | 161 | 16 | 0 | 0 |
| cap | 國文 | 544 | 431 | 105 | 8 | 0 |
| cap | 數學 | 321 | 42 | 67 | 14 | 198 |
| cap | 社會 | 711 | 262 | 116 | 13 | 320 |
| cap | 自然 | 628 | 141 | 65 | 12 | 410 |
| cap | 英語 | 498 | 316 | 125 | 10 | 47 |
| gsat | 國寫 | 10 | 8 | 2 | 0 | 0 |
| gsat | 國綜 | 182 | 152 | 21 | 9 | 0 |
| gsat | 數學 A | 100 | 24 | 39 | 24 | 13 |
| gsat | 數學 B | 100 | 0 | 0 | 0 | 100 |
| gsat | 社會 | 326 | 278 | 38 | 10 | 0 |
| gsat | 自然 | 289 | 125 | 121 | 5 | 38 |
| gsat | 英文 | 264 | 178 | 15 | 71 | 0 |
| motorcycle | 機車筆試 | 806 | 641 | 8 | 9 | 148 |
| term | APCS | 24 | 0 | 0 | 0 | 24 |
| term | 公民 | 343 | 170 | 55 | 34 | 84 |
| term | 化學 | 237 | 0 | 0 | 0 | 237 |
| term | 國寫 | 2 | 2 | 0 | 0 | 0 |
| term | 國語文 | 281 | 104 | 27 | 48 | 102 |
| term | 地理 | 224 | 96 | 96 | 32 | 0 |
| term | 地科 | 149 | 0 | 0 | 0 | 149 |
| term | 數學 A | 172 | 97 | 61 | 14 | 0 |
| term | 數學 B | 300 | 0 | 0 | 0 | 300 |
| term | 歷史 | 252 | 173 | 54 | 25 | 0 |
| term | 物理 | 164 | 124 | 29 | 9 | 2 |
| term | 英語文 | 353 | 241 | 102 | 10 | 0 |
| **合計** | — | **7,457** | **3,766** | **1,162** | **357** | **2,172** |

---

## 二、剛剛完成（待合併／審修）的項目

### 1. APCS 實作題測資產生完成（**135 / 135 無缺漏**，尚待合併與跑 gVisor）
先前缺的最後 5 題（`apcs202603mh3`、`apcs202606m2`、`apcs202606m3`、`apcs202610m1`、`apcs202610m2`）亦已於 `2026-12-28 07:18` 寫入 `scratch/apcs_generated/`：
- **已併入 `test-overlays.json` 但尚未跑 gVisor（14 題）**：
  `apcs201603p4`, `apcs201610p4`, `apcs201703p3`, `apcs201703p4`, `apcs201710p3`, `apcs201710p4`, `apcs201802p3`, `apcs201802p4`, `apcs201810p3`, `apcs201902p2`, `apcs201902p3`, `apcs201902p4`, `apcs201906p3`, `apcs201906p4`
- **僅存於 `scratch/apcs_generated/`（待併入 `test-overlays.json` 並跑 gVisor，70 題）**：
  `scratch/apcs_generated/` 共 94 檔（與 `test-overlays.json` 重疊 24 檔，純新增 70 檔）。
- **尚未產生測資檔：0 題**。
- *註：`data/study.db` 的 `apcs_versions` 尚未發布新測資，目前線上仍為 `coding judge_ready=41/135`、`concept active=178`（`apcs-2025-範例-C-concept-26` 仍為 `active=1`）。*

### 2. 子代理盲測標記出問題／答錯：**1,519 題**（`1,162 issue_only` + `357 wrong`，`scratch/patches/` 尚無修補檔）

**問題標籤統計（可複選）：**
- `ocr_error`: **462**
- `missing_or_bad_image`: **327**
- `missing_passage`: **288**
- `option_merged`: **260**
- `math_corrupted`: **240**
- `header_footer_debris`: **137**
- `ambiguous_or_wrong_key`: **27**
- `explanation_leak`: **4**

**高密度問題考卷／族群（依嚴重度優先）：**
- **學測自然 (`gsat-111/112/113/114-natural`)**：缺／爛圖、OCR 錯誤與數學式損毀（`111`: 37 題、`114`: 30 題、`112`: 26 題、`113`: 19 題）。
- **學測英文 (`gsat-111..115-english`)**：每份皆有 14 題（共 70 題）被標 `missing_passage`；**複查發現 DB 本身已有 39–40 題具 `passage_id`**，復工時須先確認是否為盲測匯出未附 `passage_text`，切勿直接亂改 DB。另 `112` 有 9 題 `ocr_error`、`111..115` 有少量裁圖問題。
- **學測數學 A (`gsat-111-math-a` 等)**：`111` 15 題受 `ocr_error` / `math_corrupted` 影響；全科 39 `issue_only` + 24 `wrong`。
- **段考地理／歷史／公民／國語文／英語文**：
  - `term-112-2-2-geography-5ac14ee22e`（31 題：`missing_passage` / `missing_or_bad_image` / 頁首頁尾）
  - `term-113-2-3-chinese-g1-a2dfa4bf30`（30 題：28 `wrong`，須查答案鍵與題組）
  - `term-114-2-1-english-08a166352e`（30 題：26 題 `header_footer_debris`）、`term-114-1-1-english-db87cb17f9`（21 題：20 題頁首頁尾）、`term-113-2-1-english-f9fb1a51b5`（18 題：18 題頁首頁尾）
  - `term-113-1-3-civics-28536617bd`（24 題）、`term-112-1-3-geography-6adbc6e5b3`（23 題）、`term-113-2-1-history-5206713163`（23 題）、`term-113-1-2-civics-nat-c09f009a39`（21 題）、`term-113-1-3-geography-cf61c6fe1a`（21 題）
- **段考數學 A / 物理（已全部盲測完畢，僅物理剩 2 題）**：
  - 數學 A 重災卷：`term-112-1-2`（11 issue）、`term-114-1-2`（10 issue / 1 wrong）、`term-113-1-2`（7 issue / 2 wrong）、`term-113-2-3`（8 issue / 1 wrong）、`term-113-2-2`（6 issue / 2 wrong）、`term-112-2-3`（7 issue / 1 wrong）、`term-114-2-1`（5 issue / 1 wrong）、`term-112-2-1`（5 issue）。主要為矩陣上移、指數／根號扁平化、`termfix-*.png` 右側裁切。
  - 物理：`term-114-1-3`（7 issue）、`term-113-1-3`（5 issue / 2 wrong）、`term-113-1-1`（5 issue）、`term-112-2-1`（1 issue / 4 wrong，多選答案鍵疑慮）。
- **會考 (`cap`)**：`cap-110-english`（27 `ocr_error`）、`cap-109/105-social`（各 20 題 `option_merged` / OCR）、`cap-112-english`（20 題）、`cap-111-english`（17 題，13 題缺／爛圖）、`cap-105/110-chinese`（各 10 題）、`cap-111/113/114-math`（數學式損毀）。
- **機車筆試 (`motorcycle-official-bank`)**：9 `wrong` + 8 `issue_only`（5 題 `ambiguous_or_wrong_key`、3 題 `ocr_error`）。

---

## 三、尚未處理的項目（下次接續清單）

1. **APCS 實作題收尾與發布**：
   - 將 `scratch/apcs_generated/` 中純新增的 **70 題**併入 `data/private/apcs/test-overlays.json`。
   - 對 **84 題**（既有待測 14 + 新併入 70）執行 gVisor 沙盒驗證（`scripts/verify_apcs_tests.py`）。
   - 在 `apcs_versions` 將 `apcs-2025-範例-C-concept-26` 設為停用（`active=0`），正式發布 135 題至 `data/study.db`。
   - 重啟 `study-apcs-worker.service` 並實測佇列評測（含 `.py` 檔案上傳與惡意程式碼阻擋）。
2. **補完尚未盲測的 2,172 題**：
   - `cap | 自然`（410）、`cap | 社會`（320）、`term | 數學 B`（300）、`term | 化學`（237）、`cap | 數學`（198）、`term | 地科`（149）、`motorcycle | 機車筆試`（148）、`term | 國語文`（102）、`gsat | 數學 B`（100）、`term | 公民`（84）、`cap | 英語`（47）、`gsat | 自然`（38）、`term | APCS`（24）、`gsat | 數學 A`（13）、`term | 物理`（2）。
3. **審修並複測 1,519 題盲測問題**：
   - 先核對 `gsat-111..115-english` Q21–34 的 `missing_passage` 是否為匯出腳本漏帶 `passage_text`。
   - 對照原始 PDF 修復裁切錯誤的 `termfix-*.png`、數學式／化學式損毀（轉 KaTeX）、頁首頁尾雜訊、選項混入與錯配圖片；無法修復者下架為 `disputed`/`flagged`。
   - 原子套用至 `data/study.db`（通過之會考題更新 `question_audits` 為 `verified`），並對所有修補題重派全新子代理盲測複驗。
4. **CTF 收尾確認**：
   - 補做 `ctf-ops` 未回報的 `TestClient` Flag 端點驗證、清理殘留 Docker 孤兒容器，並確認 `csaw2025-web-gradebook`（`gradebook-admin_bot` / `libatomic1`）可穩定重啟運作。
5. **最終正式上線驗證**：
   - 全庫零缺陷稽核、`npm run build`（使 `src/Apcs.tsx` 上傳按鈕生效）、全量 `.venv/bin/python -m pytest -q`。
   - 按需重啟 `study.service` 與 `study-apcs-worker.service`。
   - 驗證 `https://nex11.me/study/api/health`=200、未登入 `/study/api/catalog`=401、`/study/`=200、hashed assets=200、APCS/CTF 實時 API 與瀏覽器 E2E。
