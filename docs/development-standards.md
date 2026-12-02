# 開發規範：認證、快取與異常處理

本文件承接 `AGENTS.md` 所指向的開發規範，說明 auth 流程、快取規則與 Redis 失敗降級行為。修改相關程式前請先理解本文件。

## 認證與授權（`auth` / `users`，現行）

- **Access token**：JWT（HS256），claims 含 `sub`（user id）、`type=access`、`scopes`、`iat`、`exp`、`jti`；預設 30 分鐘（`ACCESS_TOKEN_EXPIRE_MINUTES`）。
- **Refresh token**：opaque 隨機字串（`secrets.token_urlsafe`），DB 只存 SHA-256 hash；預設 7 天（`REFRESH_TOKEN_EXPIRE_DAYS`）。
- **登入**：`POST /api/v1/auth/login` 驗證 Argon2 密碼；帳號不存在與密碼錯誤回相同 401 訊息（以 dummy hash 降低 timing 差異）。
- **刷新**：`POST /api/v1/auth/refresh` 以 `SELECT ... FOR UPDATE` 鎖定 refresh token，成功後撤銷舊 token 並簽發新 pair（rotation）。
- **重放偵測**：已撤銷的 refresh token 再次出現時，撤銷該使用者所有有效 refresh token 並回 401。
- **登出**：`POST /api/v1/auth/logout` 撤銷指定 refresh token（idempotent，回 204）；access token 為 stateless，仍會在到期前有效。
- **身分與授權**：會員存在 `users`，註冊固定建立會員；管理員存在獨立 `admins` 表，需用受控命令建立。會員 access token 為 `type=access`，管理員登入 `/api/v1/admin/auth/login` 簽發 `type=admin_access`。所有後台路由使用 `require_admin_scopes`，先驗證管理員 token 類型再檢查 scope。管理員 scope 固定為 `catalog:write`、`inventory:read`、`inventory:write`；`items` 僅為未掛載的示範模組。
- **密碼政策**：最短 `PASSWORD_MIN_LENGTH`（預設 8）、最長 128；email 以小寫儲存與查詢。
- **使用者狀態**：`is_active=false` 無法登入或刷新；`/auth/me` 會回 403。
- **端點**：`POST /api/v1/auth/register`、`POST /api/v1/auth/login`、`POST /api/v1/auth/refresh`、`POST /api/v1/auth/logout`、`GET /api/v1/auth/me`。
- **模組分工**：`users` 負責使用者資料（`register_user`、`get_profile`、`normalize_email`）與 `register`、`me` 端點；`auth` 負責 `login`、`refresh`、`logout` 與 token 簽發。兩者對外路徑皆為 `/api/v1/auth/...`。
- 尚未實作：email 驗證、密碼重設、登入速率限制/帳號鎖定、access token 撤銷（jti 黑名單或 token version）、refresh token 過期清理。

## Catalog（`catalog` 領域，現行參考實作）

> Catalog（`app/modules/catalog/`）是目前專案中最完整的領域模組範例，新增模組時可參考。

- **資料表**：`categories`（多階層分類樹，self-reference）、`products`、`attributes`（規格定義）、`attribute_values`、`skus`、`sku_attribute_values`（SKU ↔ 規格值，複合 PK）。
- **規格屬性模型**：使用 EAV 結構（`attributes` + `attribute_values` + `sku_attribute_values`），支援任意維度（顏色/尺寸/材質），避免為每種規格加固定欄位。
- **端點前綴**：前台讀取為 `/api/v1/catalog`，後台異動為 `/api/v1/admin/catalog`：
  - 分類：前台 `GET /categories`；後台 `POST /categories`、`PATCH/DELETE /categories/{id}`（回傳樹狀含 `children`）
  - 規格：前台 `GET /attributes`、`GET /attributes/{id}/values`；後台 `POST /attributes`、`POST /attributes/{id}/values`
  - 商品：前台 `GET /products`、`GET /products/{id}`（詳情含其 `skus`）；後台 `POST /products`、`PATCH/DELETE /products/{id}`
  - SKU：前台 `GET /products/{product_id}/skus`、`GET /skus/{sku_id}`；後台 `POST /products/{product_id}/skus`、`PATCH/DELETE /skus/{sku_id}`
- **分層示範**：
  - repository 使用 `selectinload` 預先載入 `product → skus → sku_attribute_values → attribute_value`（避免 N+1）。
  - service：寫入以 `UnitOfWork` 包住 `flush`，複合關聯（SKU ↔ 規格值）在同一交易內建立。
  - 更新關聯（如 PATCH SKU 的 `attribute_value_ids`）後須 `db.refresh(model, ["sku_attribute_values"])` 同步 ORM relationship 狀態。
- **`models.py` vs `migrations/versions/`**：修改 ORM 模型後必須同步建立新 migration；ORM 不會自動修改 DB。
- **快取**：採單一全域版本 key `catalog:version`（空版本視為 `0`），資料 key 為 `catalog:{name}:{version}`、TTL 60 秒。
  - 已快取：分類樹（`categories`）、規格屬性列表（`attributes`）、商品列表（`products:{limit}:{offset}`）、商品詳情（`product:{id}`）。其餘讀取（屬性值、SKU）直接查 DB。
  - 任何 catalog 寫入在 DB `commit` 成功後 `INCR catalog:version`，使所有 catalog 快取一次失效（商品詳情含 SKU、分類影響商品，採粗粒度以避免依賴遺漏）。
  - service 的 `redis` 參數為選填（`Redis | None = None`）；未提供或 Redis 不可用時降級直查 DB，不快取「不存在」結果。

## 庫存管理（`inventory` 領域，現行）

- 單一庫存池以 `skus.stock` 保存目前數量；建立 SKU 時庫存為 0，後續只可透過 inventory 異動 API 調整。
- 每次調整新增一筆 `inventory_adjustments` 不可變異動紀錄，保存調整量、調整前後數量、原因、操作者與時間；migration 會為既有非零 SKU 建立期初紀錄。
- 新的調整紀錄以 `adjusted_by_admin_id` 關聯管理員。既有 `adjusted_by_id`（會員 FK）欄位保留，以免升級時遺失舊紀錄歸屬；新後台調整不再寫入該欄位。
- 透過 `SELECT ... FOR UPDATE` 鎖 SKU，並在同一個 `UnitOfWork` 交易內更新庫存與新增紀錄。禁止調整後庫存小於 0 或超過 PostgreSQL Integer 上限。
- 讀取端點需 `inventory:read`；調整端點需 `inventory:write`。現行 admin 角色具備這兩個 scope，user 不具備。
- 異動成功 commit 後推進 `catalog:version`，避免商品詳情快取回傳舊庫存；Redis 不可用時仍以 DB 為準。
- API（皆為後台）：`GET /api/v1/admin/inventory/skus/{sku_id}` 查詢目前庫存、`GET /api/v1/admin/inventory/skus/{sku_id}/adjustments` 查分頁異動紀錄、`POST /api/v1/admin/inventory/skus/{sku_id}/adjustments` 建立異動。

## 快取規則（`items` 示範實作）

> 以下為 `items` 範例目前採用的作法，供參考；未來功能可依需求採用不同的快取鍵設計與失效策略。

- 資料 key TTL 60 秒；版本 key 不設過期，空版本視為 `0`。
  - 列表：`items:list:version` → `items:list:{version}:{limit}:{offset}`
  - 單筆：`items:{id}:version` → `items:{id}:{version}`
- 讀取：先查版本與快取，命中則回傳；未命中查 DB 後寫入快取；Redis 不可用時降級查 DB。
- 寫入：DB `commit` 成功後以 `INCR` 推進版本使舊快取失效。
  - `create`：推進列表版本
  - `update` / `delete`：同時推進列表與該 id 版本
- 不主動刪除舊資料 key，不快取「不存在」結果；`INCR` 失敗時舊版本資料最多可能再被讀取約 60 秒（依 TTL）。
- 變更快取策略時，需同步檢視對應的 service 與相關測試（目前示範為 `app/modules/items/service.py`）。

## 快取失效與 Redis 異常降級（通用原則）
- Redis 不可用時，service 一律降級直查 DB，不因 Redis 故障造成 5xx。
- 寫入交易依賴 DB commit 的成功結果後，才以 `INCR` 推進快取版本。
- 快取 helper（如 `cache_get` / `cache_setex`）應內建異常攔截與 warning log，呼叫端不假設 Redis 必定可用。

## 變更時的檢查清單
- **新增或異動資料表／ORM model／migration 時（必要條件）**：必須同步更新 `docs/erd.md`（含 Mermaid 圖、實體說明與關聯摘要）。
- 修改 model/schema 時：同步調整 migration、`docs/erd.md`、service、route、測試與 API 文件影響。
- 修改快取或交易流程時：確認 commit 與版本失效順序、Redis 異常降級行為仍合理。
- 修改 auth/token 流程時：同步檢查 refresh rotation、replay detection、logout、access/refresh TTL，以及 access token 是否仍為 stateless 的預期行為。
- 修改 `users` schema 時：`UserRead` 不可暴露 `hashed_password`；同步檢查登入、refresh、`/auth/me` 與測試。
- 新增模組時：遵循既有分層與命名風格，避免將 HTTP/交易職責混入錯誤層級。
- 修改 `.env.example` 或設定讀取邏輯時：確認本機開發與環境專案（Compose 網路服務名稱）的 host 設定是否受影響。

## 新模組模板（檢查清單）
新增 `app/modules/<domain>/` 時，確認以下五個檔案皆存在且職責正確：
- `router.py`：端點都有 `summary`；不拋出 `HTTPException`；service 回傳 `None`/`False` 時拋 `NotFoundError`。
- `schemas.py`：`*Read` 模型不暴露 `hashed_password`。
- `repository.py`：資料存取僅限此層，避免 service 直接寫 SQL。
- `service.py`：寫入以 `UnitOfWork` 包住，成功後推進對應快取版本。
- `models.py`：對應 migration 已建立（`migrations/versions/`），且 `docs/erd.md` 已同步更新。
