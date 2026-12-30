"""The main edition of an issue: the one whose cover represents it wherever the issue is shown
without a particular edition (reading arcs, compilations).

It is computed on every read, unless Gestión or the admin chose one (Issue.main_edition), which wins
while it still belongs to the issue. The automatic order, only among the issue's own editions:

1. the plain A cover: variant A, 1st printing, regular cover (no ratio nor exclusive), in the
   issue's own publishing;
2. another regular 1st-printing cover, the ones in the issue's own publishing before the others;
3. the rest.

Ties go to the first one added. "First added" alone is not the rule because variants are often
catalogued before the A cover.

The rule lives here only; the functions that take several issues read them all with one query."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from django.db.models import F

from .catalog import Edition


@dataclass(frozen=True)
class IssuePreview:
    """What represents an issue in a list of issues (see issue_previews)."""

    cover_url: str | None
    release_date: date


def _automatic_rank(edition: Edition, publishing_id: int) -> tuple[int, int]:
    """Sort key of an edition in the automatic order of an issue of `publishing_id`."""
    is_own = edition.publishing_id == publishing_id
    if edition.printing != Edition.PrintingChoices.FIRST or edition.cover_kind != "regular":
        step = 3
    elif not is_own:
        step = 2
    elif edition.variant != "A":
        step = 1
    else:
        step = 0
    return step, edition.pk


def automatic_order(editions: Iterable[Edition], publishing_id: int) -> list[Edition]:
    """`editions` (all of one issue, whose publishing is `publishing_id`) in the automatic order,
    ignoring any manual choice: the first one is what the rule picks."""
    return sorted(editions, key=lambda edition: _automatic_rank(edition, publishing_id))


def editions_in_main_order(issue_ids: Iterable[int]) -> dict[int, list[Edition]]:
    """{issue id: its editions}, each list starting with the main edition (the manual choice, if any)
    and following the automatic order. Issues without editions are left out. One query."""
    editions = Edition.objects.filter(issue_id__in=set(issue_ids)).annotate(
        issue_publishing_id=F("issue__publishing_id"), chosen_edition_id=F("issue__main_edition_id")
    )
    by_issue: dict[int, list[Edition]] = {}
    for edition in editions:
        by_issue.setdefault(edition.issue_id, []).append(edition)
    for issue_editions in by_issue.values():
        # Only the issue's own editions are listed, so a choice that left the issue matches none.
        issue_editions.sort(
            key=lambda edition: (
                edition.pk != edition.chosen_edition_id,
                _automatic_rank(edition, edition.issue_publishing_id),
            )
        )
    return by_issue


def issue_previews(issue_ids: Iterable[int]) -> dict[int, IssuePreview]:
    """{issue id: its preview}: the release date of its main edition and the thumbnail URL of that
    edition or, if it has none, of the next edition in the same order that has one (None if none
    has). Issues without editions are left out. One query."""
    return {
        issue_id: IssuePreview(
            cover_url=next((edition.thumbnail.url for edition in editions if edition.thumbnail), None),
            release_date=editions[0].release_date,
        )
        for issue_id, editions in editions_in_main_order(issue_ids).items()
    }


def issue_covers(issue_ids: Iterable[int]) -> dict[int, str]:
    """{issue id: thumbnail URL}, the covers of issue_previews(). Issues without any thumbnail are
    left out. One query."""
    return {issue_id: preview.cover_url for issue_id, preview in issue_previews(issue_ids).items() if preview.cover_url}
