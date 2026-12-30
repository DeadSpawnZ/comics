"""What a publishing's series type says about its editions' format: the choices of
Publishing.series_type and Edition.format, the format a new edition starts with, and the formats a
collected line (a TPB series, an omnibus...) cannot have.

The rules live here only; comics.models.catalog applies them when a publishing or an edition is
validated and saved. This module knows no models, so catalog can import it."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db.models import TextChoices
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext


class SeriesTypeChoices(TextChoices):
    """What kind of line a publishing is (modelled on Metron's series type), as
    Publishing.SeriesTypeChoices. Periodical types are single issues; collected types reprint them,
    so a collected line may share title, year, series and language with the periodical one (e.g. a
    TPB line of a 1996 crossover).

    The labels are deliberately not translatable: this is collector jargon (TPB, one-shot, omnibus)
    that reads best in English in every language."""

    # Periodical.
    ONGOING = "ongoing", "Ongoing series"
    LIMITED = "limited", "Limited series"
    ONE_SHOT = "one_shot", "One-shot"
    ANNUAL = "annual", "Annual"
    MAGAZINE = "magazine", "Magazine"
    # Collected.
    TRADE_PAPERBACK = "trade_paperback", "Trade paperback"
    HARDCOVER = "hardcover", "Hardcover"
    OMNIBUS = "omnibus", "Omnibus"
    GRAPHIC_NOVEL = "graphic_novel", "Graphic novel"


class FormatChoices(TextChoices):
    """The physical format of an edition, as Edition.FormatChoices."""

    SINGLE_ISSUE = "single_issue", _("Single issue")
    PRESTIGE = "prestige", _("Prestige")
    TRADE_PAPERBACK = "trade_paperback", _("TPB - Trade Paperback")
    HARDCOVER = "hardcover", _("HC - Hardcover")
    ASHCAN = "ashcan", _("Ashcan")
    DIGITAL = "digital", _("Digital")
    MAGAZINE = "magazine", _("Magazine")


# Every periodical type is one line: an ongoing and a limited series of the same title, year, series
# and language are duplicates. Each collected type is a line of its own.
PERIODICAL_SERIES_TYPES = (
    SeriesTypeChoices.ONGOING,
    SeriesTypeChoices.LIMITED,
    SeriesTypeChoices.ONE_SHOT,
    SeriesTypeChoices.ANNUAL,
    SeriesTypeChoices.MAGAZINE,
)
COLLECTED_SERIES_TYPES = tuple(kind for kind in SeriesTypeChoices if kind not in PERIODICAL_SERIES_TYPES)

# The format proposed for a new edition (Publishing.default_format). Every series type needs one.
DEFAULT_FORMATS = {
    SeriesTypeChoices.ONGOING: FormatChoices.SINGLE_ISSUE,
    SeriesTypeChoices.LIMITED: FormatChoices.SINGLE_ISSUE,
    SeriesTypeChoices.ONE_SHOT: FormatChoices.SINGLE_ISSUE,
    SeriesTypeChoices.ANNUAL: FormatChoices.SINGLE_ISSUE,
    SeriesTypeChoices.MAGAZINE: FormatChoices.MAGAZINE,
    SeriesTypeChoices.TRADE_PAPERBACK: FormatChoices.TRADE_PAPERBACK,
    SeriesTypeChoices.HARDCOVER: FormatChoices.HARDCOVER,
    SeriesTypeChoices.OMNIBUS: FormatChoices.HARDCOVER,
    SeriesTypeChoices.GRAPHIC_NOVEL: FormatChoices.TRADE_PAPERBACK,
}

# The formats of a periodical, which a collected line cannot have. The opposite is allowed: a
# periodical publishing may hold a TPB or a hardcover.
PERIODICAL_FORMATS = (
    FormatChoices.SINGLE_ISSUE,
    FormatChoices.PRESTIGE,
    FormatChoices.ASHCAN,
    FormatChoices.MAGAZINE,
)


def validate_edition_format(series_type: str, edition_format: str) -> None:
    """Refuse, on `format`, an edition in a periodical format in a publishing of a collected type."""
    if series_type in COLLECTED_SERIES_TYPES and edition_format in PERIODICAL_FORMATS:
        message = _(
            "“%(series_type)s” publishings cannot have “%(format)s” editions: change the format or choose "
            "another publishing."
        )
        labels = {
            "series_type": SeriesTypeChoices(series_type).label,
            "format": FormatChoices(edition_format).label,
        }
        raise ValidationError({"format": ValidationError(message, code="format_not_allowed", params=labels)})


def validate_series_type(series_type: str, periodical_editions: int) -> None:
    """Refuse, on `series_type`, a collected type for a publishing with `periodical_editions`
    editions in a periodical format."""
    if series_type in COLLECTED_SERIES_TYPES and periodical_editions:
        message = ngettext(
            "%(count)d edition of this publishing has a format “%(series_type)s” publishings cannot have: "
            "change its format first.",
            "%(count)d editions of this publishing have a format “%(series_type)s” publishings cannot have: "
            "change their format first.",
            periodical_editions,
        )
        params = {"series_type": SeriesTypeChoices(series_type).label, "count": periodical_editions}
        raise ValidationError({"series_type": ValidationError(message, code="format_not_allowed", params=params)})
