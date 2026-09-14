# Study 學習系統擴充計畫（2026-09-13）

範圍：段考九科（既有台中一中來源）、學測官方原卷、資訊 APCS / CTF。

1. 使用 SQLite online backup 保存正式作答資料，備份程式及 dist。
2. 新增 Study 本地 study_roles、library_progress 資料表；不改 auth、JWT 或舊題庫 schema。透過 auth 唯讀查詢確認 yh 的 sub=1，再登記 Study admin。私人資源另以 owner_user_id 判斷，不以任意登入或 admin 權限代替擁有者。
3. 來源存 data/private；匯入清單含上游 URL、commit / SHA256、授權判斷、附件與服務需求。不執行上游程式。學測先匯入 111–115 新課綱原卷與答案，保留完整 PDF。
4. CTF 提供搜尋、類型篩選、題幹、附件、flag 判分、解答按需揭露與私有筆記、五日路線。沙盒採額外核心隔離，無 Docker socket 網頁權限、無主機機密掛載；不能安全啟動的題明示尚未驗證。
5. 測試匿名/其他帳號/擁有者、附件路徑、flag 不洩漏、進度隔離與現有練習回歸；建置及部署 study，驗證公開 URL。

回復：停 Study，還原備份 app.py / src / dist；新增表可保留而舊版忽略。需要回復 DB 時先再次 online backup 再還原，不刪除之後作答紀錄。既有 Tunnel、DNS、其他服務不需變更。
