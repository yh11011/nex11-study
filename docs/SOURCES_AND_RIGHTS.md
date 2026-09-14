# 匯入來源與存取判斷（2026-09-13）

## 學測
來源：https://www.ceec.edu.tw/xmfile?xsmsid=0J052424829869345634
111–115 學年度，35 份考科，135 個 PDF；不含另售解析書、研究試卷或坊間模擬題。
正式原卷（試題內容）整體公開；答題卷、答案、評分原則保守限定 owner_user_id=1。
每個檔案都有來源 URL、SHA256；私人檔案不可透過任意登入或管理员身分取得。

依智慧財產局解釋，依法令舉行的入學、月考等正式試題涉及著作權法第九條，不得為著作權標的；其中所引用作品單獨抽離後仍可能受保護；解答則可能有獨立著作權。因此本站以完整官方原卷呈現，不抽離文章／圖畫再利用。這是依主管機關公開說明採取的實作判斷，不以「非營利」作為通用授權。
- https://www.tipo.gov.tw/tw/copyright/692-15598.html
- https://www.tipo.gov.tw/tw/copyright/692-12164.html

## CTF
- https://github.com/osirislab/CSAW-CTF-2025-Quals-Public ：本次快照 20 題，根目錄未見授權檔，限定 YH。
- https://github.com/NYU-LLM-CTF/NYU_CTF_Bench ：依 development_dataset.json / test_dataset.json 匯入 257 題（不納入 removed）。根目錄 GPL-2.0，保留 LICENSE，暫不公開個別附件。

匯入報告：data/private/ctf-import-report.json。forensings.zip 在上游快照缺失，介面有標記。
每題记录 commit 固定來源連結。題幹 API 不回傳旗標雜湊／原始解答；解答揭露另記錄。
266 題有上游參考旗標可比對；這代表參考旗標存在，不代表所有服務都已成功重建。
