from typing import Annotated

from pydantic import BaseModel, Field


class PaginatedResponse[T](BaseModel):
    """
    Generic paginated list wrapper returned by all list endpoints.

    Used across CM, FO, indices, and pipeline routers.  The ``items``
    type is determined by the ``T`` type parameter at the call site so
    that generated clients (Orval, openapi-generator, etc.) produce a
    strongly-typed response per endpoint.

    ``page`` is 1-indexed.  ``size`` is the number of items requested per
    page (the endpoint may return fewer on the last page).  ``total`` is
    the total number of items matching the query across all pages.
    ``pages`` is derived as ``ceil(total / size)``.
    """

    items: Annotated[
        list[T],
        Field(
            description="List of items for the current page.",
        ),
    ]
    total: Annotated[
        int,
        Field(
            description="Total number of items matching the query across all pages.",
            ge=0,
            examples=[0, 42, 15000],
        ),
    ]
    page: Annotated[
        int,
        Field(
            description="Current page number (1-indexed).",
            ge=1,
            examples=[1, 3],
        ),
    ]
    size: Annotated[
        int,
        Field(
            description="Number of items requested per page.",
            ge=1,
            le=500,
            examples=[20, 100],
        ),
    ]
    pages: Annotated[
        int,
        Field(
            description="Total number of pages (``ceil(total / size)``).",
            ge=0,
            examples=[0, 5, 150],
        ),
    ]


class ErrorResponse(BaseModel):
    """
    Standard error payload returned by the API on 4xx/5xx responses.

    The ``detail`` field contains a human-readable message suitable for
    display in the UI or logs.  ``error_code`` is an optional machine-
    readable identifier (e.g. ``"NOT_FOUND"``, ``"DUPLICATE_TRIGGER"``,
    ``"INVALID_DATE"``) that clients can use for programmatic branching.
    """

    detail: Annotated[
        str,
        Field(
            description="Human-readable error message.",
            examples=[
                "Not a trading day",
                "Pipeline already in progress for this date",
            ],
        ),
    ]
    error_code: Annotated[
        str | None,
        Field(
            default=None,
            description=(
                "Optional machine-readable error code for programmatic handling "
                "(e.g. ``NOT_FOUND``, ``DUPLICATE_TRIGGER``, ``INVALID_DATE``)."
            ),
            examples=["NOT_FOUND", "DUPLICATE_TRIGGER"],
        ),
    ] = None
