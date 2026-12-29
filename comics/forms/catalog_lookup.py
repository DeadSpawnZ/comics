"""What the import box and the MyComicShop series dialog ask the external catalogues for."""

from __future__ import annotations

import re
from typing import Any

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from ..catalog_sources import service as catalog_service
from ..catalog_sources.errors import series_required_message
from ..catalog_sources.http import MAX_HTML_BYTES, decode_html
from ..catalog_sources.mycomicshop_listing import ListingLookup
from ..catalog_sources.types import MAX_CATALOG_ID

CATALOG_ID_PATTERN = re.compile(r"^(?:4000-)?(\d{1,10})$")
SERIES_ID_PATTERN = re.compile(r"^\d{1,10}$")
MAX_QUERY_LENGTH = 100
ONE_LOOKUP_MESSAGE = _("Give one of these, and only one: the series ID, a search or a saved results page.")


def clean_series_id(value: str) -> int:
    """A catalogue's series id (MyComicShop's TID), as typed in the import box."""
    value = value.strip()
    number = int(value) if SERIES_ID_PATTERN.match(value) else 0
    if not 0 < number <= MAX_CATALOG_ID:
        raise ValidationError(_("Enter the series' number in the catalogue, e.g. 58451662."), code="invalid_series")
    return number


class SavedPageField(forms.FileField):
    """A web page saved from the browser, as text ("" when there is none). It is only decoded here:
    whether it has results is told by comics.catalog_sources.mycomicshop_listing."""

    MAX_BYTES = MAX_HTML_BYTES

    def to_python(self, data: Any) -> str:
        upload = super().to_python(data)
        if upload is None:
            return ""
        if upload.size > self.MAX_BYTES:
            raise ValidationError(
                _("The saved page is too large (maximum %(size)s MB).") % {"size": self.MAX_BYTES // (1024 * 1024)},
                code="too_large",
            )
        return decode_html(upload.read())


class ListingLookupForm(forms.Form):
    """The MyComicShop listing a request reads variants from: a search (`q`) or a saved page (`page`),
    not both. cleaned_data["listing"] is its ListingLookup, None when neither was sent."""

    q = forms.CharField(required=False, max_length=MAX_QUERY_LENGTH)
    page = SavedPageField(required=False)

    def clean_q(self) -> str:
        """The search with its spaces collapsed. An empty one is an error, not a missing one: taking
        it as missing would load the whole series instead."""
        query = " ".join(self.cleaned_data["q"].split())
        if not query and "q" in self.data:
            raise ValidationError(_("Enter the text to search for."), code="required")
        return query

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        query, page = cleaned.get("q", ""), cleaned.get("page", "")
        cleaned["listing"] = None
        if query and page:
            raise ValidationError(ONE_LOOKUP_MESSAGE, code="one_lookup")
        if query or page:
            cleaned["listing"] = ListingLookup(query=query, page=page)
        return cleaned


class CatalogLookupForm(ListingLookupForm):
    """What the import box asks a catalogue for: the source and the issue's id there (Comic Vine's
    "4000-" prefix, as its URLs show it, is accepted too), plus the series id for the catalogues
    whose issues are only reachable through their series (CatalogSource.requires_series:
    MyComicShop's IVID needs its TID), optional when the issue comes from a listing; the others
    ignore both."""

    source = forms.ChoiceField(choices=[(source.key, source.name) for source in catalog_service.SOURCES.values()])
    id = forms.CharField(max_length=20)
    # No max_length: only the sources that require a series validate it (clean), so whatever else
    # is sent with Metron or Comic Vine never makes their lookup fail.
    series = forms.CharField(required=False)

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        source = catalog_service.SOURCES.get(self.data.get("source") or "")
        if source is None or source.fetch_listed is None:
            del self.fields["q"], self.fields["page"]

    def clean_id(self) -> int:
        match = CATALOG_ID_PATTERN.match(self.cleaned_data["id"].strip())
        number = int(match.group(1)) if match else 0
        if not 0 < number <= MAX_CATALOG_ID:
            raise ValidationError(_("Enter the issue's number in the catalogue, e.g. 15439."), code="invalid_id")
        return number

    def clean(self) -> dict[str, Any]:
        """The series id as an int for the sources that require it (an error when it is not a number,
        or is missing and there is no listing); None for the others, whatever was sent."""
        cleaned = super().clean()
        source = catalog_service.SOURCES.get(cleaned.get("source") or "")
        value = (cleaned.get("series") or "").strip()
        cleaned["series"] = None
        if source is None or not source.requires_series:
            return cleaned
        if not value:
            if cleaned["listing"] is None:
                self.add_error("series", series_required_message(source.name))
            return cleaned
        try:
            cleaned["series"] = clean_series_id(value)
        except ValidationError as exc:
            self.add_error("series", exc)
        return cleaned


class CatalogSeriesForm(ListingLookupForm):
    """What MyComicShop's variants modal lists: exactly one of a series (`id`, its TID) or a listing."""

    id = forms.CharField(max_length=20, required=False)

    def clean_id(self) -> int | None:
        value = self.cleaned_data["id"]
        return clean_series_id(value) if value else None

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        if not self.errors and (cleaned["id"] is None) == (cleaned["listing"] is None):
            raise ValidationError(ONE_LOOKUP_MESSAGE, code="one_lookup")
        return cleaned


class MyComicShopLinkForm(forms.Form):
    """The edition and the MyComicShop cover (IVID) the variants modal links it to, and the cover's
    series (TID), stored on the edition's publishing when it has none yet (optional)."""

    edition = forms.IntegerField(min_value=1, error_messages={"required": _("Choose the edition to link.")})
    ivid = forms.IntegerField(
        min_value=1,
        max_value=MAX_CATALOG_ID,  # Edition.mycomicshop_id is a PositiveIntegerField
        error_messages={"required": _("The MyComicShop cover is missing.")},
    )
    tid = forms.IntegerField(min_value=1, max_value=MAX_CATALOG_ID, required=False)
