"""Why a catalogue lookup or a cover download failed, as messages for the user.

Every error carries a translated, user-facing `message` and the HTTP status the Gestión endpoint
answers with. Messages never include URLs, query strings or headers: the Comic Vine key travels in
the query string and the Metron credentials in a header, so neither may reach a page or a log."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _


class CatalogError(Exception):
    status = 502

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message

    def as_dict(self) -> dict[str, Any]:
        """The JSON body the Gestión endpoints answer with."""
        return {"error": self.message}


class NotConfigured(CatalogError):  # noqa: N818
    """The source has no credentials in the settings."""

    status = 503


class NotFound(CatalogError):  # noqa: N818
    status = 404


class AuthFailed(CatalogError):  # noqa: N818
    """The source rejected the credentials."""

    status = 502


class RateLimited(CatalogError):  # noqa: N818
    """The source (or our own limit, see comics.catalog_sources.http.throttle) asks to slow down."""

    status = 429


class Unavailable(CatalogError):  # noqa: N818
    """Timeout, connection error or server error at the source."""

    status = 504


class Blocked(Unavailable):
    """MyComicShop answered with its anti-bot challenge (or a 401/403). `url` is the page the user can
    open in the browser, save and upload instead; it is one of its public search URLs, built by
    comics.catalog_sources.mycomicshop, never one the site answered with."""

    def __init__(self, message: str, url: str) -> None:
        super().__init__(message)
        self.url = url

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "blocked": True, "url": self.url}


class BadResponse(CatalogError):  # noqa: N818
    """The source answered something we cannot read (not JSON, too large, unexpected shape)."""

    status = 502


class InvalidLookup(CatalogError):  # noqa: N818
    """The request lacks something the source needs (MyComicShop's series id), or the page uploaded
    with it has no results."""

    status = 400


class InvalidSelection(CatalogError):  # noqa: N818
    """The variants picked for an import batch cannot make one (none, too many, a number Comi rejects)."""

    status = 400


class Conflict(CatalogError):  # noqa: N818
    """The change clashes with what Comi already has (e.g. a MyComicShop ID held by another edition)."""

    status = 409


def series_required_message(source: str) -> str:
    return _("%(source)s also needs the series id.") % {"source": source}


class CoverRejected(CatalogError):  # noqa: N818
    """A cover URL that is not allowed, or a download that is not an acceptable picture."""

    status = 400
