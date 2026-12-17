from __future__ import annotations

from collections.abc import Sequence

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db.models import (
    Case,
    IntegerField,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Value,
    When,
)
from django.db.models.functions import Cast
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from comics.decorators import admin_site_required
from comics.helper import parse_date_or_none, parse_id_or_none
from comics.models import Collection, Edition, Editorial, Publishing, Signature

# Four full rows of the eight-cover grid on wide screens (col-xl-eighth).
PAGE_LIMIT = 32


def _attach_sibling_editions(collections: Sequence[Collection], user: User) -> None:
    """Set `collection.sibling_editions`: the other editions of the same issue (variants, printings,
    foreign or anniversary editions), each flagged with `owned`. Two queries for the whole page."""
    issue_ids = {collection.edition.issue_id for collection in collections if collection.edition.issue_id}
    by_issue = {}
    if issue_ids:
        editions = (
            Edition.objects.filter(issue_id__in=issue_ids)
            .select_related("publishing")
            .order_by("release_date", "publishing__publishing_title", "number", "variant", "printing")
        )
        owned_ids = set(
            Collection.objects.owned_by(user)
            .filter(edition__issue_id__in=issue_ids)
            .values_list("edition_id", flat=True)
        )
        for edition in editions:
            edition.owned = edition.id in owned_ids
            by_issue.setdefault(edition.issue_id, []).append(edition)
    for collection in collections:
        edition = collection.edition
        siblings = by_issue.get(edition.issue_id, [])
        collection.sibling_editions = [sibling for sibling in siblings if sibling.id != edition.id]
        collection.sibling_groups = Edition.group_by_cover_kind(collection.sibling_editions)


@login_required
def comics_view(request: HttpRequest) -> HttpResponse:
    collector = request.user
    query = request.GET.get("q", "").strip()
    # A search looks through every letter unless one is picked explicitly; without a search the
    # page opens on "A".
    letter = request.GET.get("letter", "" if query else "A")
    selected_language = request.GET.get("language", "")
    if selected_language not in Publishing.LangAbbr.values:
        selected_language = ""

    # Prefetch for the signing artists
    signed_artists = Prefetch(
        "signature_set",
        queryset=Signature.objects.select_related("artist"),
        to_attr="prefetched_signatures",
    )

    first_editorial_country = Subquery(
        Editorial.objects.filter(publishing__edition=OuterRef("edition")).order_by("id").values("country")[:1]
    )

    collections = (
        Collection.objects.owned_by(collector)
        .select_related("edition__publishing", "participant")
        .prefetch_related(
            signed_artists,
            "edition__publishing__editorials",
        )
        .annotate(
            first_editorial_country=first_editorial_country,
            edition_number_int=Case(
                When(edition__number__regex=r"^\d+$", then=Cast("edition__number", IntegerField())),
                default=Value(None),
                output_field=IntegerField(),
            ),
        )
        .order_by(
            "edition__publishing__title__name",
            "edition__publishing__publishing_title",
            "first_editorial_country",
            "edition__publishing__serie",
            "edition__publishing__year",
            "edition_number_int",
            "edition__number",
            "edition__variant",
            "trade_date",
        )
    )

    # "" (Todas) disables the letter filter instead of forcing a letter.
    if letter:
        collections = collections.filter(edition__publishing__title__name__istartswith=letter)

    if query:
        collections = collections.filter(
            Q(edition__publishing__publishing_title__icontains=query)
            | Q(edition__publishing__title__name__icontains=query)
            | Q(edition__number__iexact=query)
        )

    # The language is a column of the publishing: no join through its editorials, no distinct().
    if selected_language:
        collections = collections.filter(edition__publishing__language=selected_language)

    paginator = Paginator(collections, PAGE_LIMIT)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)
    elided_page_range = page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)
    _attach_sibling_editions(page_obj, collector)

    return render(
        request,
        "collections/collector_collections.html",
        {
            "page_obj": page_obj,
            "elided_page_range": elided_page_range,
            "selected_letter": letter,
            "query": query,
            "selected_language": selected_language,
            "language_choices": Publishing.LangAbbr.choices,
            "alphabet": [chr(i) for i in range(ord("A"), ord("Z") + 1)],
        },
    )


# Used only by the admin collection form (collection_form_events.js): same access rule as the admin.
@admin_site_required
@require_GET
def get_previous_trades(request: HttpRequest, edition_id: int) -> JsonResponse:
    used_previous_trades_ids = (
        Collection.objects.filter(edition_id=edition_id)
        .exclude(previous_trade=None)
        .values_list("previous_trade_id", flat=True)
    )
    trades = (
        Collection.objects.filter(edition_id=edition_id, trade_type=Collection.TradeChoices.BUYING)
        .exclude(id__in=used_previous_trades_ids)
        .select_related("edition__publishing", "participant")
        .prefetch_related("edition__publishing__editorials")
    )

    # Only purchases of the collector of the sale can be sold (Collection.validate_previous_trade).
    collector_id = parse_id_or_none(request.GET.get("collector"))
    if collector_id:
        trades = trades.filter(collector_id=collector_id)

    # You cannot sell something you did not own yet: only purchases made
    # on or before the sale date are offered.
    before_date = parse_date_or_none(request.GET.get("before"))
    if before_date:
        trades = trades.filter(trade_date__lte=before_date)

    trades = trades.order_by(
        "edition__publishing__publishing_title",
        "edition__number",
        "edition__variant",
        "trade_date",
    )

    # The participant is optional (unknown or not recorded). The label is translated outside the
    # f-string: makemessages cannot see gettext calls inside f-string expressions.
    unknown = _("Unknown")
    data = [
        {
            "id": trade.id,
            "text": f"{trade.edition} || {trade.trade_date} || {trade.participant.name if trade.participant else unknown}",
        }
        for trade in trades
    ]
    return JsonResponse({"results": data})
