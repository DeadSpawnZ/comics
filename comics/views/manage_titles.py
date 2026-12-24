"""Gestión of the titles (Title): the names that group publishings under a letter. The "Create title"
dialog of the edition form (manage_publishings.title_create_api) creates them too."""

from __future__ import annotations

from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import TitleForm
from comics.models import Title
from comics.views.manage_crud import delete_or_explain, list_context, save_logged, saved_redirect
from comics.views.utils import safe_next_url


@management_required
def title_list(request: HttpRequest) -> HttpResponse:
    context = list_context(request, Title.objects.with_publishing_counts().order_by("name", "pk"), _search)
    return render(request, "manage/title_list.html", context)


@management_required
def title_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    title = get_object_or_404(Title.objects.with_publishing_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_titles"))
    form = TitleForm(request.POST or None, instance=title)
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
        # Publishing.title is PROTECT: those publishings have to move to another title first.
        blocked_message=lambda: _blocked_delete_message(label, title.publishing_set.count()),
    )


def _search(titles: QuerySet[Title], query: str) -> QuerySet[Title]:
    """The titles whose name contains `query`."""
    return titles.filter(name__icontains=query)


def _blocked_delete_message(name: str, publishings: int) -> str:
    """Why the title `name` cannot be deleted: the publishings it still groups. The count reuses the
    plural text of the title list's chip."""
    counted = ngettext("%(counter)s publishing", "%(counter)s publishings", publishings) % {"counter": publishings}
    return _("“%(name)s” cannot be deleted: it is the title of %(publishings)s.") % {
        "name": name,
        "publishings": counted,
    }
