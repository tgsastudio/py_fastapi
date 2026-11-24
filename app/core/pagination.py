from typing import Annotated, Generic, TypeVar

from fastapi import Depends, Query
from pydantic import BaseModel, Field

T = TypeVar("T")


class PageParams(BaseModel):
    limit: int = Field(
        default=50,
        ge=1,
        le=200,
        description="最多回傳的項目數。",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="要跳過的項目數。",
    )


def page_params(
    limit: Annotated[
        int,
        Query(ge=1, le=200, description="最多回傳的項目數。"),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, description="要跳過的項目數。"),
    ] = 0,
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(page_params)]


class Page(BaseModel, Generic[T]):
    items: list[T] = Field(description="本頁的項目。")
    total: int = Field(ge=0, description="符合條件的項目總數。")
    limit: int = Field(ge=1, description="本回應使用的每頁項目數。")
    offset: int = Field(ge=0, description="本回應使用的位移數。")
