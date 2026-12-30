"""Gestión of the titles (Title): the names that group publishings under a letter. The "Create title"
dialog of the edition form (manage_publishings.title_create_api) creates them too."""

from __future__ import annotations

import copy

from django.db import IntegrityError
from django.db.models import ProtectedError, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import TitleForm
from comics.models import Title
from comics.views.listing import RECENT_COUNT_LONG
from comics.views.manage_crud import delete_or_explain, list_context, save_logged, saved_redirect
from comics.views.utils import safe_next_url

WITHOUT_EDITIONS = "none"  # value of the list's `editions` parameter


@management_required
def title_list(request: HttpRequest) -> HttpResponse:
    # Any other value of the parameter is ignored: the list shows every title.
    without_editions = request.GET.get("editions") == WITHOUT_EDITIONS

    titles = Title.objects.with_publishing_counts()
    listed = titles.without_editions() if without_editions else titles
    context = list_context(request, listed.order_by("name", "pk"), _search)
    # The latest additions go first (only on the unfiltered first page), then the A-Z list.
    show_recent = context["page_obj"].number == 1 and not (context["query"] or without_editions)
    recent = list(titles.order_by("-pk")[:RECENT_COUNT_LONG]) if show_recent else []
    context.update({"recent": recent, "without_editions": without_editions})
    return render(request, "manage/title_list.html", context)


@management_required
def title_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    title = get_object_or_404(Title.objects.with_publishing_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_titles"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name.
    form = TitleForm(request.POST or None, instance=copy.copy(title))
    if request.method == "POST" and form.is_valid():
        saved = save_logged(request, form, duplicate_message=form.duplicate_message)
        if saved is not None:
            message = _("Title created: %(title)s") if title is None else _("Title saved: %(title)s")
            return saved_redirect(
                request, saved, message % {"title": saved}, edit_url_name="manage_title_edit", back_url=back_url
            )
    return render(request, "manage/title_form.html", {"title": title, "form": form, "back_url": back_url})


@management_required
@require_POST
def title_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    title = get_object_or_404(Title, pk=pk)
    label = str(title)
    return delete_or_explain(
        request,
        title,
        back_url=safe_next_url(request, reverse("manage_titles")),
        deleted_message=_("Title deleted: %(title)s") % {"title": label},
        blocked_message=lambda: _blocked_delete_message(label, title.publishing_set.count()),
        # Publishing.title is PROTECT: those publishings have to move to another title first.
        # IntegrityError is the database's foreign key, when a publishing was added in the meantime.
        refused=(ProtectedError, IntegrityError),
    )


def _search(titles: QuerySet[Title], query: str) -> QuerySet[Title]:
    """The titles whose name contains `query`."""
    return titles.filter(name__icontains=query)


def _blocked_delete_message(name: str, publishings: int) -> str:
    """Why the title `name` cannot be deleted: the publishings it still groups. The count reuses the
    plural text of the title list's chip. With no publishings left (the database refused the delete for
    another reason) it asks to try again."""
    if not publishings:
        # Refused although nothing uses it now (a publishing added and removed again in the meantime).
        return _("“%(name)s” could not be deleted. Try again.") % {"name": name}
    counted = ngettext("%(counter)s publishing", "%(counter)s publishings", publishings) % {"counter": publishings}
    return _("“%(name)s” cannot be deleted: it is the title of %(publishings)s.") % {
        "name": name,
        "publishings": counted,
    }
