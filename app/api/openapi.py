API_DESCRIPTION = """
電商後端 API。

## 認證流程
1. 呼叫 `POST /api/v1/auth/register` 建立帳號。
2. 呼叫 `POST /api/v1/auth/login` 取得 access token 與 refresh token。
3. 點選 **Authorize** 並貼上 access token。
4. Access token 於 `ACCESS_TOKEN_EXPIRE_MINUTES`（預設 30 分鐘）後失效，
   可使用 `POST /api/v1/auth/refresh` 輪換 token pair。

## Token 模型
* Access token 為簽章 JWT，含 `sub`、`type=access`、`scopes`、`iat`、`exp`、`jti`。
* Refresh token 為 opaque 隨機字串，PostgreSQL 僅儲存其 SHA-256 雜湊。
* 強制 rotation；若重複使用已撤銷的 refresh token，該使用者所有 session 都會被撤銷。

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
        "name": "items",
        "description": "示範用的 CRUD 端點，說明模組結構、分頁與 Redis 快取失效。",
    },
    {
        "name": "catalog",
        "description": "商品目錄：多階層分類、規格屬性、商品與 SKU 管理。",
    },
    {
        "name": "health",
        "description": "供容器編服用於存活與就緒檢查。",
    },
]
