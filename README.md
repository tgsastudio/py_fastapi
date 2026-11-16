# py_fastapi

FastAPI CRUD 範例，使用 PostgreSQL 儲存資料，並使用 Redis 快取讀取結果。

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
  modules/          # domain modules (e.g. items)
    items/
      router.py     # HTTP endpoints
      schemas.py    # request/response schemas
      models.py     # SQLAlchemy model
      repository.py # data access
      service.py    # business logic + cache
  main.py           # FastAPI application factory
migrations/         # Alembic database migrations
```

## 本機啟動

需要 Python 3.10+、PostgreSQL 和 Redis。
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
