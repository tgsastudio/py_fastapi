# py_fastapi

FastAPI 電商後端範例（持續演進中）。提供 JWT 認證、前台商品目錄讀取，以及 `/api/v1/admin/...` 後台商品目錄維護與庫存管理。專案採用模組化單體結構，強調分層、測試與自動化品質檢核。`items` CRUD 僅保留為程式範例，不掛載於正式 API。

---

## 快速開始

- Python 3.13.x
- PostgreSQL + Redis
- 虛擬環境

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
# 或相容入口
uvicorn main:app --reload
```

API 文件：`http://127.0.0.1:8000/docs`  
（老方式 `uvicorn main:app --reload` 仍可用）

> >.env.example 是範本，首次請複製為 .env（勿覆蓋既有 .env）。`.env` 中的預設帳密與 host 僅供本機開發，部署時請改用安全的密鑰管理方式。

> 本 repo 僅包含應用程式碼（`app/`、`migrations/`、`tests/` 等）。Compose、Dockerfile 與部署設定由**環境專案**負責，不在此處。

---

## 專案結構概述

專案採用**模組化單體**，主要區域說明如下（僅供瞭解，不列出每個檔案）：

- `app/`：FastAPI 應用工廠、中間件、例外、路由聚合
- `api/v1/`：各模組路由匯總（前台 `auth`、`users`、`catalog`；後台 `admin/auth`、`admin/catalog`、`admin/inventory`）
- 管理員帳號須先套用 Alembic migration，再透過 `python -m app.modules.admin.create_admin` 互動建立；不提供公開管理員註冊。
- `core/`：設定、例外、安全、分頁工具
- `modules/`：領域模組（`auth`、`users`、`catalog`、`inventory`），每個模組自帶 `router`、`schemas`、`models`、`repository`、`service`（`items` 為示範模組，不掛載於正式 API）
- `db/`：SQLAlchemy 引擎、Session、Redis 連線、Repository 與 UnitOfWork
- `migrations/`：Alembic 遷移腳本

> 模組化單體的整體架構、分層職責與快取/Auth 規範見 `docs/architecture.md` 與 `docs/development-standards.md`；`AGENTS.md` 提供給 OpenCode 的專案協作守則。

---

## 開發工作流

- **Lint/格式化**：`ruff check .` / `ruff format .`
- **型別檢查**：`mypy app tests`
- **單元測試**：`python -m unittest discover -s tests -p "test_*.py"`
- **提交訊息**：請使用 Conventional Commits 前綴（`feat:`, `fix:`, `refactor:`, `test:`, `docs:` 等）
- **程式碼原則**：
  - 分層職責：route 做驗證與 Depends，service 做業務邏輯，repository 做資料存取，UoW 包裝寫入交易
  - 快取：items 使用 per-key version-based Redis 快取（60 秒 TTL）；catalog 使用全域版本 key `catalog:version`，涵蓋分類樹、屬性列表、商品列表與詳情
  - 認證：JWT HS256 access token + SHA-256 hash refresh token，支援 rotation 與 replay detection
  - 健康檢查：`/health/live`（存活）、`/health/ready`（就緒，檢查 DB/Redis，失敗回 503）

---

## API 文件

- 官方/OpenAPI 文件請直接參考 `http://127.0.0.1:8000/docs`。
- 本 README 僅提供啟動與開發流程說明，不列出完整 API 列表（避免與 OpenAPI 重複、隨項目增長而失效）。

---

## 環境變數

> >.env.example 是範本，首次請執行 `cp .env.example .env`（Linux/macOS）或 `Copy-Item .env.example .env`（PowerShell）。
> 已有 `.env` 勿覆蓋。非 local 環境請務必替換 `JWT_SECRET_KEY`，否則啟動時會拒絕服務。

完整環境變數清單見 `.env.example`，關鍵設定如下：

```text
DATABASE_URL=postgresql+asyncpg://app_user:app_password@localhost:5432/app_db
REDIS_URL=redis://localhost:6379/0
JWT_SECRET_KEY=dev-insecure-secret-change-me-please-override
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
PASSWORD_MIN_LENGTH=8
CORS_ORIGINS=http://localhost:3000
```

---

## License

本專案僅作為示範與學習用途，詳細授權條款請參閱 LICENSE 檔案（若有的話）。

---

### 變更記錄

- 說明文字移除冗長的檔案清單與 API 端點表格，改採模組化概述說明。
- API 文件請直接參考 Swagger UI (`/docs`) 與 OpenAPI JSON (`/openapi.json`)，以避免隨項目增長而失效。
