# 上線驗證（2026-09-13）

- 14 API tests passed；7 Playwright tests passed；TypeScript / Vite production build passed。
- 真實 HTTPS 首頁、深層路徑、health、公開學測清單與 hashed JS 皆 200；原有私人 catalog 未登入 401。
- 正式 Study `/me` 確認 user_id=1 角色 admin；其他帳號讀 Vault 為 403，CTF 私人清單為空。
- GitHub 連線讀到 `yh11011/obsidian-vault/main/10-Notes`，新增「Study 網頁筆記使用說明.md」並讀回驗證。commit：3ff531d0667ecc262bfb9dfe1d202178f5097670。未修改原有筆記。
- 正式手機寬度 390px 筆記頁可讀取，無 pageerror、無水平溢出；畫面已目視檢查。
- 學測 35 份考科／135 PDF，下載錯誤 0。
- CTF 277 題、331 個存在的參賽附件；266 題具上游旗標。1 個上游遺失附件有標記。
- gVisor runtime hello-world 成功；smolder-alexandria HTTP 200、oracle-down 歡迎訊息成功。兩者 uid=65534、network=none、readonly root、cap drop ALL、512 MB／64 PIDs；嘗試外網 TCP 失敗，容器內無主機 auth 檔案。
- 沙盒測試 3 分鐘到期後容器已自動刪除；正式模式預設 90 分鐘，由 SSH 命令按需啟動。
- Study systemd active / enabled；不變更 Nginx、DNS 或 Tunnel。

已知範圍：學測是整卷 PDF＋筆記自評，尚未逐小題結構化；只有兩個 CTF 服務通過環境驗證，其他服務／x86 動態執行／kernel VM 不宣稱已可運行。Markdown 支援一般 Markdown 編輯預覽與 GitHub 同步，不等同完整 Obsidian 外掛環境。Vite 有單一 bundle 超過 500 KB 的非阻擋警告；API 測試有相依套件 deprecated alias 警告。
