# 提交訊息風格規範

> 本檔記錄使用者偏好的 commit message 風格，供所有工作階段參考。

## 規則

- **程式碼相關名詞保留英文**：如 `update_sku`、`db.delete()`、`ORM`、`relationship`、`clear()`、`is_active`、`repo.flush`、`mock`、`SQL`、`delete-orphan cascade` 等。
- **技術用語可用英文**：如 `commit`、`migration`、`endpoint`、`middleware`、`repository`、`service`、`schema`、`validation`、`exception`、`handler` 等，若中文翻譯反而生硬或造成混淆，直接用英文。
- **形容詞與動詞用繁體中文**：如「同步」、「移除」、「改用」、「保持」、「調整」等。
- **標題行**：`fix: 同步 update_sku 的 ORM 狀態並清理 catalog`（type 用英文，摘要用中文）。
- **內文條列**：用 `-` 開頭，描述具體改了什麼，程式碼名詞保留英文。

## 範例

```
fix: 同步 update_sku 的 ORM 狀態並清理 catalog

- update_sku：改用 relationship clear() 取代 db.delete()，保持 ORM 狀態同步（delete-orphan cascade）
- list_categories：移除冗餘的 is_active Python 層過濾（SQL 已過濾）
- test_catalog_service：移除無效的 repo.flush mock；配合 clear() 刪除方式與 SQL 層 is_active 過濾調整測試
```