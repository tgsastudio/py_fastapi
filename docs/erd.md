# Entity–Relationship Diagram

> 來源：真實 ORM 模型（`app/modules/*/models.py`），依 `alembic` 實際建立的表結構繪製。
> 關聯類型：`||--|{` 一對多、`|o--||` 零或一→一、`}|--||` 多對一、`}o--||` 多對一（可為 null）。

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "has many"
    users ||--o{ inventory_adjustments : "adjusts stock"
    admins ||--o{ inventory_adjustments : "adjusts stock"
    users {
        int id PK
        varchar email UK
        varchar hashed_password
        varchar role
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    admins {
        int id PK
        varchar email UK
        varchar hashed_password
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    refresh_tokens {
        int id PK
        int user_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz revoked_at
        timestamptz created_at
    }
    items {
        int id PK
        varchar name
        text description
    }

    categories ||--o{ products : "has many"
    categories ||--o{ categories : "parent/children (self-reference)"
    categories {
        int id PK
        varchar name
        int parent_id FK "self-reference"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    products ||--|{ skus : "has many"
    products {
        int id PK
        varchar name
        varchar description
        varchar brand
        int category_id FK
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    attributes ||--|{ attribute_values : "has many"
    attributes {
        int id PK
        varchar name UK
        varchar label
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    attribute_values ||--|{ sku_attribute_values : "has many"
    attribute_values {
        int id PK
        int attribute_id FK
        varchar value
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    skus ||--|{ sku_attribute_values : "has many"
    skus ||--o{ inventory_adjustments : "stock history"
    skus {
        int id PK
        int product_id FK
        varchar sku_code UK
        varchar barcode UK
        numeric price
        numeric compare_at_price
        int stock
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    sku_attribute_values {
        int sku_id PK,FK
        int attribute_value_id PK,FK
    }
    inventory_adjustments {
        int id PK
        int sku_id FK
        int quantity_delta
        int quantity_before
        int quantity_after
        varchar reason
        int adjusted_by_id FK
        int adjusted_by_admin_id FK
        timestamptz created_at
    }
```

## 各實體的中文說明

### 使用者與驗證

| 實體（資料表） | 中文名稱 | 說明 |
|---|---|---|
| `users` | 使用者 | 前台會員主檔。記錄登入帳密、角色（預設 `user`）與啟用狀態；保留未來擴充 email 驗證、密碼重設、帳號鎖定等認證強化功能的依據。 |
| `admins` | 管理員 | 後台管理員主檔（與 `users` 身份隔離）。記錄管理員登入帳密與啟用狀態，不提供公開註冊，須透過受控 CLI 建立。 |
| `refresh_tokens` | 更新令牌 | 登入後核發的更新令牌，**只存 SHA-256 雜湊、不存原文**。支援 rotation（每次 refresh 舊的立即撤銷）、**replay detection**（若重複使用已撤銷的 token，則一次性撤銷該使用者所有 refresh token）。目前為 7 天有效期。 |
| `items` | 商品範例 | 原始工程用來展示 CRUD／快取的示範資料表，**非真正業務實體**，未來可能移除。不參與 catalog 或使用者流程。 |

### 商品目錄（catalog）

| 實體（資料表） | 中文名稱 | 說明 |
|---|---|---|
| `categories` | 分類 | 商品的多階層分類樹（parent/children self-reference），例如「服飾 → 男裝 → 上衣」。`is_active` 控制是否在對外 API 顯示。 |
| `products` | 商品 | 商品主檔。包含名稱、描述、品牌、所屬分類與啟用狀態。**不直接記錄價格或庫存**，價格與庫存都在 `skus`。一個 product 通常對應多個 SKU（如不同顏色／尺寸／材質）。 |
| `skus` | SKU（存貨單位） | 商品的最小銷售單位。包含獨一無二的 `sku_code`、`barcode`、`price`、`compare_at_price`（原價／促銷對照價）、`stock`（庫存數量）、`is_active`。所有下單／庫存管理都以 SKU 為基礎。 |
| `attributes` | 規格屬性定義 | 定義「有哪些種類的規格」，例如「顏色、尺寸、材質」。`name` 為程式內部使用的英文 key（`color`、`size`、`material`），`label` 為對外顯示的中文名稱（「顏色」、「尺寸」、「材質」）。 |
| `attribute_values` | 規格屬性值 | 對應 `attributes` 的具體值，例如「紅」、「M」、「純棉」。`attribute_id + value` 必須唯一，避免同一屬性出現重複值。 |
| `sku_attribute_values` | SKU／屬性組合 | 定義一個 SKU 有哪些屬性值。例如 `SKU-001-M-黑` = `color:黑` + `size:M`。此表決定商品詳情頁面要不要顯示選項、報價是否正確。屬於多對多關聯（SKU ↔ attribute_value）。 |
| `inventory_adjustments` | 庫存異動 | 記錄 SKU 庫存的每次人工調整，包括調整量、前後數量、原因與操作者；SKU 刪除時異動紀錄連帶刪除，使用者或管理員刪除時操作者欄位設為空。 |

### 關聯摘要

| 關係 | 方向 | 說明 |
|---|---|---|
| `users` → `refresh_tokens` | 一對多 | 一位使用者可以有很多更新令牌（不同裝置／ session）。 |
| `admins` → `inventory_adjustments` | 一對多（nullable） | 後台管理員執行的庫存異動紀錄歸屬（`adjusted_by_admin_id`，管理員刪除時設為 null）。 |
| `users` → `inventory_adjustments` | 一對多（nullable） | 舊版庫存異動操作者欄位（`adjusted_by_id`，保留相容性；新異動改由 `adjusted_by_admin_id` 記錄）。 |
| `categories` → `categories` | 一對多（self-reference） | 父母與子分類遞迴關聯。 |
| `categories` → `products` | 一對多 | 一個分類底下可以有很多商品。 |
| `products` → `skus` | 一對多 | 一個商品有多個 SKU。SKU 由 product 關聯而來，刪除 product 時連帶刪除其 SKU（delete-orphan cascade）。 |
| `attributes` → `attribute_values` | 一對多 | 一種屬性有很多可選值。 |
| `skus` → `sku_attribute_values` | 一對多 | 一個 SKU 對應多個屬性值。 |
| `attribute_values` → `sku_attribute_values` | 一對多 | 一個屬性值可被很多 SKU 使用。 |
| `skus` → `inventory_adjustments` | 一對多 | 一個 SKU 可有多筆庫存調整歷史。 |

