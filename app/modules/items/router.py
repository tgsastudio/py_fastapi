from fastapi import APIRouter, Response, status

from app.api.deps import RedisDep, SessionDep
from app.api.schemas import (
    error_example,
    error_response,
    validation_error_example,
)
from app.core.exceptions import NotFoundError
from app.core.pagination import Page, PageParamsDep
from app.modules.items import service as item_service
from app.modules.items.schemas import ItemCreate, ItemRead

router = APIRouter(prefix="/items", tags=["items"])

BODY_VALIDATION_RESPONSE = error_response(
    "請求內容驗證失敗。",
    example=validation_error_example(
        location="body",
        field="name",
        error_type="string_too_short",
        message="String should have at least 1 character",
        input_value="",
    ),
)
QUERY_VALIDATION_RESPONSE = error_response(
    "查詢參數驗證失敗。",
    example=validation_error_example(
        location="query",
        field="limit",
        error_type="less_than_equal",
        message="Input should be less than or equal to 200",
        input_value=500,
    ),
)
PATH_VALIDATION_RESPONSE = error_response(
    "路徑參數驗證失敗。",
    example=validation_error_example(
        location="path",
        field="item_id",
        error_type="int_parsing",
        message=(
            "Input should be a valid integer, unable to parse string as an integer"
        ),
        input_value="abc",
    ),
)
UPDATE_VALIDATION_RESPONSE = error_response(
    "路徑或請求內容驗證失敗。",
    example=error_example(
        "validation_error",
        "Request validation failed",
        [
            {
                "type": "int_parsing",
                "loc": ["path", "item_id"],
                "msg": (
                    "Input should be a valid integer, unable to parse string as an "
                    "integer"
                ),
                "input": "abc",
            },
            {
                "type": "string_too_short",
                "loc": ["body", "name"],
                "msg": "String should have at least 1 character",
                "input": "",
            },
        ],
    ),
)
NOT_FOUND_RESPONSE = error_response(
    "項目不存在。",
    example=error_example("not_found", "Item not found"),
)


@router.post(
    "",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="建立項目",
    description=(
        "建立一個示範項目，並使項目列表快取失效。\n\n"
        "此端點刻意開放且不需認證，用於示範 CRUD 與快取失效流程。"
    ),
    response_description="已建立的項目。",
    operation_id="items_create",
    responses={422: BODY_VALIDATION_RESPONSE},
)
async def create_item(
    item: ItemCreate,
    db: SessionDep,
    redis: RedisDep,
) -> ItemRead:
    return await item_service.create_item(db, redis, item)


@router.get(
    "",
    response_model=Page[ItemRead],
    summary="取得項目列表",
    description=(
        "回傳分頁的項目列表。\n\n"
        "* `limit` 預設 50，最大 200。\n"
        "* 每頁結果於 Redis 快取 60 秒。"
    ),
    response_description="一頁項目資料。",
    operation_id="items_list",
    responses={422: QUERY_VALIDATION_RESPONSE},
)
async def list_items(
    db: SessionDep,
    redis: RedisDep,
    page: PageParamsDep,
) -> Page[ItemRead]:
    return await item_service.list_items(db, redis, page)


@router.get(
    "/{item_id}",
    response_model=ItemRead,
    summary="取得單一項目",
    description=("依 ID 回傳單一項目。結果於 Redis 快取 60 秒。"),
    response_description="指定的項目。",
    operation_id="items_get",
    responses={
        404: NOT_FOUND_RESPONSE,
        422: PATH_VALIDATION_RESPONSE,
    },
)
async def get_item(
    item_id: int,
    db: SessionDep,
    redis: RedisDep,
) -> ItemRead:
    item = await item_service.get_item(db, redis, item_id)
    if item is None:
        raise NotFoundError("Item not found")
    return item


@router.put(
    "/{item_id}",
    response_model=ItemRead,
    summary="完整取代項目",
    description=(
        "以提供的內容完整取代既有項目。\n\n"
        "此為完整取代：未提供的 `description` 會變為空字串。"
    ),
    response_description="更新後的項目。",
    operation_id="items_update",
    responses={
        404: NOT_FOUND_RESPONSE,
        422: UPDATE_VALIDATION_RESPONSE,
    },
)
async def update_item(
    item_id: int,
    item: ItemCreate,
    db: SessionDep,
    redis: RedisDep,
) -> ItemRead:
    updated_item = await item_service.update_item(db, redis, item_id, item)
    if updated_item is None:
        raise NotFoundError("Item not found")
    return updated_item


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="刪除項目",
    description="刪除項目並使快取失效。",
    response_description="項目已刪除。",
    operation_id="items_delete",
    responses={
        404: NOT_FOUND_RESPONSE,
        422: PATH_VALIDATION_RESPONSE,
    },
)
async def delete_item(
    item_id: int,
    db: SessionDep,
    redis: RedisDep,
) -> Response:
    deleted = await item_service.delete_item(db, redis, item_id)
    if not deleted:
        raise NotFoundError("Item not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
