from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any, cast
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Exists, OuterRef, ProtectedError, Q, QuerySet
from django.forms import Form
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed, HttpResponseRedirect, JsonResponse, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.datastructures import MultiValueDict
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext, pgettext_lazy
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from comics.catalog_sources import mycomicshop
from comics.catalog_sources import service as catalog
from comics.catalog_sources.batches import MAX_BATCH_ROWS
from comics.catalog_sources.errors import CatalogError
from comics.decorators import management_required
from comics.editions import CONTENT_COMPILATION, CONTENT_SINGLE, clean_content, save_edition
from comics.forms import (
    ArtistCreateForm,
    CatalogLookupForm,
    CatalogSeriesForm,
    EditionManageForm,
    EditorialDialogForm,
    IssueSectionForm,
    MyComicShopLinkForm,
    PublishingDialogForm,
    TitleDialogForm,
    publishing_choices,
)
from comics.models import CollectedIssue, Edition, Issue, Publishing
from comics.views.listing import PAGE_SIZE, RECENT_COUNT
from comics.views.manage import _number_sort_key
from comics.views.utils import issue_payloads, log_action, safe_next_url

TYPE_TABS = [
    ("", pgettext_lazy("editions", "All")),
    ("individual", gettext_lazy("Single")),
    ("compilacion", gettext_lazy("Compilations")),
]


def _own_issue_parts(form: EditionManageForm, edition: Edition | None) -> tuple[int | None, str]:
    """Publishing id and number the edition has in the form (submitted or saved): they define its own issue."""
    if form.is_bound:
        publishing_id, number = form.data.get("publishing"), form.data.get("number", "")
    elif edition:
        publishing_id, number = edition.publishing_id, edition.number
    elif form.initial.get("publishing"):
        publishing_id, number = form.initial["publishing"], ""
    else:
        return None, ""
    try:
        return int(publishing_id), number.strip()
    except (TypeError, ValueError):
        return None, number.strip()


def _issues_for_publishing(publishing_id: int) -> list[Issue]:
    issues = Issue.objects.filter(publishing_id=publishing_id).select_related("publishing")
    return sorted(issues, key=_number_sort_key)


@management_required
def edition_list(request: HttpRequest) -> HttpResponse:
    context = edition_catalog_context(request)
    context["title_options"] = _distinct_values("publishing__publishing_title")
    return render(request, "manage/edition_list.html", context)


def _distinct_values(field: str) -> QuerySet[Edition, str]:
    """Non-empty values the editions have in a text field (their own or a related one's), sorted (for
    datalist suggestions)."""
    return Edition.objects.exclude(**{field: ""}).order_by(field).values_list(field, flat=True).distinct()


def _add_row_details(editions: Iterable[Edition]) -> None:
    """Set what the list rows show: `linked_elsewhere` (issue from another series) and `compiled_count`."""
    editions = list(editions)
    compiled_counts = {}
    for edition_id in CollectedIssue.objects.filter(edition__in=editions).values_list("edition_id", flat=True):
        compiled_counts[edition_id] = compiled_counts.get(edition_id, 0) + 1
    for edition in editions:
        edition.linked_elsewhere = bool(
            edition.issue_id
            and (edition.issue.publishing_id != edition.publishing_id or edition.issue.number != edition.number.strip())
        )
        edition.compiled_count = compiled_counts.get(edition.id, 0)


def edition_catalog_context(request: HttpRequest) -> dict[str, Any]:
    """Filtered, paginated edition catalog (type tabs, format, search), with the latest RECENT_COUNT
    additions on the unfiltered first page. Shared by Gestión and the read-only Comics module."""
    query = request.GET.get("q", "").strip()
    format_filter = request.GET.get("format", "")
    rarity_filter = request.GET.get("rarity", "")
    type_filter = request.GET.get("tipo", "")

    base = Edition.objects.annotate(is_compilation_flag=Exists(CollectedIssue.objects.filter(edition=OuterRef("pk"))))
    if query:
        base = base.filter(
            Q(publishing__publishing_title__icontains=query)
            | Q(number__iexact=query)
            | Q(event_exclusive__icontains=query)
            | Q(retailer_exclusive__icontains=query)
        )
    if format_filter:
        base = base.filter(format=format_filter)
    if rarity_filter:
        base = base.filter(rarity=rarity_filter)

    by_type = {
        "": base,
        "individual": base.filter(is_compilation_flag=False),
        "compilacion": base.filter(is_compilation_flag=True),
    }
    tabs = [(value, label, by_type[value].count()) for value, label in TYPE_TABS]
    editions = (
        by_type.get(type_filter, base)
        .select_related("publishing", "issue__publishing")
        .order_by("publishing__publishing_title", "publishing__year", "number", "variant", "printing")
    )

    page_obj = Paginator(editions, PAGE_SIZE).get_page(request.GET.get("page"))
    _add_row_details(page_obj)

    # The latest additions go first (only on the unfiltered first page), then the A-Z list.
    recent = []
    if page_obj.number == 1 and not (query or format_filter or rarity_filter or type_filter):
        recent = list(Edition.objects.select_related("publishing", "issue__publishing").order_by("-id")[:RECENT_COUNT])
        _add_row_details(recent)

    return {
        "recent": recent,
        "page_obj": page_obj,
        "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
        "tabs": tabs,
        "query": query,
        "format_filter": format_filter,
        "type_filter": type_filter,
        "format_choices": Edition.FormatChoices.choices,
        "rarity_filter": rarity_filter,
        "rarity_choices": Edition.RarityChoices.choices,
    }


def sibling_editions_of(edition: Edition) -> list[Edition]:
    """Other editions of the same issue, by cover name (empty for compilations)."""
    if not edition.issue_id:
        return []
    return list(
        Edition.objects.filter(issue_id=edition.issue_id)
        .exclude(pk=edition.pk)
        .select_related("publishing")
        .order_by(*Edition.COVER_ORDER)
    )


# Complex (C901) but untested: kept as is until tests cover it, then split it.
@management_required
def edition_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:  # noqa: C901
    edition = get_object_or_404(Edition.objects.select_related("issue__publishing"), pk=pk) if pk else None
    list_url = reverse("manage_editions")
    back_url = safe_next_url(request, list_url)

    content = CONTENT_COMPILATION if edition and edition.collected_entries.exists() else CONTENT_SINGLE
    selected_issue_id = None
    if (
        edition
        and edition.issue_id
        and (edition.issue.publishing_id != edition.publishing_id or edition.issue.number != edition.number.strip())
    ):
        selected_issue_id = edition.issue_id  # manual link; the own issue is left as the first option
    collected_ids = list(edition.collected_entries.values_list("issue_id", flat=True)) if edition else []

    initial = {}
    if not edition and request.GET.get("publishing", "").isdigit():
        initial["publishing"] = int(request.GET["publishing"])  # e.g. "New edition" from a publishing
        chosen = Publishing.objects.filter(pk=initial["publishing"]).first()
        if chosen:
            # The publishing's start date and usual format, as when it is picked on the page.
            initial.update(release_date=chosen.date, format=chosen.default_format)
    form = EditionManageForm(request.POST or None, request.FILES or None, instance=edition, initial=initial)
    shown_issue = IssueSectionForm.shown_issue(request.POST or None, edition.issue if edition else None)
    issue_form = IssueSectionForm(request.POST or None, instance=shown_issue)
    content_errors = []

    if request.method == "POST":
        content = request.POST.get("content", CONTENT_SINGLE)
        selected_issue_id, collected_ids, content_errors = clean_content(request.POST, content)
        # A compilation has no issue of its own: the issue section is not used (nor validated).
        issue_valid = content == CONTENT_COMPILATION or issue_form.is_valid()
        if form.is_valid() and issue_valid and not content_errors:
            try:
                saved = save_edition(form, content, selected_issue_id, collected_ids, issue_form)
            except ValidationError as exc:
                form.add_error(None, exc)
            else:
                created = edition is None
                label = "Creada" if created else "Modificada"
                log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde Gestión.")
                message = _("Edition created: %(edition)s") if created else _("Edition saved: %(edition)s")
                messages.success(request, message % {"edition": saved})
                if "save_continue" in request.POST:
                    return redirect(
                        f"{reverse('manage_edition_edit', args=[saved.pk])}?{urlencode({'next': back_url})}"
                    )
                return redirect(back_url)
        if content == CONTENT_COMPILATION:
            issue_form = IssueSectionForm(instance=shown_issue)  # shown again as it was, without errors

    issue_publishing_id = None
    if selected_issue_id:
        issue_publishing_id = Issue.objects.filter(pk=selected_issue_id).values_list("publishing_id", flat=True).first()
    elif edition:
        issue_publishing_id = edition.publishing_id
    else:
        issue_publishing_id = _own_issue_parts(form, None)[0]
    collected = {issue.id: issue for issue in Issue.objects.filter(pk__in=collected_ids).select_related("publishing")}

    # The own issue is offered only as the first option ("issue propio"), never repeated in the list.
    own_publishing_id, own_number = _own_issue_parts(form, edition)
    own_publishing = (
        form.fields["publishing"].queryset.filter(pk=own_publishing_id).first() if own_publishing_id else None
    )
    own_issue = (
        Issue.objects.filter(publishing_id=own_publishing_id, number=own_number).first() if own_publishing else None
    )
    if own_issue and selected_issue_id == own_issue.pk:
        selected_issue_id = None
    issue_options = _issues_for_publishing(issue_publishing_id) if issue_publishing_id else []
    if own_issue:
        issue_options = [issue for issue in issue_options if issue.pk != own_issue.pk]
    if own_publishing and own_number:
        own_label = f"{own_publishing.publishing_title} #{own_number}"
        own_option = (_("%(issue)s · own issue") if own_issue else _("%(issue)s · own issue (will be created)")) % {
            "issue": own_label
        }
    else:
        own_option = _("Own issue (by publishing and number)")

    sibling_editions = sibling_editions_of(edition) if edition else []
    publishings = list(form.fields["publishing"].queryset)

    return render(
        request,
        "manage/edition_form.html",
        {
            "edition": edition,
            "form": form,
            "issue_form": issue_form,
            "shown_issue_id": shown_issue.pk or "",
            "catalog_sources": catalog.source_choices(),
            "content": content,
            "content_errors": content_errors,
            "selected_issue_id": selected_issue_id,
            "issue_publishing_id": issue_publishing_id,
            "issue_options": issue_options,
            "publishing_options": publishing_choices(),
            "event_options": _distinct_values("event_exclusive"),
            "retailer_options": _distinct_values("retailer_exclusive"),
            "sibling_editions": sibling_editions,
            "sibling_groups": Edition.group_by_cover_kind(sibling_editions),
            "own_option": own_option,
            "back_url": back_url,
            # The "Create publishing" dialog and its "Create title" / "Create editorial" dialogs, and
            # the "Create artist" dialog of the artist pickers.
            "publishing_dialog": PublishingDialogForm(),
            "title_dialog": TitleDialogForm(),
            "editorial_dialog": EditorialDialogForm(),
            "artist_dialog": ArtistCreateForm(),
            "series_dialog": series_dialog_data(),
            "form_data": {
                "issuesUrl": reverse("manage_publishing_issues"),
                "catalogUrl": reverse("manage_catalog_lookup"),
                # The edition open in the form, if any: linking a MyComicShop cover to it from the
                # series dialog also fills its MyComicShop ID field, so saving the form keeps the link.
                "editionId": edition.pk if edition else None,
                "artistsCreateUrl": reverse("manage_artists_create_api"),
                "publishingTitles": {publishing.pk: publishing.publishing_title for publishing in publishings},
                # Picking a publishing proposes its start date as the release date (edition_form.js), only
                # while the date is the one the page started with on a new, unsent edition.
                "publishingDates": {publishing.pk: publishing.date.isoformat() for publishing in publishings},
                "fillReleaseDate": edition is None and not form.is_bound,
                # The same for its usual format, until the user, the import or a draft sets the field.
                "publishingFormats": {publishing.pk: publishing.default_format for publishing in publishings},
                "fillFormat": edition is None and not form.is_bound,
                "collected": issue_payloads(collected[i] for i in collected_ids if i in collected),
            },
        },
    )


@management_required
@require_POST
def edition_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    edition = get_object_or_404(Edition, pk=pk)
    label = str(edition)
    issue_id = edition.issue_id
    back_url = safe_next_url(request, reverse("manage_editions"))
    try:
        with transaction.atomic():
            log_action(request, edition, DELETION, "Eliminada desde Gestión.")
            edition.delete()
            if issue_id:
                Issue.objects.filter(pk=issue_id).delete_orphans()
    except ProtectedError:
        collections = edition.collection_set.count()
        pieces = edition.connecting_pieces.count()
        uses = []
        if collections:
            uses.append(
                ngettext("%(count)d collection record", "%(count)d collection records", collections)
                % {"count": collections}
            )
        if pieces:
            uses.append(ngettext("%(count)d connecting", "%(count)d connectings", pieces) % {"count": pieces})
        messages.error(
            request,
            _("“%(name)s” cannot be deleted: it is used in %(uses)s.")
            % {"name": label, "uses": (" " + _("and") + " ").join(uses)},
        )
    else:
        messages.success(request, _("Edition deleted: %(edition)s") % {"edition": label})
    return redirect(back_url)


@management_required
@require_GET
def publishing_issues(request: HttpRequest) -> JsonResponse:
    try:
        publishing_id = int(request.GET.get("publishing", ""))
    except ValueError:
        return JsonResponse({"results": []})
    return JsonResponse({"results": issue_payloads(_issues_for_publishing(publishing_id))})


def _lookup_data(request: HttpRequest) -> tuple[QueryDict, MultiValueDict[str, UploadedFile] | None]:
    """The (data, files) of a catalogue lookup's form: the query string, or a POST with a saved page."""
    return (request.POST, request.FILES) if request.method == "POST" else (request.GET, None)


def _posts_no_page(request: HttpRequest) -> bool:
    """Whether a request to an API that only reads is a POST without the saved `page`, the one
    thing it takes by POST: everything else is asked with a GET. An empty POST is left to the form,
    which says what is missing."""
    return request.method == "POST" and "page" not in request.FILES and bool(request.POST)


@management_required
@require_http_methods(["GET", "POST"])
def catalog_lookup(request: HttpRequest) -> HttpResponse:
    """An issue from an external catalogue (?source=metron|comicvine|mycomicshop&id=...[&series=...],
    the series being required by MyComicShop) as a proposal for the edition form
    (comics.catalog_sources.mapper). With MyComicShop the issue can also come from a search (&q=...)
    or from a results page saved from the browser (the same values by POST, with the file `page`);
    the series is then optional. Reads only: nothing is created or saved."""
    if _posts_no_page(request):
        return HttpResponseNotAllowed(["GET"])

    def load(data: dict[str, Any]) -> dict[str, Any]:
        proposal = catalog.load_proposal(data["source"], data["id"], data["series"], data["listing"])
        return {"proposal": proposal.as_dict()}

    return catalog_answer(CatalogLookupForm(*_lookup_data(request)), load)


@management_required
@require_http_methods(["GET", "POST"])
def catalog_mycomicshop_series(request: HttpRequest) -> HttpResponse:
    """The variants the user picks from in the MyComicShop modal: a whole series (?id=<TID>,
    comics.catalog_sources.service.mycomicshop_series), or the series listed by a search (?q=<text>)
    or by a results page saved from the browser (POST, the file `page`), see mycomicshop_listing.
    Reads only."""
    if _posts_no_page(request):
        return HttpResponseNotAllowed(["GET"])

    def read(data: dict[str, Any]) -> dict[str, Any]:
        if data["listing"] is not None:
            return catalog.mycomicshop_listing(data["listing"])
        return catalog.mycomicshop_series(data["id"])

    return catalog_answer(CatalogSeriesForm(*_lookup_data(request)), read)


@management_required
@require_POST
def catalog_mycomicshop_link(request: HttpRequest) -> JsonResponse:
    """Link a MyComicShop cover (`ivid`) to an existing `edition` from the variants modal: its IVID
    is stored on the edition (comics.catalog_sources.service.link_mycomicshop_edition), so the
    cover becomes a firm match, and the series' `tid` on its publishing when it has none yet.
    Answers {"existing": the edition as the modal shows it}."""

    def link(data: dict[str, Any]) -> dict[str, Any]:
        with transaction.atomic():
            user = cast(User, request.user)  # management_required: signed in
            edition, changed, filled = catalog.link_mycomicshop_edition(
                data["edition"], data["ivid"], user, data["tid"]
            )
            if changed:
                log_action(request, edition, CHANGE, f"Vinculada a MyComicShop (IVID {data['ivid']}) desde Gestión.")
            if filled:
                log_action(
                    request,
                    edition.publishing,
                    CHANGE,
                    f"Serie de MyComicShop (TID {data['tid']}) guardada al vincular {edition.short_name} desde Gestión.",
                )
        return {"existing": catalog.existing_edition(edition)}

    return catalog_answer(MyComicShopLinkForm(request.POST), link)


def series_dialog_data() -> dict[str, Any]:
    """What the MyComicShop series dialog (includes/catalog_series_dialog.html,
    js/custom/catalog_series_dialog.js) needs from the page that includes it: its endpoints and how
    many variants an import batch may have."""
    return {
        "seriesUrl": reverse("manage_catalog_mycomicshop_series"),
        "linkUrl": reverse("manage_catalog_mycomicshop_link"),
        "batchUrl": reverse("manage_import_batch_new"),
        "maxBatchRows": MAX_BATCH_ROWS,
        "sourceName": mycomicshop.NAME,
    }


def catalog_answer(form: Form, read: Callable[[dict[str, Any]], dict[str, Any]]) -> JsonResponse:
    """The catalogue APIs' answer (also comics.views.manage_imports.batch_new's): `read(cleaned_data)`
    as JSON, or {"error": message} with the first form error (400) or the CatalogError's body
    (CatalogError.as_dict) and status."""
    if not form.is_valid():
        message = next(iter(form.errors.values()))[0]
        return JsonResponse({"error": message}, status=400)
    try:
        answer = read(form.cleaned_data)
    except CatalogError as exc:
        return JsonResponse(exc.as_dict(), status=exc.status)
    return JsonResponse(answer)
