# 作答條件稽核與登入修正

- nex11 帳密仍送既有 auth /login，未新增獨立帳號資料库或變更 JWT。
- 全部題庫入口要求登入；前端 `/access` 判斷學測能否顯示。學測若標 owner，非 owner 導覽、列表、題目及附件都不可取得；現有正式完整原卷仍保留給一般 nex 帳號，受限答案只給 YH。
- 手機頂列顯示帳號與切換入口；切換時清除上一帳號 state，筆記元件依 user ID 重新掛載。
- obligatory-rsa：官方 README 把 ct1/ct2 誤名為 d1/d2，已核對修正，提供 JSON、文字參數與題幹附件；由兩組密文獨立還原、重新加密及 backend 判分測試通過。沒有把明文答案放進下載檔。
- 7 題 CSAW 的 infra handout 已補上，僅允許參賽 binary / libc / loader，未提供服務端 flag.txt 或禁止提供的 main.c。
- Forensings 缺失 ZIP 已從主辦方原始 Drive 連結回復；SHA256 d7754455afabf7d9778022a4f963e1e0ba81f9a003323458a52e33eb33268d89，436127134 bytes。ZIP 內為約 2 GB raw disk image，未解壓或執行。
- 恢復兩題教學 welcome 題在原始題幹中刻意提供的旗標，避免過度過濾導致無法作答。
- 重分類漏判的 Web/有 internal_port 服務題。277 題中 96 題資料備齊、2 題需啟動已驗證沙盒、179 題尚未可作答。完整逐題原因在私有 `data/private/ctf-readiness-report.json`。
- 預設清單只列資料備齊題；其他題目可查看阻擋原因，blocked 題目的後端旗標提交也回 409。資料備齊是題幹／附件存在性、大小、SHA256、環境需求檢查，不代表每一道都已解出；仍不能保證全 277 題皆可解。
- 19 API tests、9 Playwright tests 通過；候選 build 測試後才發布。正式 HTTPS 已驗證 RSA 下載、非 owner 拒絕、登入需求與 YH admin。未在真實 YH 帳號中寫入測試作答。
