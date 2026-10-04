# Study MCP

連接頁：https://nex11.me/study/#mcp

遠端端點：`https://nex11.me/study/mcp`，Streamable HTTP、無狀態 JSON 回應。網站沿用現有 nex11 登入；MCP 使用獨立 OAuth 權杖，不接受網站 JWT 或鬧鐘權杖。

## 連接

在 ChatGPT 開發者模式新增自訂 MCP 連接，填入端點並使用 OAuth。以 nex11 帳號完成授權；帳號／工作區須允許自訂 MCP。依目前 ChatGPT 連接設定頁提供的 callback 註冊，Auth 已支援 DCR、PKCE S256、refresh 與 revoke。

- `study:read`：讀取帳號有權限的題庫、答案、教材、CTF、筆記與學習紀錄。
- `study:summary:write`：新增學習摘要。
- `study:notes:write`：完整筆記管理及套用遷移。舊連接需重新 OAuth 授權，既有權杖不會自動取得寫入權限。

教學方式及儲存時機由 AI 決定。可以說：「查閱我的資料，陪我理解 RSA，最後儲存討論摘要。」沒有站內模型 API、教學排程或整段聊天儲存。

## 工具

| 工具 | 用途 |
| --- | --- |
| `list_catalog` | 科目、概念、授權教材分類與數量 |
| `search` | 題目文字、教材／CTF 描述、筆記全文、摘要搜尋；分頁最多 50 筆 |
| `read_content` | 題目與答案、教材／CTF 詳細內容及現有解答、筆記或摘要；長文字分段 |
| `read_attachment` | 授權附件的中繼資料與 base64 分段，最多 64 KiB；不解壓或執行 |
| `read_pdf_page` | 指定 PDF 頁面文字與頁碼；無文字時提示改讀圖片 |
| `read_image` | 題目／答案圖片、圖片附件或 PDF 頁面，以 MCP image 回傳 |
| `read_learning_records` | 作答、練習、草稿、教材進度、摘要及分析；限目前使用者 |
| `save_learning_summary` | 新增摘要與來源引用；同一冪等鍵重試不重複，不同內容回報衝突 |

| `list_notes` | 全文搜尋、分類／標籤、未分類／孤立／失效連結及垃圾桶；分頁與版本資訊 |
| `read_note` | 依固定 ID／完整路徑讀取完整 Markdown 分段，包括垃圾桶 |
| `inspect_note_relations` | 關係圖邊、反向連結及未解析連結；分頁 |
| `write_note` | 新增或更新完整 Markdown；更新必須提供目前 SHA；可編輯標籤與連結 |
| `set_note_categories` | 保留其他內容並更新分類；提供目前 SHA |
| `manage_note` | 搬移／改名、移至垃圾桶、恢復；提供目前 Git head |
| `preview_note_migration` | 產生固定 ID／連結遷移預覽；用 token 讀取同份預覽後續分頁 |
| `read_note_migration_diff` | 分段查看遷移前後內容 |
| `apply_note_migration` | 非同步套用已檢查的預覽；回傳 job |
| `get_note_migration_status` | 查詢 job，確認最終提交或失敗原因 |

筆記工具與網站使用同一個 Vault 服務、擁有者限制及原子 Git 提交。先完整讀取 Markdown，再保留 `study_id` 與其他 frontmatter 修改；新增連結使用 `[[id:UUID|標題]]`。沒有 ID 的目標可先更新原文取得 ID，或預覽並套用遷移。版本衝突須重新讀取確認；不要盲目重試寫入。寫入工具標記可能修改內容且非冪等，必須以提交回條判斷成功。刪除保留垃圾桶，沒有永久刪除工具。遷移須先檢查預覽，再套用並輪詢工作狀態；服務中斷時先核對 Git 提交。

圖片最多 1600 像素；PDF 頁碼從 1 起，附件索引從 0 起。來源答案和 AI 推論應分別說明。爭議答案、缺少附件、掃描頁及未就緒 CTF 保留明確狀態。筆記可用 `read_note` 依完整路徑或固定 ID 分段讀取；`list_notes` 支援全文、資料夾、標籤、分類與整理問題篩選。

MCP 讀取解答不要求先提交，也不寫入揭露／作答紀錄。現有網站 API 的答題限制維持不變。MCP 不提供旗標提交、任意網址讀取、任意路徑讀取或沙盒操作。

## 授權與部署

Protected resource metadata：`https://nex11.me/.well-known/oauth-protected-resource/study/mcp`，指向 `https://login.nex11.me`。亦可從 `/study/.well-known/oauth-protected-resource` 取得同一內容。

Study 每次 MCP 請求透過 `AUTH_SERVICE_URL` 的 loopback `/oauth/introspect-study` 驗證權杖。服務證明使用既有共享 JWT 環境金鑰簽署、30 秒有效且綁定待驗權杖雜湊；不保存新密鑰或直接讀取 Auth 資料庫。Study resource 與 scope 在授權、更新及驗證時均隔離，Study 不需要 NexAlarm Premium。

新增 `learning_summaries` 資料表與索引，不改動既有作答、筆記或進度。摘要屬私人執行資料，不提交 Git。網站唯讀列表為 `GET /study/api/learning-summaries?offset=0&limit=20`。

安裝 requirements 後建置前端，依既有 systemd 流程部署 Study 與 Auth。Nginx 必須加入 `deploy/nginx-location.conf` 的 discovery location；完整模板亦已同步。標準 MCP URL 不需要 redirect；所有 MCP 與 metadata 回應禁止快取。

回復程式版本時保留摘要資料表及私人資料即可；既有程式不使用該表。兩個服務須搭配發布，先更新 Auth，再更新 Study。

## 驗證

- `.venv/bin/python -m pytest -q`：僅收集 `tests/`。
- `npm run build`、`npm run test:e2e`：測試服務使用隔離 SQLite、登入與 GitHub mock。
- Auth：隔離 OAuth 測試覆蓋 PKCE、resource／scope 隔離、非 Premium Study 授權、introspection、refresh 及 revoke。
- MCP Inspector 使用 Streamable HTTP 檢查初始化與 tools；最後在實際 ChatGPT 帳號完成連接與讀取。自動測試不登入真實 ChatGPT、不新增正式帳號或寫入正式 Vault。
