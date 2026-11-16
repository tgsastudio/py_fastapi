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
    "Request body validation failed.",
    example=validation_error_example(
        location="body",
        field="name",
        error_type="string_too_short",
        message="String should have at least 1 character",
        input_value="",
    ),
)
QUERY_VALIDATION_RESPONSE = error_response(
    "Query parameter validation failed.",
    example=validation_error_example(
        location="query",
        field="limit",
        error_type="less_than_equal",
        message="Input should be less than or equal to 200",
        input_value=500,
    ),
)
PATH_VALIDATION_RESPONSE = error_response(
    "Path parameter validation failed.",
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
    "Path or request body validation failed.",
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
    "Item does not exist.",
    example=error_example("not_found", "Item not found"),
)


@router.post(
    "",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an item",
    description=(
        "Create a demo item and invalidate the cached item list.\n\n"
        "This endpoint is intentionally public; it demonstrates the CRUD and "
        "cache-invalidation flow."
    ),
    response_description="The created item.",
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
    summary="List items",
    description=(
        "Return a paginated list of items.\n\n"
        "* `limit` defaults to 50 and is capped at 200.\n"
        "* Responses are cached in Redis for 60 seconds per page."
    ),
    response_description="A page of items.",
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
    summary="Get an item",
    description=(
        "Return one item by ID. The result is cached in Redis for 60 seconds."
    ),
    response_description="The requested item.",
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
    summary="Replace an item",
    description=(
        "Replace an existing item with the supplied values.\n\n"
        "This is a full replacement: an omitted `description` becomes an empty "
        "string."
    ),
    response_description="The updated item.",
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
    summary="Delete an item",
    description="Delete an item and invalidate its cache.",
    response_description="Item deleted.",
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
