# Study — 專案工作守則

開工先讀同目錄的 `PROJECT_MAP.md`，依功能入口定位；共同合作方式、獨立判斷及交付規則由 `~/.codex/AGENTS.md` 管理。此檔只補充本專案規則。

## 特殊規則

- 正式工作副本是 /home/ubuntu/nex11/study；/home/ubuntu/nex11-study 是同一遠端的另一 checkout，不從副本覆寫正式資料。
- 題目來源與 private 資料不提交；題庫重建保留作答、筆記、進度與來源資訊。
- pytest 僅收集 tests/；不可執行下載題庫中的任意測試或腳本。CTF 執行需沿用隔離 sandbox。
- 共享 auth 的環境設定，不複製 JWT 密鑰進 Git。

## 驗證與交付

`.venv/bin/python -m pytest -q`、`npm run build`；前端互動用 `npm run test:e2e`，先核對 playwright.config.ts 的測試資料與服務。

正式入口 https://nex11.me/study/，study.service 工作目錄 /home/ubuntu/nex11/study，loopback 8160。建置已驗證前端後按需重啟 study.service；檢查 /study/api/health、未登入 catalog=401、SPA 與 hashed assets=200。
