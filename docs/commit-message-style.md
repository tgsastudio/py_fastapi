# 提交訊息風格規範

> 本檔記錄使用者偏好的 commit message 風格，供所有工作階段參考。

## 規則

- **程式碼相關名詞保留英文**：如 `update_sku`、`db.delete()`、`ORM`、`relationship`、`clear()`、`is_active`、`repo.flush`、`mock`、`SQL`、`delete-orphan cascade` 等。
- **技術用語可用英文**：如 `commit`、`migration`、`endpoint`、`middleware`、`repository`、`service`、`schema`、`validation`、`exception`、`handler` 等，若中文翻譯反而生硬或造成混淆，直接用英文。
- **形容詞與動詞用繁體中文**：如「同步」、「移除」、「改用」、「保持」、「調整」等。
- **標題行**：`fix: 同步 update_sku 的 ORM 狀態並清理 catalog`（type 用英文，摘要用中文）。
- **標題行要能完整描述這個 commit**：如果一行就能講清楚，就不用內文。例如「單檔修正」「typo」「format」，不要硬湊內文。
- **內文條列（`-`）只用於有多項重點時**：一個 commit 只改了一件事就一行，不需要補 `-` 說明具體改了什麼；多項重點才用 `-` 分開條列。
- **不要為了規範而規範**：不要補 `ref:` `refs:` 前綴，也不要補 issue 編號，除非專案真的有這個慣例。

## 範例

### 簡短的事（一行搞定）

```
docs: 新增 ERD 與精簡 commit message 規範
```
```
style: 修正 ruff format 造成的格式差異
```

### 多項重點才用內文

```
feat: 拆分 postgres 連線帳號為 app 與 migration

- .env.example：改用佔位名稱，移除實際使用帳號
- config.py：新增 migration_database_url 與 alembic_database_url
- migrations/env.py：migration 連線改為 alembic_database_url
```