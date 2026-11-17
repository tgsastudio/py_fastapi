# AGENTS.md

本檔案提供 AI agent 在此專案中協作開發時的專案指引。請在修改程式前先理解現有架構與慣例，並以此為基礎逐步演進。

## 專案定位
- **類型**：電商相關後端專案（持續演進中）。
- **用途**：主要提供後端 API 給前端使用。
- **現況**：`items` 系列 API 為示範性程式碼，用於展示分層與快取；`auth` / `users` 提供 JWT 註冊、登入、刷新、登出與目前使用者 API。上述皆**不代表未來所有功能的領域模型或 API 設計**，後續功能與實際資料結構尚待規劃，新增功能時請依需求設計並適時更新本文件。

## 專案邊界（重要）
- **應用程式碼與執行環境分開管理。** 本 repo 包含應用程式碼（`app/`、`migrations/`、`tests/`）、GitHub Actions CI 與相關設定。
- **不要**在此 repo 新增或維護 Dockerfile、docker-compose、`.dockerignore`、部署/雲端設定等環境或基礎設施檔案；這些由另一個「環境專案」負責。
- 若發現需要環境相關調整，只提出建議與需求，不要直接在本 repo 實作。
- **變更 `requirements.txt` 後，必須請環境專案重建映像**（容器只會在 build 時安裝依賴，不會自動更新；否則會出現 `ModuleNotFoundError` 重啟迴圈）。

## 協作偏好
- 與使用者討論時**一次只問一個問題、一步一步慢慢來**，避免一次提出大量問題。
- 不確定需求時先確認，不要自行假設後大幅改動。

## Git 提交慣例
- 使用 **Conventional Commits** 前綴：`<type>: <簡短摘要>`，摘要用祈使句、簡潔描述「做了什麼」。
- 常用 type：
  - `feat`：新功能
  - `fix`：修正錯誤
  - `refactor`：重構（不改變外部行為）
  - `perf`：效能調整
  - `test`：測試
  - `docs`：文件
  - `style`：格式（不影響邏輯）
  - `build`：建置/依賴
  - `chore`：工具、雜項
  - `ci`：本 repo 的 GitHub Actions CI
- 內容較多時，摘要後空一行，用 `-` 列出重點（可多個 `-m`）。
- 範例：
  ```
  feat: establish API v1 foundation

  - Add /api/v1 routing and create_app factory
  - Add unified error format and health checks
  ```

## 技術棧
- Python 3.13.x
- FastAPI + Uvicorn
- PostgreSQL（主要資料來源 / source of truth）
- SQLAlchemy 2.x async + asyncpg
- Redis（讀取快取）
- Pydantic v2 / pydantic-settings
- Alembic（資料庫 migration）
- 測試：`unittest`（`IsolatedAsyncioTestCase` + mock）

## 目錄結構（核心）
```text
app/
  main.py                 # create_app() 工廠、lifespan、middleware、router 註冊
  api/
    v1/router.py          # /api/v1 聚合各模組 router
    deps.py               # SessionDep、RedisDep、CurrentUserDep、require_scopes
    errors.py             # 例外處理器與統一錯誤格式（含 DB/未處理例外）
    health.py             # /health/live、/health/ready
    middleware.py         # request-id + access log
  core/
    config.py             # Settings（.env）
    logging.py            # logging 設定
    exceptions.py         # AppError / NotFoundError / UnauthorizedError 等
    pagination.py         # PageParams、Page[T]
    security.py           # 密碼雜湊、JWT 建立/解碼、CurrentUser
  db/
    base.py               # SQLAlchemy DeclarativeBase
    session.py            # async engine、SessionLocal、get_db
    redis.py              # get_redis（app.state.redis）
    repository.py         # BaseRepository（通用資料存取）
    uow.py                # UnitOfWork（交易邊界）
  modules/                # 依領域分模組（modular monolith）
    items/
      router.py           # HTTP endpoints
      schemas.py          # Pydantic request/response
      models.py           # ORM model
      repository.py       # 資料存取
      service.py          # 業務邏輯、快取讀寫/失效
    users/
      models.py           # UserModel（email、Argon2 hash、role、is_active）
      schemas.py          # UserCreate、UserRead
      repository.py       # UserRepository（含 get_by_email）
    auth/
      router.py           # /auth/register、login、refresh、logout、me
      schemas.py          # LoginRequest、TokenPair、Refresh/LogoutRequest
      models.py           # RefreshTokenModel（只存 SHA-256 hash）
      repository.py       # RefreshTokenRepository（含 for-update 查詢）
      service.py          # 註冊、驗證、簽發、旋轉、撤銷 refresh token
migrations/               # Alembic（env.py、versions/）
tests/                    # 測試
main.py                   # 相容入口（re-export app.main:app）
```

## 本機開發與常用指令
> 實際連線資訊請以 `.env` 為準；可由 `.env.example` 複製（勿覆蓋既有 `.env`）。`.env.example` 預設值僅供本機開發。

```bash
# 建立虛擬環境與安裝依賴
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 套用資料庫 migration（啟動前需先完成；不會自動建表）
alembic upgrade head

# 啟動 API（擇一）
uvicorn app.main:app --reload
# 或相容入口
uvicorn main:app --reload
```
- API 文件：`http://127.0.0.1:8000/docs`
- 容器內執行時，`DATABASE_URL`/`REDIS_URL` 的 host 應使用 Compose 網路中的服務名稱或別名（不可用 `localhost`）。

### WSL2 開發環境
- 專案位於 Windows `D:\dev\projects\py_fastapi`，在 WSL 對應路徑為 `/mnt/d/dev/projects/py_fastapi`（跨檔案系統 I/O 較慢，必要時可移到 WSL 原生檔案系統如 `~/projects/`）。
- **虛擬環境需在 WSL 內建立**（Linux venv 是 `bin/`，Windows venv 是 `Scripts/`，兩者不可共用）：
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```
- 服務確認（若 PostgreSQL/Redis 在 WSL 或 Docker 內）：
  ```bash
  pg_isready -h localhost -p 5432
  redis-cli -h localhost ping   # PONG
  ```
- 若服務跑在 Windows 主機而非 WSL，`localhost` 可能不通，需改用主機 IP（視情況確認）。
- 專案在 `/mnt/d` 可能為 CRLF；Ruff 已設 `line-ending = "auto"`，避免強制改動換行造成大量 diff。

## 測試
```bash
python -m unittest discover -s tests -p "test_*.py" -v
```
- 目前測試覆蓋 `items` service（mock session/Redis 驗證快取與 CRUD）、`auth` service（註冊、登入、refresh 旋轉/重放、登出、profile）與 `app/core/security.py`（JWT claims、token type、refresh hash、密碼雜湊）。尚未涵蓋 route 或 lifespan；實際 API 行為以 HTTP E2E 驗證。
- 新增功能時請依需求建立對應測試，不必沿用 `items` 的實作細節。

## 程式碼品質工具（已初步設定）
> 設定檔：`pyproject.toml`、`requirements-dev.txt`、`.pre-commit-config.yaml`（可依團隊需求再調整規則嚴格度）。

```bash
# 安裝開發依賴（包含執行依賴）
pip install -r requirements-dev.txt

# Lint（可加 --fix 自動修正）
ruff check .

# 格式化
ruff format .
# 僅檢查格式
ruff format --check .

# 型別檢查
mypy app tests

# pre-commit（建議）
pre-commit install
pre-commit run --all-files
```
- **Ruff**：負責 lint 與格式化（含 import 排序），目標 Python 3.13。
  - `per-file-ignores`：`migrations/**` 忽略 `UP035/UP007/I001`（Alembic 產生程式碼）。路由改用 `Annotated` 依賴，不再需要 `B008` 例外。
- **mypy**：對 `app`、`tests` 進行靜態型別檢查（目前採較寬鬆的初始設定；`migrations/` 預設排除）。`app/main.py` 的 `redis.aclose()` 因 `types-redis` stub 落後而有 `# type: ignore[attr-defined]`。
- **pre-commit**：提供提交前的基本檔案檢查與 ruff hooks。

## 目前現況
- Ruff lint / format 檢查與 mypy 均已通過；`unit test` 共 37 項通過。
- HTTP E2E 已對 Podman（API + PostgreSQL + Redis）驗證 auth 流程 45 項檢查全數通過。

## 架構與慣例

### API 與架構慣例（Phase A–D）
- **模組化單體**：每個領域放 `app/modules/<domain>/`（router/schemas/models/repository/service），由 `app/api/v1/router.py` 聚合；對外路徑為 `/api/v1/...`。新增版本時建立 `app/api/v2/` 並在 `create_app()` 註冊。
- **依賴注入**：使用 `Annotated`（`SessionDep`、`RedisDep`、`CurrentUserDep`），避免把 `Depends(...)` 放在參數預設值。
- **資料存取**：service 透過 `repository`（`app/db/repository.py`）操作 DB；寫入以 `UnitOfWork`（`app/db/uow.py`）包住交易，成功才 commit、例外則 rollback。
- **分頁**：列表端點使用 `PageParamsDep` 與 `Page[T]`（`app/core/pagination.py`），回應含 `items/total/limit/offset`。
- **錯誤處理**：route 拋出 `AppError` 子類（如 `NotFoundError`）；`app/api/errors.py` 轉成 `{"error": {"code", "message", "details"}}`。`IntegrityError` → 409、未處理例外 → 500，驗證錯誤 → 422。
- **橫切層**：`RequestContextMiddleware` 產生 `X-Request-ID` 並記錄 access log。
- **安全**：`app/core/security.py` 提供 Argon2 密碼雜湊、JWT access token、refresh token 產生/hash；`get_current_user` / `CurrentUserDep` / `require_scopes` 可套用到需要驗證的端點（目前 `items` 示範未強制，`/auth/me` 已使用）。
- **健康檢查**：`/health`（相容別名）、`/health/live`（存活）、`/health/ready`（DB/Redis，失敗回 503）。

### 生命週期與依賴
- `settings` 與 async engine 在 import 時建立；設定包含 `APP_NAME`、`APP_ENV`、`DEBUG`、`LOG_LEVEL`、`CORS_ORIGINS`、`DATABASE_URL`、`REDIS_URL`、`JWT_SECRET_KEY`、`JWT_ALGORITHM`、`ACCESS_TOKEN_EXPIRE_MINUTES`、`REFRESH_TOKEN_EXPIRE_DAYS`、`PASSWORD_MIN_LENGTH`（未設定時使用預設值，`.env` 其他鍵忽略）。非 local 環境若仍用預設 JWT secret 會拒絕啟動。
- Redis client 於 lifespan 建立並存於 `app.state.redis`；啟動時需 `ping` 成功才會開始服務。
- 每個請求建立一個 `AsyncSession`（`get_db` 只 yield session，不負責 commit），`expire_on_commit=False`；Redis 為共用 client。

### 請求邊界與分層
- **Route**：負責請求/回應驗證、依賴注入；service 回傳 `None`/`False` 時拋出 `NotFoundError`，由例外處理器轉為統一 404 格式；不處理資料庫交易細節。
- **Service**：負責業務邏輯；透過 repository 存取 DB，寫入用 `UnitOfWork` 管理交易（成功 commit、例外 rollback），不拋出 `HTTPException`。
- **DB/Model**：PostgreSQL 為唯一事實來源；Redis 僅作讀取快取。

### 認證與授權（`auth` / `users`，現行）
- **Access token**：JWT（HS256），claims 含 `sub`（user id）、`type=access`、`scopes`、`iat`、`exp`、`jti`；預設 30 分鐘（`ACCESS_TOKEN_EXPIRE_MINUTES`）。
- **Refresh token**：opaque 隨機字串（`secrets.token_urlsafe`），DB 只存 SHA-256 hash；預設 7 天（`REFRESH_TOKEN_EXPIRE_DAYS`）。
- **登入**：`POST /api/v1/auth/login` 驗證 Argon2 密碼；帳號不存在與密碼錯誤回相同 401 訊息（以 dummy hash 降低 timing 差異）。
- **刷新**：`POST /api/v1/auth/refresh` 以 `SELECT ... FOR UPDATE` 鎖定 refresh token，成功後撤銷舊 token 並簽發新 pair（rotation）。
- **重放偵測**：已撤銷的 refresh token 再次出現時，撤銷該使用者所有有效 refresh token 並回 401。
- **登出**：`POST /api/v1/auth/logout` 撤銷指定 refresh token（idempotent，回 204）；access token 為 stateless，仍會在到期前有效。
- **角色 → scopes**：`user` → `items:read`；`admin` → `items:read`、`items:write`（目前僅作為 token claims，`items` 端點尚未強制）。
- **密碼政策**：最短 `PASSWORD_MIN_LENGTH`（預設 8）、最長 128；email 以小寫儲存與查詢。
- **使用者狀態**：`is_active=false` 無法登入或刷新；`/auth/me` 會回 403。
- **端點**：`POST /api/v1/auth/register`、`POST /api/v1/auth/login`、`POST /api/v1/auth/refresh`、`POST /api/v1/auth/logout`、`GET /api/v1/auth/me`。
- 尚未實作：email 驗證、密碼重設、登入速率限制/帳號鎖定、access token 撤銷（jti 黑名單或 token version）、refresh token 過期清理。

### 快取規則（`items` 示範實作，現行）
> 以下為 `items` 範例目前採用的作法，供參考；未來功能可依需求採用不同的快取鍵設計與失效策略。

- 資料 key TTL 60 秒；版本 key 不設過期，空版本視為 `0`。
  - 列表：`items:list:version` → `items:list:{version}:{limit}:{offset}`
  - 單筆：`items:{id}:version` → `items:{id}:{version}`
- 讀取：先查版本與快取，命中則回傳；未命中查 DB 後寫入快取（Redis 不可用時降級查 DB）。
- 寫入：DB `commit` 成功後以 `INCR` 推進版本使舊快取失效。
  - `create`：推進列表版本
  - `update` / `delete`：同時推進列表與該 id 版本
- 不主動刪除舊資料 key，不快取「不存在」結果；`INCR` 失敗時舊版本資料最多可能再被讀取約 60 秒（依 TTL）。
- 變更快取策略時，需同步檢視對應的 service 與相關測試（目前示範為 `app/modules/items/service.py`）。

### 資料與 API 注意事項（`items` 示範實作，現行）
> 以下僅描述 `items` 示範範例的現況，不作為未來所有資源的固定規格。

- `items` 資料表欄位：`id`、`name`、`description`。
- `description` 的空字串預設同時存在於 ORM 與 Pydantic；migration 為 `NOT NULL` 且無 server default。
- `PUT /api/v1/items/{item_id}` 於示範中使用 `ItemCreate` 進行整筆覆寫；未提供的 `description` 會變為 `""`。
- `users` 欄位：`id`、`email`（unique、小寫）、`hashed_password`（Argon2id）、`role`、`is_active`、`created_at`、`updated_at`。
- `refresh_tokens` 欄位：`id`、`user_id`（FK `users.id`，CASCADE）、`token_hash`（SHA-256、unique）、`expires_at`、`revoked_at`、`created_at`。
- Migration `0002_create_auth` 建立 `users` 與 `refresh_tokens`；`migrations/env.py` 需匯入 `app.modules.users.models`、`app.modules.auth.models`。
- Alembic 連線 URL 來自 `settings.database_url`。

## 變更時的檢查清單
- 修改 model/schema 時：同步調整 migration、service、route、測試與 API 文件影響。
- 修改快取或交易流程時：確認 commit 與版本失效順序、Redis 異常降級行為仍合理。
- 修改 auth/token 流程時：同步檢查 refresh rotation、replay detection、logout、access/refresh TTL，以及 access token 是否仍為 stateless 的預期行為。
- 修改 `users` schema 時：`UserRead` 不可暴露 `hashed_password`；同步檢查登入、refresh、`/auth/me` 與測試。
- 新增模組時：遵循既有分層與命名風格，避免將 HTTP/交易職責混入錯誤層級。

## 後續規劃（待補充）
- **目前進度**：Phase A–D 完成（領域模組化、Repository/UoW、橫切層與錯誤完整性、安全機制）；JWT Auth 完成（註冊、登入、refresh rotation/replay detection、登出、`/auth/me`）；下一步待規劃。
- **檔案增長管理**：
  - **單一功能新增原則**：`一功能一模組`，新增功能時必須遵循 `app/modules/<domain>/` 結構，而非直接修改現有模組。
  - **版本化策略**：功能日漸成熟後，考慮將預設功能遷移至 `app/api/v2/`，保持 `app/api/v1/` 為基礎功能與原型驗證區。
  - **依賴管理**：`requirements.txt` 的變更由環境專案負責重建映像；本 repo 僅記錄變更重點，不直接修改生產環境檔案。
  - **檔案歸檔**：歷史版本的 `migrations/versions/` 與 `tests/` 可歸檔至 `archive/` 目錄，惟需保留 `git history` 以追溯變更脈絡。
  - **週期性檢視**：每季度執行「技術負債檢視」，檢查程式碼重複率、未使用的匯入、過時的 comment 與註解，並據以優化重構。
- 認證強化：email 驗證、密碼重設、登入速率限制/帳號鎖定、access token 撤銷、refresh token 過期清理、HttpOnly cookie 或前端儲存策略。
- 電商領域功能與優先順序：待規劃
- API 慣例：版本化、分頁、錯誤格式已完成；排序/過濾/搜尋待規劃
- 程式碼品質工具：已初步設定（Ruff/mypy/pre-commit）；GitHub Actions CI 在本 repo 執行測試、lint、格式與型別檢查。
- 部署與環境策略（Compose/Dockerfile/多環境設定）：由獨立的環境專案負責，不在本 repo。
- 協作流程（分支、commit、PR 規範）：待確認
