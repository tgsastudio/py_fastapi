# 架構與分層職責

本文件承接 `AGENTS.md` 所指向的專案架構說明，說明各層職責、橫切層與生命週期。修改程式前請先理解本文件。

## API 與架構慣例（Phase A–D）
- **模組化單體**：每個領域放 `app/modules/<domain>/`（router/schemas/models/repository/service），由 `app/api/v1/router.py` 聚合。前台 API 使用 `/api/v1/...`；後台管理 API 使用 `/api/v1/admin/...`。新增版本時建立 `app/api/v2/` 並在 `create_app()` 註冊。
- **依賴注入**：使用 `Annotated`（`SessionDep`、`RedisDep`、`CurrentUserDep`），避免把 `Depends(...)` 放在參數預設值。
- **資料存取**：service 透過 `repository`（`app/db/repository.py`）操作 DB；寫入以 `UnitOfWork`（`app/db/uow.py`）包住交易，成功才 commit、例外則 rollback。
- **分頁**：列表端點使用 `PageParamsDep` 與 `Page[T]`（`app/core/pagination.py`），回應含 `items/total/limit/offset`。
- **錯誤處理**：route 拋出 `AppError` 子類（如 `NotFoundError`）；`app/api/errors.py` 轉成 `{"error": {"code", "message", "details"}}`。`IntegrityError` → 409（唯一約束違規可分流為 400）、未處理例外 → 500，驗證錯誤 → 422。
- **橫切層**：`RequestContextMiddleware` 產生 `X-Request-ID` 並記錄 access log。
- **安全**：`app/core/security.py` 提供 Argon2 密碼雜湊、JWT access token、refresh token 產生/hash；`get_current_user` / `CurrentUserDep` / `require_scopes` 可套用到需要驗證的端點。
- **健康檢查**：`/health`（相容別名）、`/health/live`（存活）、`/health/ready`（DB/Redis，失敗回 503）。

## 生命週期與依賴
- `settings` 與 async engine 在 import 時建立；非 local 環境若仍用預設 JWT secret 會拒絕啟動。
- Redis client 於 lifespan 建立並存於 `app.state.redis`；啟動時需 `ping` 成功才會開始服務。
- 每個請求建立一個 `AsyncSession`（`get_db` 只 yield session，不負責 commit），`expire_on_commit=False`；Redis 為共用 client。
- `settings` 包含 `APP_NAME`、`APP_ENV`、`DEBUG`、`LOG_LEVEL`、`CORS_ORIGINS`、`DATABASE_URL`、`REDIS_URL`、`JWT_SECRET_KEY`、`JWT_ALGORITHM`、`ACCESS_TOKEN_EXPIRE_MINUTES`、`REFRESH_TOKEN_EXPIRE_DAYS`、`PASSWORD_MIN_LENGTH`（未設定時使用預設值，`.env` 其他鍵忽略）。

## 請求邊界與分層
- **Route**：負責請求/回應驗證、依賴注入；service 回傳 `None`/`False` 時拋出 `NotFoundError`，由例外處理器轉為統一 404 格式；不處理資料庫交易細節。
- **Service**：負責業務邏輯；透過 repository 存取 DB，寫入用 `UnitOfWork` 管理交易（成功 commit、例外 rollback），不拋出 `HTTPException`。
- **DB/Model**：PostgreSQL 為唯一事實來源；Redis 僅作讀取快取。

## 前台與後台 API 邊界
- 同一個 FastAPI 應用與領域服務內分路由，不另拆服務；前後台各自套用授權與對外契約。
- 前台商品瀏覽路徑為 `/api/v1/catalog/...`，目前包含分類、規格、商品與 SKU 的讀取端點。
- 後台目錄維護路徑為 `/api/v1/admin/catalog/...`，包含分類、規格、商品與 SKU 的建立、更新、刪除；各異動端點必須檢查 `catalog:write`。
- 後台庫存路徑為 `/api/v1/admin/inventory/...`，庫存及異動紀錄讀取檢查 `inventory:read`，庫存調整檢查 `inventory:write`。
- `/api/v1/auth/...` 提供會員身分認證；`/api/v1/admin/auth/...` 提供管理員認證。`/api/v1/users/...` 之後新增的帳號自助功能屬前台，管理帳號維護功能另設 `/api/v1/admin/users/...`。
- 會員帳號存在 `users`，管理員帳號存在獨立的 `admins`。會員登入 `/api/v1/auth/login` 簽發 `type=access`；管理員登入 `/api/v1/admin/auth/login` 簽發 `type=admin_access`。後台 dependency 必須驗證管理員 token 類型與 scope，不能只檢查 scope。
- 管理員不可透過公開註冊建立；初始帳號由受控命令 `python -m app.modules.admin.create_admin` 建立。管理員 JWT 目前使用設定的 access token 有效期，過期後重新登入。
- `items` 是獨立的 CRUD/快取教學範例，不屬於正式電商前台或後台，故不由正式 API router 註冊。若要用於正式功能，應以實際領域與授權需求重新設計。
- 路徑分區不取代權限檢查：所有後台端點仍須在伺服器端驗證 token scope；不可依賴前端隱藏功能。

## 模組內結構與命名

每個領域模組放在 `app/modules/<domain>/`，固定五個檔案（`catalog`、`auth`、`items`、`users`、`inventory` 皆已具備，可作為參考）：
```text
app/modules/<domain>/
  router.py      # HTTP endpoints
  schemas.py     # Pydantic request/response
  models.py      # SQLAlchemy ORM models
  repository.py  # 資料存取（繼承 app/db/repository.py 的 BaseRepository）
  service.py     # 業務邏輯與快取失效
```
- Migrations：`migrations/versions/`；`migrations/env.py` 匯入各模組 models 以辨識 schema。
- 測試命名：`tests/test_<domain>_*.py`。
