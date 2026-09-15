# 正式題庫資料庫驗證

不能用「Git 已更新」或「服務已重啟」代表題庫正確。正式驗證對象是 `data/study.db` 內 active 的 `question_versions.content`。

## 1. 重新取得來源

```sh
cd /path/to/nex11-study
git pull
cd /home/ubuntu/study-source
git pull
cd /path/to/nex11-study
```

## 2. 完整重建題庫

```sh
bash scripts/rebuild_questions.sh /home/ubuntu/study-source
```

流程依序執行：

1. `build_bank.py`
2. `extend_all_subjects.py`
3. `add_apcs.py`
4. `normalize_question_structure.py`：修復題型與跨題共用文章
5. `extract_question_text.py`：建立正式 `body` 純文字題幹
6. `review_crops.py`

只 `git pull` 或只 restart 不會重建 `data/catalog.json`。

## 3. 匯入 SQLite

正式 Study 啟動時會執行 `import_catalog()`，將完整題目 JSON 版本化寫入 `question_versions.content`。因此重建 catalog 後必須重啟：

```sh
sudo systemctl restart study
sudo systemctl status study --no-pager
```

`import_catalog()` 本身還有一道品質閘門：不符合題目結構檢查的 ready 題會改成 `disputed`，不會出現在新練習。

## 4. 直接檢查正式 SQLite

```sh
.venv/bin/python scripts/audit_question_db.py \
  --db data/study.db \
  --json data/QUESTION_DB_AUDIT.json \
  --markdown data/QUESTION_DB_AUDIT.md
```

成功標準：

```json
{
  "failed_ready_questions": 0,
  "passed": true
}
```

若 exit code 為 1 或 `passed` 為 false，不應宣稱題庫已完成。報告會列出 `source_id`、科目、年度、題號、問題原因與題幹預覽。

目前會攔截至少以下缺陷：

- 題幹為空、過短或只有題號／標點；
- 題幹混入參考答案、詳解或答案表；
- 類似 `16. (D)。此為……` 的答案／解析片段被誤當題目；
- 還停留在「請依原卷作答」或 `image_fallback`，沒有正式文字題幹；
- 明明有 A–E 選項卻被分類成 written；
- single/multiple 沒有合法 options；
- 自動判分題沒有可靠 correct；
- 題目引用甲文／上文但缺少共用閱讀文章。

## 5. 題目讀取路徑

正式作答的資料流是：

```text
source Markdown / PDF
        ↓ rebuild
 data/catalog.json
        ↓ app.import_catalog()
SQLite question_versions.content
        ↓ unpack() / public()
 /study/api/questions 或 session API
        ↓
React 作答頁
```

前端作答時不會直接讀原始 Markdown/PDF。圖片只透過 `/study/api/media/...` 作為圖表或必要視覺素材。

## 6. 無標準答案的選擇題

題型與「是否有答案」現在分開處理：

- `kind=single/multiple`：決定前端使用單選／多選 UI；
- `grading=auto`：有可靠 correct，可自動判分；
- `grading=record`：來源沒有可靠答案，仍可選擇並提交，但只保存作答，不自動判錯。

這避免「原試卷未附簡答」的選擇題被誤判成 textarea 非選題，也避免空 `correct` 造成每次提交都被判錯。
