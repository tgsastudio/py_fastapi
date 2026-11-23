API_DESCRIPTION = """
電商後端 API。

## 會員認證流程
1. 呼叫 `POST /api/v1/auth/register` 建立帳號。
2. 呼叫 `POST /api/v1/auth/login` 取得 access token 與 refresh token。
3. 點選 **Authorize** 並貼上 access token。
4. Access token 於 `ACCESS_TOKEN_EXPIRE_MINUTES`（預設 30 分鐘）後失效，
   可使用 `POST /api/v1/auth/refresh` 輪換 token pair。

## Token 模型
* Access token 為簽章 JWT，含 `sub`、`type=access`、`scopes`、`iat`、`exp`、`jti`。
* Refresh token 為 opaque 隨機字串，PostgreSQL 僅儲存其 SHA-256 雜湊。
* 強制 rotation；若重複使用已撤銷的 refresh token，該使用者所有 session 都會被撤銷。

## 管理員認證
管理員使用獨立的 `admins` 資料表，透過 `POST /api/v1/admin/auth/login` 登入，取得 `type=admin_access` 的專用 JWT。後台 API 僅接受此類 token，會員 token 即使含有相同 scope 也無法呼叫。管理員帳號由部署/維運人員執行 `python -m app.modules.admin.create_admin` 建立；目前管理員 token 為短期 access token，逾期後重新登入。

## 錯誤格式
```json
{"error": {"code": "unauthorized", "message": "Invalid email or password", "details": null}}
```

驗證失敗回傳 HTTP `422`，`code=validation_error`，`details` 為結構化內容。
""".strip()

OPENAPI_TAGS = [
    {
        "name": "auth",
        "description": "註冊、登入、refresh token 輪換、登出，以及目前使用者資訊。",
    },
    {
        "name": "catalog",
        "description": "前台商品目錄讀取：多階層分類、規格屬性、商品與 SKU。",
    },
    {
        "name": "admin-catalog",
        "description": "後台商品目錄維護；所有異動操作需要 catalog:write。",
    },
    {
        "name": "admin-auth",
        "description": "獨立管理員帳號登入並簽發管理員專用 JWT。",
    },
    {
        "name": "admin-inventory",
        "description": "後台庫存查詢與調整；依操作檢查 inventory:read 或 inventory:write。",
    },
    {
        "name": "health",
        "description": "供容器編服用於存活與就緒檢查。",
    },
]
