# AGENTS.md

本檔案為 OpenCode 在此專案中協作開發的指引，內容聚焦於命令、架構慣例與協作規則。**細節規範見 `docs/`**。讀取本檔時，必須同步讀取 `docs/commit-message-style.md`；修改其他領域時，再依下方清單讀取對應文件。

## 專案定位
- **類型**：電商相關後端 API 專案（持續演進中）。
- **用途**：為前端提供後端 API。
- 已實作 `auth`、`users`、`admin`、`catalog`、`inventory`（`items` 為未掛載的示範範例）；**不代表未來所有領域功能的定型設計**。新增功能請依需求設計並適時更新本文件與 `docs/`。

## 專案邊界（重要）
- 本 repo 僅包含應用程式碼（`app/`、`migrations/`、`tests/`）與 CI 設定；**不包含** Dockerfile、docker-compose 等環境或基礎設施檔案（由獨立的「環境專案」負責）。只提出建議，不要直接實作。
- 變更 `requirements.txt` 後，必須請環境專案重建映像（容器不會自動更新依賴）；否則會出現 `ModuleNotFoundError` 重啟迴圈。

## 協作偏好
- 與使用者討論時一次只問一個問題，一步一步慢慢來。
- 不確定需求時先確認，不要自行假設後大幅改動。

## Git 提交慣例
- Conventional Commits：`<type>: <簡短摘要>`，摘要祈使句、簡潔。
- type：`feat` `fix` `refactor` `perf` `test` `docs` `style` `build` `chore` `ci`
- **摘要與內文使用繁體中文**；動詞與形容詞用繁體中文，程式碼識別字與技術名詞保留英文（如 `migration`、`ORM`、`endpoint`）。
- 建立或 amend commit 前，必須先讀 `docs/commit-message-style.md`，並確認標題符合該文件的語言與精簡規則。
- 內容較多時，摘要後空一行，用 `-` 列重點（可多個 `-m`）。
- 單一重點只寫標題，不加重複內文；多項重點才用 `-` 條列。
- 範例：
  ```
  feat: 建立 API v1 基礎架構

  - 新增 /api/v1 路由與 create_app factory
  - 統一錯誤格式並新增健康檢查
  ```

## 技術棧
- Python 3.13.x · FastAPI + Uvicorn · PostgreSQL（`asyncpg`）· SQLAlchemy 2.x async · Redis（讀取快取、限流與撤銷狀態）· Pydantic v2 · Alembic · `unittest`（`IsolatedAsyncioTestCase` + mock）

## 常用指令
```bash
uvicorn app.main:app --reload   # 啟動 API（http://127.0.0.1:8000/docs）
python -m unittest discover -s tests -p "test_*.py" -v   # 單元測試
ruff check .                    # Lint
ruff format --check .           # 格式檢查（或 ruff format . 直接格式化）
mypy app tests                  # 型別檢查
alembic upgrade head            # 套用 migration
```
> 單元測試只用 mock，不連接實體 DB/Redis；實際 API 行為以 Podman 容器 E2E 驗證（`http://localhost:8000`）。

## 模組骨架
每個領域模組放在 `app/modules/<domain>/`，固定五個檔案：
```text
router.py      # HTTP endpoints（驗證、依賴注入）
schemas.py     # Pydantic request/response
models.py      # ORM models
repository.py  # 資料存取（繼承 app/db/repository.py）
service.py     # 業務邏輯、快取、交易邊界
```
- Route 負責驗證與 DI；Service 管交易（UnitOfWork）；Repository 管 DB；Route 不拋 `HTTPException`，service 回傳 `None`/`False` 時拋 `AppError`。
- `app/api/v1/router.py` 聚合各模組 router；前台路徑 `/api/v1/...`，後台路徑 `/api/v1/admin/...`（`items` 為示範模組，不掛載於正式 router）。

## WSL2 / 環境陷阱
- 專案位於 Windows `D:\dev\projects\py_fastapi`，WSL 對應路徑 `/mnt/d/dev/projects/py_fastapi`（跨檔案系統 I/O 較慢）。
- Linux venv 是 `bin/`（與 Windows `Scripts/` 不相容），虛擬環境須在 WSL 內建立：`python3 -m venv .venv && source .venv/bin/activate`。
- `.env` 中 `DATABASE_URL` / `MIGRATION_DATABASE_URL` / `REDIS_URL` 的 host 於容器內應使用 Compose 網路中的服務名稱，不可用 `localhost`。
- 程式碼在 `/mnt/d` 可能呈現 CRLF；提交前用 `git diff --cached` 檢查混用換行。

## 細節規範（docs/）
修改下列領域前，**必讀對應文件**：
- `docs/architecture.md` — 分層職責、橫切層（errors.py、middleware、deps.py）、生命週期、分頁、健康檢查
- `docs/development-standards.md` — auth（rotation、replay 偵測、登出 TTL）、快取規則與 Redis 降級、變更檢查清單、新模組模板
- `docs/erd.md` — 修改 ORM model、資料表、欄位或關聯（含 migration）前，先核對 ERD；完成後同步更新 ERD

## 變更時的檢查清單（精簡）
- **資料表／ORM model／migration 新增或異動（必要條件）** → 必須同步更新 `docs/erd.md`
- model/schema → 同步 migration、`docs/erd.md`、service、route、測試、API 文件
- 快取或交易 → 確認 commit 順序、INCR 版本推進、Redis 降級查 DB
- auth/token → 同步檢查 rotation、replay detection、logout、TTL、限流與失敗鎖定、管理員即時 `is_active` 檢查
- `users` schema → `UserRead` 不可暴露 `hashed_password`
- 新增模組 → 遵循五檔骨架與分層風格

## 檔案增長管理
- 一功能一模組；`app/modules/<domain>/` 為據點，不直接改現有模組
- 新增版本時建立 `app/api/v2/` 並在 `create_app()` 註冊
