# 架構與分層職責

本文件承接 `AGENTS.md` 所指向的專案架構說明，說明各層職責、橫切層與生命週期。修改程式前請先理解本文件。

## API 與架構慣例（Phase A–D）
- **模組化單體**：每個領域放 `app/modules/<domain>/`（router/schemas/models/repository/service），由 `app/api/v1/router.py` 聚合；對外路徑為 `/api/v1/...`。新增版本時建立 `app/api/v2/` 並在 `create_app()` 註冊。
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

## 模組內結構與命名

每個領域模組放在 `app/modules/<domain>/`。目前 catalog 僅有 `models.py`（domain 真正資料表已建立），待後續補齊 `router.py` / `schemas.py` / `repository.py` / `service.py` 時依本骨架建立：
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
