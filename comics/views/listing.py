"""List settings and pagination shared by the paginated pages (Gestión catalogues, collections, hunt,
Collectables): how many rows a page shows, how many of the latest additions the "Recently added" block
lists before them, and the page of a list with its elided page range."""

from __future__ import annotations

from typing import Any

from django.core.paginator import Paginator
from django.db.models import Model, QuerySet
from django.http import HttpRequest

PAGE_SIZE = 25
RECENT_COUNT = 5  # latest additions the read-only Comics module lists before the A-Z catalog
RECENT_COUNT_LONG = 10  # the same in the Gestión lists, where additions often come in bulk


def page_context(request: HttpRequest, objects: QuerySet[Model], per_page: int = PAGE_SIZE) -> dict[str, Any]:
    """The requested `page` of `objects` (already filtered and ordered), `per_page` rows to a page, and
    its elided page range (one page on each side of the current one and at each end)."""
    page_obj = Paginator(objects, per_page).get_page(request.GET.get("page"))
    return {
        "page_obj": page_obj,
        "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
    }
