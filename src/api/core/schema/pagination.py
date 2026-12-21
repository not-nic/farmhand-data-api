"""
Module containing generic pagination pydantic models.
"""

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Query


class PaginationParams(BaseModel):
    """
    Pydantic model for offset and limit query parameters.
    """

    limit: int = Field(default=25, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

    model_config = ConfigDict(extra="forbid")


class Page[T](BaseModel):
    """
    Pydantic response model for a single page of items.
    """

    items: list[T]
    total: int
    limit: int
    offset: int

    def map[U](self, convert: Callable[[T], U]) -> Page[U]:
        """
        Return a copy of this page with each item converted, keeping its total, limit and offset.

        :param convert: (Callable[[T], U]) function converting one item
        :return: (Page[U]) the page of converted items
        """
        return Page(
            items=[convert(item) for item in self.items],
            total=self.total,
            limit=self.limit,
            offset=self.offset,
        )


def paginate(query: Query, params: PaginationParams) -> Page[Any]:
    """
    Count every row of an ordered query, then return the page of rows the params select.

    :param query: (Query) the filtered and ordered query to page through
    :param params: (PaginationParams) the limit and offset to apply
    :return: (Page[Any]) the page of rows and the total row count
    """
    return Page(
        items=query.offset(params.offset).limit(params.limit).all(),
        total=query.order_by(None).count(),
        limit=params.limit,
        offset=params.offset,
    )
