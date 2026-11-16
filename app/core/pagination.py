from typing import Annotated, Generic, TypeVar

from fastapi import Depends, Query
from pydantic import BaseModel, Field

T = TypeVar("T")


class PageParams(BaseModel):
    limit: int = Field(
        default=50,
        ge=1,
        le=200,
        description="Maximum number of items to return.",
    )
    offset: int = Field(
        default=0,
        ge=0,
        description="Number of items to skip.",
    )


def page_params(
    limit: Annotated[
        int,
        Query(ge=1, le=200, description="Maximum number of items to return."),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, description="Number of items to skip."),
    ] = 0,
) -> PageParams:
    return PageParams(limit=limit, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(page_params)]


class Page(BaseModel, Generic[T]):
    items: list[T] = Field(description="Items in this page.")
    total: int = Field(description="Total number of matching items.")
    limit: int = Field(description="Page size used for this response.")
    offset: int = Field(description="Offset used for this response.")
