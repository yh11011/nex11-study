# 機車筆試

入口 `/study/#motorcycle`。沿用既有 session、草稿、交卷、作答及圖片 API；不新增外部 AI 服務。

## 流程與判斷

`GET /study/api/motorcycle/progress` 僅傳回本人進度；未交卷不回傳弱點解說。
`POST /study/api/motorcycle/sessions` 接受 `stage`（diagnostic / adaptive / reinforcement）及後兩者必填的 `source_diagnostic`。

第一份固定 50 題，主題輪流取題、主題內輪流取觀念，診斷避免相似題群重複。交卷後以錯題、未答及不確定／猜的答案辨識弱點；未答計入總題數分母。每人保留一份診斷及一份第二卷，重送回傳原 session。第二份原則 30 題弱點、20 題跨主題；第一份 ≥90 分且不確定 ≤5 題，改為全面覆蓋驗收。弱點不足以未見原題補齊，記錄實際配額。所有後續卷排除該帳號此前機車卷使用過的原題。

第二份達到 ≥90 分、不確定 ≤5 題，且有指定弱點時其正確率 ≥80%，才達本站練習目標。這不是官方抽題比例或通過機率。可再做 10 題補強；未交卷時重送回傳同一份，已完成才建立下一份。新題不足拒絕建卷，改引導官方練習。

機車卷禁止逐題提交取得答案，必須整份交卷。影片透過官方 `https://hpt.thb.gov.tw/` 練習，本站不宣稱驗收影片。

## 私人題庫匯入與重建

原始 PDF、候選題庫、來源／圖檔雜湊及審核產物位於 `data/private/motorcycle/`，不提交。圖檔位於既有 `data/rendered/`，透過登入圖片 API 存取。

```bash
.venv/bin/python -m scripts.import_motorcycle --pdf data/private/motorcycle/1150218.pdf --output data/private/motorcycle/bank.json --rendered data/rendered
.venv/bin/python -m scripts.import_motorcycle --merge-bank data/private/motorcycle/bank.json --catalog data/catalog.json --output data/private/motorcycle/catalog.candidate.json
```

匯入按 PDF 表格欄位讀取題號、答案、跨頁題幹及選項，另以答案欄文字座標交叉核對全部答案。圖片只裁切題目欄內原圖，保存頁碼、範圍及雜湊；附圖題無文字題幹時加上中性的作答提示。結構、題號連續性、選項及圖片缺件均阻擋匯入。解說為本站整理，與官方答案來源區分。

2026-10-25 取得的官方 115.1 PDF 實際含 806 題、148 圖，下載頁標題仍寫 804 題；以檔案內容及雜湊為準，不截掉最後兩題。

發布命令：`.venv/bin/python -m scripts.publish_motorcycle --candidate data/private/motorcycle/catalog.candidate.json`。此命令核對只變更機車題，並沿用停止／啟動服務與可恢復發布流程。

發布前使用候選 catalog 與隔離 DB 完成驗證，再以既有 `publish_files` 及 `import_catalog_into` 交易發布合併題庫。禁止將只有機車題的 bank 直接匯入正式 DB（會使其他題庫失效）。保留完整舊題與作答版本；先備份 DB，恢復時只恢復題庫 metadata 並重匯，不覆寫最新使用者紀錄。

段考重建會從當時 catalog 保存機車題與已驗證圖片至候選，於素材稽核前合併，避免被段考重建移除。

## 驗證

`tests/test_motorcycle.py` 驗證選題、帳號隔離、重試、猜對、未答、題源不足、重建保留及圖片完整性。
`tests/browser/motorcycle.spec.ts` 使用隔離測試服務，驗證兩份完整作答、續做、弱點檢討、手機畫面及圖片。測試 catalog 必須包含機車題；發布前以 `STUDY_CATALOG` 指向合併候選。
