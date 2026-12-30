"""Comics module pages that show the catalog from the point of view of the signed-in user:
what they own and what they are missing. Editing these records belongs to Gestión."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import prefetch_related_objects
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from comics.models import (
    CollectedIssue,
    Collection,
    Connecting,
    ConnectingPiece,
    Edition,
    ReadingArc,
    WantedEdition,
    issue_previews,
)
from comics.views.listing import RECENT_COUNT
from comics.views.manage_editions import edition_catalog_context, sibling_editions_of
from comics.views.utils import safe_next_url

COVER_STRIP_SIZE = 6
ENTRY_FILTERS = ("all", "owned", "missing")


def _percent(part: int, total: int) -> int:
    return round(part * 100 / total) if total else 0


@login_required
def arc_list(request: HttpRequest) -> HttpResponse:
    cards = []
    for arc in ReadingArc.objects.all():
        entries = arc.entries_with_ownership(request.user)
        owned = sum(1 for entry in entries if entry.owned)
        cards.append(
            {
                "arc": arc,
                "total": len(entries),
                "owned": owned,
                "percent": _percent(owned, len(entries)),
                "covers": [entry for entry in entries if entry.cover_url][:COVER_STRIP_SIZE],
            }
        )
    return render(request, "my_comics/arc_list.html", {"cards": cards})


@login_required
def arc_detail(request: HttpRequest, pk: int) -> HttpResponse:
    arc = get_object_or_404(ReadingArc, pk=pk)
    entries = arc.entries_with_ownership(request.user)
    owned = sum(1 for entry in entries if entry.owned)

    selected = request.GET.get("show", "all")
    if selected not in ENTRY_FILTERS:
        selected = "all"
    if selected == "owned":
        shown = [entry for entry in entries if entry.owned]
    elif selected == "missing":
        shown = [entry for entry in entries if not entry.owned]
    else:
        shown = entries

    return render(
        request,
        "my_comics/arc_detail.html",
        {
            "arc": arc,
            "entries": shown,
            "total": len(entries),
            "owned": owned,
            "missing": len(entries) - owned,
            "percent": _percent(owned, len(entries)),
            "selected": selected,
        },
    )


def _connecting_summary(connecting: Connecting, user: User) -> dict[str, Any]:
    grid = connecting.ownership_grid(user)
    pieces = [piece for row in grid for piece in row if piece]
    owned = sum(1 for piece in pieces if piece.owned)
    return {
        "connecting": connecting,
        "grid": grid,
        "pieces": pieces,
        "total": len(pieces),
        "owned": owned,
        "percent": _percent(owned, len(pieces)),
    }


@login_required
def connecting_list(request: HttpRequest) -> HttpResponse:
    cards = [_connecting_summary(connecting, request.user) for connecting in Connecting.objects.order_by("name")]
    return render(request, "my_comics/connecting_list.html", {"cards": cards})


def _flag_hunted_pieces(pieces: list[ConnectingPiece], user: User) -> None:
    """Flag each piece with `wanted` (whether `user` hunts its edition), in one query for all of them.
    Only the detail page offers the hunt toggle, so the list page does not pay for this query."""
    wanted_ids = WantedEdition.objects.edition_ids_wanted_by(user, [piece.edition_id for piece in pieces])
    for piece in pieces:
        piece.wanted = piece.edition_id in wanted_ids


@login_required
def connecting_detail(request: HttpRequest, pk: int) -> HttpResponse:
    summary = _connecting_summary(get_object_or_404(Connecting, pk=pk), request.user)
    pieces = summary["pieces"]
    # Edition.__str__ (cell titles, missing list) reads the publishing's editorials: load them for every
    # piece at once. Done here and not in Connecting.grid() so the list page, which never prints an
    # edition, does not get one extra query per connecting.
    prefetch_related_objects([piece.edition for piece in pieces], "publishing__editorials")
    _flag_hunted_pieces(pieces, request.user)
    summary["missing_pieces"] = [piece for piece in pieces if not piece.owned]
    summary["hunted"] = sum(1 for piece in summary["missing_pieces"] if piece.wanted)
    return render(request, "my_comics/connecting_detail.html", summary)


def owned_counts(user: User, edition_ids: Iterable[int]) -> dict[int, int]:
    """{edition_id: number of copies `user` owns} for the given editions."""
    counts = {}
    for edition_id in (
        Collection.objects.owned_by(user).filter(edition_id__in=edition_ids).values_list("edition_id", flat=True)
    ):
        counts[edition_id] = counts.get(edition_id, 0) + 1
    return counts


@login_required
def edition_list(request: HttpRequest) -> HttpResponse:
    """Read-only edition catalog with the same filters as Gestión (the latest RECENT_COUNT additions
    first on the unfiltered first page), flagged with what the user owns and hunts."""
    context = edition_catalog_context(request, recent_count=RECENT_COUNT)
    editions = [*context["recent"], *context["page_obj"]]
    edition_ids = list({edition.id for edition in editions})
    counts = owned_counts(request.user, edition_ids)
    wanted_ids = WantedEdition.objects.edition_ids_wanted_by(request.user, edition_ids)
    for edition in editions:
        edition.owned_count = counts.get(edition.id, 0)
        edition.wanted = edition.id in wanted_ids
    return render(request, "my_comics/edition_list.html", context)


def _collected_with_previews(edition: Edition) -> list[CollectedIssue]:
    """The entries of a compilation in reading order (empty for a single issue), each with the
    `preview` of its issue: cover and release date of its main edition, None without editions."""
    entries = list(edition.collected_entries.select_related("issue__publishing").order_by("order"))
    previews = issue_previews(entry.issue_id for entry in entries)
    for entry in entries:
        entry.preview = previews.get(entry.issue_id)
    return entries


@login_required
def edition_detail(request: HttpRequest, pk: int) -> HttpResponse:
    edition = get_object_or_404(Edition.objects.select_related("publishing", "issue__publishing"), pk=pk)
    siblings = sibling_editions_of(edition)
    owned_ids = set(owned_counts(request.user, [edition.id] + [sibling.id for sibling in siblings]))
    for sibling in siblings:
        sibling.owned = sibling.id in owned_ids
    copies = (
        Collection.objects.owned_by(request.user)
        .filter(edition=edition)
        .select_related("participant")
        .order_by("trade_date")
    )
    return render(
        request,
        "my_comics/edition_detail.html",
        {
            "edition": edition,
            "back_url": safe_next_url(request, reverse("comics_editions")),
            "copies": copies,
            "is_wanted": WantedEdition.objects.active().filter(collector=request.user, edition=edition).exists(),
            "cover_artists": edition.cover_artists.order_by("name"),
            "collected": _collected_with_previews(edition),
            "sibling_editions": siblings,
            "sibling_groups": Edition.group_by_cover_kind(siblings),
            "linked_elsewhere": bool(
                edition.issue_id
                and (
                    edition.issue.publishing_id != edition.publishing_id
                    or edition.issue.number != edition.number.strip()
                )
            ),
        },
    )
