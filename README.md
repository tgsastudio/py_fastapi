# py_fastapi

FastAPI CRUD 範例，使用 PostgreSQL 儲存資料，並使用 Redis 快取讀取結果。

## 專案結構

```text
app/
  api/routes/       # HTTP endpoints
  core/             # application settings
  db/               # PostgreSQL and Redis connections
  models/           # SQLAlchemy models
  schemas/          # request/response schemas
  services/         # CRUD logic and cache invalidation
  main.py           # FastAPI application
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

Compose 和 Dockerfile 可放在本專案以外。請將 API 服務的 build context 指向本專案根目錄；
Dockerfile 的 `COPY requirements.txt .` 會從 build context 讀取依賴清單。
API 容器需透過 `.env` 或環境變數取得 `DATABASE_URL` 和 `REDIS_URL`。
建置 API 映像後請先執行 Alembic migration。

## Items API

| Method | Path | 說明 |
| --- | --- | --- |
| `POST` | `/items` | 建立 item |
| `GET` | `/items` | 列出所有 items |
| `GET` | `/items/{item_id}` | 取得單一 item |
| `PUT` | `/items/{item_id}` | 完整更新 item |
| `DELETE` | `/items/{item_id}` | 刪除 item |

建立或更新時傳入：

```json
{
  "name": "筆記本",
  "description": "一本空白筆記本"
}
```

Redis 快取列表和單筆讀取 60 秒；新增、更新、刪除後會清除相關快取。
