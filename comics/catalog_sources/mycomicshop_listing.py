"""MyComicShop listings other than a series page: the results of a text search ("Spawn 265") and a
results page the user saved from the browser and uploads (the way in when the site refuses Comi's
requests).

Both have the structure of a series page, but may list variants of several series and only some of
each one's, so they are read as one *partial* McsSeries per series (TID). The point of a listing is
not loading a whole, possibly huge, series: nothing here, nor what is built from a partial series,
asks for the series page.

A saved page is untrusted: it is only parsed, never stored, cached or shown, and the client sends it
again with every request that needs it."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field, replace
from typing import Any

from bs4 import BeautifulSoup, ParserRejectedMarkup, Tag
from django.core.cache import cache
from django.utils.translation import gettext as _

from .errors import InvalidLookup, NotFound
from .mycomicshop import (
    KEY,
    NAME,
    SERIES_CACHE_SECONDS,
    McsSeries,
    build_series,
    download_results,
    item_ivid,
    item_series,
    no_results_error,
    result_items,
    search_url,
)


@dataclass(frozen=True)
class ListingLookup:
    """Where a listing is read from: the search text `query` or the HTML of a saved `page`, exactly
    one of them (comics.forms.catalog_lookup builds it). Where a listing is optional, None stands
    for the series page of the TID that comes with it."""

    query: str = ""
    page: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if bool(self.query) == bool(self.page):
            raise ValueError("A listing is either a search or a saved page.")

    @property
    def url(self) -> str:
        """The search in MyComicShop; "" for a saved page, which does not say where it comes from."""
        return search_url(self.query) if self.query else ""


def read_listing(lookup: ListingLookup) -> list[McsSeries]:
    """The series of a listing, in page order, each with the variants listed. Never empty: raises
    NotFound for a search without results, InvalidLookup for a page without them, and the errors of
    downloading a search."""
    return search(lookup.query) if lookup.query else _read_page(lookup.page)


def listed_series(lookup: ListingLookup, tid: int) -> McsSeries:
    """The series `tid` of a listing, with the variants listed there."""
    series = next((item for item in read_listing(lookup) if item.tid == tid), None)
    if series is None:
        raise NotFound(_("The %(source)s results do not list the series %(id)s.") % {"source": NAME, "id": tid})
    return series


def fetch_listed_issue(ivid: int, tid: int | None, lookup: ListingLookup) -> dict[str, Any]:
    """As mycomicshop.fetch_issue, for a variant of a listing; `tid` (optional: an IVID is unique)
    limits it to that series."""
    listing = [listed_series(lookup, tid)] if tid else read_listing(lookup)
    for series in listing:
        for variant in series.variants:
            if variant.ivid == ivid:
                return {"series": series, "variant": variant}
    raise NotFound(_("%(source)s has no issue with the id %(id)s.") % {"source": NAME, "id": ivid})


def search(query: str) -> list[McsSeries]:
    """The first page of results of searching `query`, cached for an hour (ignoring case)."""
    # Hashed: a cache key cannot hold any text (spaces, length).
    digest = hashlib.sha256(query.casefold().encode()).hexdigest()
    cache_key = f"catalog:{KEY}:search:{digest}"
    listing = cache.get(cache_key)
    if listing is not None:
        return listing
    url = search_url(query)
    not_found = _("%(source)s has no results for “%(query)s”.") % {"source": NAME, "query": query}
    page = download_results(url, not_found)
    listing = parse_listing(page)
    if not listing:
        raise no_results_error(page, url, not_found)
    cache.set(cache_key, listing, SERIES_CACHE_SECONDS)
    return listing


def _read_page(page: str) -> list[McsSeries]:
    try:
        listing = parse_listing(page)
    except ParserRejectedMarkup:
        listing = []
    if not listing:
        raise InvalidLookup(
            _("The file has no %(source)s results. Save the results page from your browser as HTML and upload it.")
            % {"source": NAME}
        )
    return listing


def parse_listing(page: str) -> list[McsSeries]:
    """One partial McsSeries per series of a results page, in page order. The items of each one are
    read on their own, so only variants of the same series help each other's names. An item without
    a TID link is grouped by its title, and an IVID listed twice counts once."""
    groups: dict[tuple[int | None, str], list[Tag]] = {}
    seen: set[int | None] = set()
    for item in result_items(BeautifulSoup(page, "html.parser")):
        ivid = item_ivid(item)
        if ivid in seen:
            continue
        seen.add(ivid)
        tid, title = item_series(item)
        groups.setdefault((tid, "" if tid else title), []).append(item)
    return [replace(build_series(items, title), partial=True) for (_tid, title), items in groups.items()]
