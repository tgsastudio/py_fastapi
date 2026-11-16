# py_fastapi

FastAPI 電商後端範例：items CRUD（PostgreSQL + Redis 快取）與 JWT 認證（註冊、登入、refresh、登出、目前使用者）。

## 專案結構

```text
app/
  api/              # HTTP layer
    v1/router.py    # /api/v1 aggregation
    deps.py         # shared dependencies (SessionDep, RedisDep, auth)
    errors.py       # exception handlers / unified error format
    health.py       # /health/live, /health/ready
    middleware.py   # request-id + access log
  core/             # settings, logging, exceptions, pagination, security
  db/               # engine/session/cache + repository/UoW
  modules/          # domain modules
    items/
      router.py     # HTTP endpoints
      schemas.py    # request/response schemas
      models.py     # SQLAlchemy model
      repository.py # data access
      service.py    # business logic + cache
    users/
      models.py     # UserModel
      schemas.py    # UserCreate / UserRead
      repository.py # data access
    auth/
      router.py     # register / login / refresh / logout / me
      schemas.py    # login + token schemas
      models.py     # RefreshTokenModel
      repository.py # refresh token data access
      service.py    # password verification + token lifecycle
  main.py           # FastAPI application factory
migrations/         # Alembic database migrations
```

## 本機啟動

需要 Python 3.13.x、PostgreSQL 和 Redis。
請在 `.env` 設定實際連線資訊；若 API 跑在容器內，資料庫和 Redis host
應使用你 Compose 網路中的服務名稱或容器別名，而不是 `localhost`。

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

API 文件在 `http://127.0.0.1:8000/docs`。
舊的啟動方式 `uvicorn main:app --reload` 也保留可用。
`.env.example` 是範本，首次設定時複製為 `.env`（Linux/macOS 使用
`cp .env.example .env`；Windows PowerShell 使用 `Copy-Item .env.example .env`）。
若已有 `.env`，請勿覆蓋。

`.env` 和 Compose 中的預設帳密僅供本機開發，部署時請改用安全的密鑰管理方式。
目前範例不會自動建立資料表，請在啟動 API 前執行 Alembic migration。

## Container

本 repo 只包含應用程式碼；Compose、Dockerfile 與部署設定屬於**獨立的環境專案**，不放在這裡。
若環境專案以本目錄作為 build context，請將 API 服務的 build context 指向本專案根目錄，
並由環境專案提供 Dockerfile（`COPY requirements.txt .` 會從 build context 讀取依賴清單）。
API 容器需透過環境變數取得 `DATABASE_URL` 和 `REDIS_URL`。
建置 API 映像後請先執行 Alembic migration。

## Auth API

| Method | Path | 說明 |
| --- | --- | --- |
| `POST` | `/api/v1/auth/register` | 註冊（email + password） |
| `POST` | `/api/v1/auth/login` | 登入，取得 access / refresh token |
| `POST` | `/api/v1/auth/refresh` | 用 refresh token 換新的一組 token（rotation） |
| `POST` | `/api/v1/auth/logout` | 撤銷 refresh token（idempotent，回 204） |
| `GET` | `/api/v1/auth/me` | 取得目前使用者（需 Bearer access token） |

註冊：

```json
{
  "email": "user@example.com",
  "password": "StrongPass123!"
}
```

登入：

```json
{
  "email": "user@example.com",
  "password": "StrongPass123!"
}
```

登入成功回應：

```json
{
  "access_token": "<jwt>",
  "refresh_token": "<opaque-token>",
  "token_type": "bearer",
  "expires_in": 1800,
  "refresh_expires_in": 604800
}
```

呼叫受保護端點：

```bash
curl -H "Authorization: Bearer <access_token>" \
  http://localhost:8000/api/v1/auth/me
```

刷新 token：

```json
{
  "refresh_token": "<refresh-token>"
}
```

登出時傳入相同的 `refresh_token` 即可；重複登出仍回 204。

### Token 設計

- **Access token**：JWT（預設 HS256），claims 含 `sub`、`type=access`、`scopes`、`iat`、`exp`、`jti`；預設 30 分鐘。
- **Refresh token**：opaque 隨機字串，資料庫只存 SHA-256 hash；預設 7 天。
- **Rotation**：每次 refresh 會撤銷舊 refresh token 並簽發新的一組。
- **Replay detection**：已撤銷的 refresh token 再次使用時，撤銷該使用者所有有效 refresh token 並回 401。
- **Logout**：撤銷 refresh token；access token 為 stateless，仍會在原到期時間前有效。
- **角色 scopes**：`user` → `items:read`；`admin` → `items:read`、`items:write`。目前 `items` 端點仍公開，尚未強制 scopes。
- **密碼**：Argon2id；最短 `PASSWORD_MIN_LENGTH`（預設 8）、最長 128。email 以小寫儲存與查詢。

相關環境變數：

```text
JWT_SECRET_KEY=dev-insecure-secret-change-me-please-override
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
PASSWORD_MIN_LENGTH=8
```

> 非 local 環境必須更換 `JWT_SECRET_KEY`，否則啟動時會拒絕服務。
> 資料表由 Alembic 建立：啟動前請執行 `alembic upgrade head`（會建立 `users` 與 `refresh_tokens`）。

## Items API

| Method | Path | 說明 |
| --- | --- | --- |
| `POST` | `/api/v1/items` | 建立 item |
| `GET` | `/api/v1/items?limit=50&offset=0` | 分頁列出 items |
| `GET` | `/api/v1/items/{item_id}` | 取得單一 item |
| `PUT` | `/api/v1/items/{item_id}` | 完整更新 item |
| `DELETE` | `/api/v1/items/{item_id}` | 刪除 item |
| `GET` | `/health` | 健康檢查（相容別名） |
| `GET` | `/health/live` | 存活檢查 |
| `GET` | `/health/ready` | 就緒檢查（DB/Redis） |

列表回應格式：

```json
{
  "items": [{"id": 1, "name": "筆記本", "description": "一本空白筆記本"}],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

建立或更新時傳入：

```json
{
  "name": "筆記本",
  "description": "一本空白筆記本"
}
```

Redis 快取列表和單筆讀取 60 秒；新增、更新、刪除後會清除相關快取。
