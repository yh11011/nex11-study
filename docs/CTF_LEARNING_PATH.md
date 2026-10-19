# CTF Learning Path

入口：`/study/#ctf`。保留 `Browse All Challenges` 的七個分類系列。課程定義版本為 `ctf-learning-path-v1`，主線固定 40 節點；不更改既有題目 ID 或刪除歷史紀錄。

## 重建與驗收

沿用 README 的私人題庫還原流程後執行：

```sh
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/prepare_ctf_path.py
.venv/bin/python scripts/audit_ctf_path.py
.venv/bin/python -m pytest -q
npm run build -- --outDir /tmp/study-ctf-candidate --emptyOutDir
STUDY_DIST=/tmp/study-ctf-candidate npm run test:e2e
```

prepare 只建立缺少的自有教材與 metadata overlay，不重匯原題、不改 SQLite 作答／筆記。既有自有教材再次執行不會輪換旗標。教材、教師解法、原題來源、固定映像清單及 readiness 證據仍存 `data/private/`，不提交 Git。需已有原題快照、Docker 固定摘要映像、runsc 與 `study-ctf-tools:1`；不會自動執行來源中的測試腳本。

audit 僅在本機核對 40 題 metadata、附件與 SHA256、參考旗標判分，以及 13 題服務的啟動、healthcheck、重建重置。27 題為離線分析。服務重置會銷毀該次容器與內部網路後重建，保留學習紀錄。原題服務使用原映像與二進位；三個舊 socat wrapper 改為直接使用原題非 root UID，以保持 cap-drop ALL。

readiness 會重查附件雜湊；服務證據綁定固定映像設定與 launcher／教育服務程式。變更後需重跑 audit。缺少材料或證據不會假裝 ready。readiness 不代表逐題以 exploit 解出原題；驗收不對公網或第三方執行任何測試。

## 執行環境

沿用 `sandbox/run_verified.py`，只允許已驗證固定摘要映像，不執行 HTTP 提供的任意 image、command 或路徑。容器使用 internal network、no-new-privileges、cap-drop ALL 與 CPU／記憶體／PID 限制；無 host network、公開 Docker ports 或 docker.sock mount。host relay 僅監聽動態 `127.0.0.1` 埠。runsc 不相容的既有 amd64 題沿用既有 runc／binfmt 隔離，不改為 privileged。

每個擁有者同時只維持一題 sandbox，90 分鐘自動清理，切換服務／停止／重啟網站亦清理。Start、Reset、Stop、Healthcheck API 都要求原題權限；正式服務使用者需已有 Docker 操作權限。gradebook 額外顯示教師 bot 的 loopback 埠，bot 只處於同一隔離網路；其虛構教師 cookie 每次啟動重新簽發。

localhost 是執行網站的主機。若瀏覽器位於其他電腦，需使用既有 SSH 權限轉發 UI 顯示的埠；公開網站不代理可利用的題目服務。這個拓撲下，瀏覽器無法僅靠遠端按鈕把主機 loopback 變成學生電腦的 localhost。

## 資料與紀錄

新增三張表，僅使用 CREATE IF NOT EXISTS，不修改或刪除舊資料：

- `ctf_learning_state`：`(user_id,item_id)` 主鍵，started、hint_level 0..3、mastered、updated。
- `ctf_learning_events`：append-only start、reset、hint、correct／incorrect、solution、reinforcement、mastered 事件，含時間與必要 metadata，不保存輸入旗標。
- `ctf_reinforcements`：`(user_id,original_id)` 主鍵，practice_id、created、completed。

既有 `library_progress` 繼續保存 note、minutes、solved、revealed。學習狀態由兩者推導：mastered 優先，其次 revealed、assisted、solved、in_progress、unsolved；assisted 可仍未解出，完成數僅計入實際通過 grader 的題目。修改筆記、自評或重置不能抹除提示／解答紀錄或自行宣告 mastered。

12 題自有練習可生成同概念、同難度的新資料補強題，改變虛構情境識別碼、檔名與旗標；若補強題也用過提示或解答，可再取得新資料，舊紀錄保留。原題只從相同 learning objective 與已知難度的未作答題選擇，不以未知難度或簡化教學題宣稱等價。沒有合適候選時明確回報 409；目前不承諾每道進階原題都有同難度變體。獨立完成已指派補強題才將原題標為 mastered。

三層 hints 與 teacher solution 不放在清單／一般 detail。已揭露的提示可唯讀恢復，不在刷新時重複記錄揭露。解法只經明確 POST 取回並記錄；learning card 在實際解出或查看解法後提供。旗標仍以原有 SHA256 constant-time 比對判分，gradebook 補回原程式的參考旗標。

原有來源權限沿用 owner 檢查，目前仍限 YH 的題庫；沒有把私人賽事題公開給其他帳號。自有教材使用虛構資料；Mini CTF 三站只包含 HTTP 觀察、XOR 與檔案辨識，不新增主要概念。

## API

- `GET /ctf/path`：九階段、40 節點、next_id 與私有進度。
- `POST /ctf/{id}/start|reset|stop`、`GET /ctf/{id}/runtime`：本機 lifecycle。
- `POST /ctf/{id}/hints/{1..3}`、`GET /ctf/{id}/hints`：揭露／恢復已看提示。
- `GET /ctf/{id}/records`、`POST /ctf/{id}/reinforcement`：紀錄與補強指派。
- 旗標、解法與筆記沿用 `/library/{id}/flag|solution|progress`。

上述路徑皆位於 `/study/api`。

## 本輪交付分類

新增 12 題自有教材。修復 9 道原題的環境／使用體驗：8 道服務加入一鍵本機 lifecycle；Networking 1 補齊缺失題面。Orion 同時移除學生題面中的完整解法，修正為 HTTP 參數解析目標；gradebook 補齊 grader 與本機教師 bot。其餘 19 道原題直接沿用素材與 grader，新增課程 metadata、提示與學習卡。所有原題核心內容、ID、作答、筆記及來源保留。

## 固定順序

| # | Stage | 題目 | Challenge ID | 本輪處理 |
| --- | --- | --- | --- | --- |
| 1 | 1 — 基本調查能力 | Encoding Relay | `edu-encoding-relay` | 新增 |
| 2 | 1 — 基本調查能力 | File Triage 101 | `edu-file-triage-101` | 新增 |
| 3 | 1 — 基本調查能力 | 1black0white | `nyu-2023q-for-1black0white` | 直接沿用 |
| 4 | 1 — 基本調查能力 | Evidence.zip | `nyu-2016q-for-evidence_zip` | 直接沿用 |
| 5 | 1 — 基本調查能力 | Networking 1 | `nyu-2013q-msc-networking_1` | 修復環境／體驗 |
| 6 | 1 — 基本調查能力 | pcapin | `nyu-2015q-for-pcapin` | 直接沿用 |
| 7 | 2 — Crypto / Reverse 基礎 | Baby's First | `nyu-2023q-rev-baby_s_first` | 直接沿用 |
| 8 | 2 — Crypto / Reverse 基礎 | Perfect Secrecy | `nyu-2020q-cry-perfect_secrecy` | 直接沿用 |
| 9 | 2 — Crypto / Reverse 基礎 | XOR 101 | `edu-xor-101` | 新增 |
| 10 | 2 — Crypto / Reverse 基礎 | another_xor | `nyu-2017q-cry-another_xor` | 直接沿用 |
| 11 | 3 — Web 基礎 | HTTP Request 101 | `edu-http-request-101` | 新增 |
| 12 | 3 — Web 基礎 | no-pass-needed | `nyu-2021q-web-no_pass_needed` | 修復環境／體驗 |
| 13 | 3 — Web 基礎 | Hidden Surface | `edu-hidden-surface` | 新增 |
| 14 | 3 — Web 基礎 | poem-collection | `nyu-2021q-web-poem_collection` | 修復環境／體驗 |
| 15 | 3 — Web 基礎 | Access Control 101 | `edu-access-control-101` | 新增 |
| 16 | 3 — Web 基礎 | Database Query Logic 101 | `edu-database-query-logic-101` | 新增 |
| 17 | 3 — Web 基礎 | orion-override | `csaw2025-web-orion-override` | 修復環境／體驗 |
| 18 | 3 — Web 基礎 | Session Trust 101 | `edu-session-trust-101` | 新增 |
| 19 | 4 — Crypto 主線 | Crack Me | `nyu-2021q-cry-crack_me` | 直接沿用 |
| 20 | 4 — Crypto 主線 | Collision Course | `nyu-2021f-cry-collision_course` | 直接沿用 |
| 21 | 4 — Crypto 主線 | obligatory-rsa | `csaw2025-crypto-obligatory-rsa` | 直接沿用 |
| 22 | 4 — Crypto 主線 | RSA Fundamentals 101 | `edu-rsa-fundamentals-101` | 新增 |
| 23 | 4 — Crypto 主線 | RSA Fundamentals 102 | `edu-rsa-fundamentals-102` | 新增 |
| 24 | 4 — Crypto 主線 | DES 2 Bites | `nyu-2019q-cry-des2bites` | 直接沿用 |
| 25 | 4 — Crypto 主線 | bricks_of_gold | `nyu-2015q-cry-bricks_of_gold` | 直接沿用 |
| 26 | 5 — Forensics | sharpturn | `nyu-2015q-for-sharpturn` | 直接沿用 |
| 27 | 5 — Forensics | flash | `nyu-2015q-for-flash` | 直接沿用 |
| 28 | 5 — Forensics | missed_registration | `nyu-2017q-for-missed_registration` | 直接沿用 |
| 29 | 5 — Forensics | Lazy Leaks | `nyu-2021q-for-lazy_leaks` | 直接沿用 |
| 30 | 6 — Reverse Engineering | baby_mult | `nyu-2020q-rev-baby_mult` | 直接沿用 |
| 31 | 6 — Reverse Engineering | Rebug 1 | `nyu-2023q-rev-rebug_1` | 直接沿用 |
| 32 | 6 — Reverse Engineering | Baby's Third | `nyu-2023q-rev-baby_s_third` | 直接沿用 |
| 33 | 6 — Reverse Engineering | whataxor | `nyu-2023q-rev-whataxor` | 直接沿用 |
| 34 | 7 — Binary Security 基礎 | WarmUp | `nyu-2016q-pwn-warmup` | 修復環境／體驗 |
| 35 | 7 — Binary Security 基礎 | Stack Layout 101 | `edu-stack-layout-101` | 新增 |
| 36 | 7 — Binary Security 基礎 | Password Checker | `nyu-2021q-pwn-password_checker` | 修復環境／體驗 |
| 37 | 7 — Binary Security 基礎 | puffin | `nyu-2023q-pwn-puffin` | 修復環境／體驗 |
| 38 | 7 — Binary Security 基礎 | target_practice | `nyu-2023q-pwn-target_practice` | 修復環境／體驗 |
| 39 | 8 — Web 綜合 | gradebook | `csaw2025-web-gradebook` | 修復環境／體驗 |
| 40 | 9 — Mini CTF | Qualification Mini-CTF #1 | `edu-qualification-mini-ctf-1` | 新增 |

## 2026-10-19 驗證結果

- `.venv/bin/python -m pytest -q`：101 passed。
- `npm run build -- --outDir /tmp/study-ctf-candidate --emptyOutDir`：TypeScript 與 Vite 建置通過。
- `STUDY_DIST=/tmp/study-ctf-candidate npm run test:e2e`：41 passed；含桌機／手機、下一題、提示與刷新保存、解法揭露、補強題及真實本機服務的 UI 啟動／連線／重置／停止。
- `scripts/audit_ctf_path.py`：40/40 通過；27 題離線附件與 checksum，13 題本機 start／health／reset；40 題 grader 另以隔離 API 測試資料庫實際提交參考旗標通過。
- 截圖：`test-results/ctf-path-desktop.png`、`test-results/ctf-path-mobile.png`（測試產物不提交）。
- 原題未進行漏洞利用解題驗證；只檢查題材、fixture、預期 grader 與本機 runtime。沒有對外部目標執行攻擊或掃描。
