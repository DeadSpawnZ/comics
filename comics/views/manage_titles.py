"""Gestión of the titles (Title): the names that group publishings under a letter. The "Create title"
dialog of the edition form (manage_publishings.title_create_api) creates them too."""

from __future__ import annotations

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import TitleForm
from comics.models import Title
from comics.views.manage_editions import PAGE_SIZE
from comics.views.utils import log_action, safe_next_url

ORIGIN = "Gestión"  # where the history entries say the change was made


@management_required
def title_list(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()
    titles = Title.objects.with_publishing_counts()
    if query:
        titles = titles.filter(name__icontains=query)
    page_obj = Paginator(titles.order_by("name", "pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/title_list.html",
        {
            "page_obj": page_obj,
            "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "query": query,
        },
    )


@management_required
def title_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    title = get_object_or_404(Title.objects.with_publishing_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_titles"))
    form = TitleForm(request.POST or None, instance=title)
    if request.method == "POST" and form.is_valid():
        created = title is None
        with transaction.atomic():
            saved = form.save()
            label = "Creado" if created else "Modificado"
            log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde {ORIGIN}.")
        message = _("Title created: %(title)s") if created else _("Title saved: %(title)s")
        messages.success(request, message % {"title": saved})
        if "save_continue" in request.POST:
            return redirect(f"{reverse('manage_title_edit', args=[saved.pk])}?{urlencode({'next': back_url})}")
        return redirect(back_url)
    return render(request, "manage/title_form.html", {"title": title, "form": form, "back_url": back_url})


@management_required
@require_POST
def title_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    title = get_object_or_404(Title, pk=pk)
    label = str(title)
    back_url = safe_next_url(request, reverse("manage_titles"))
    try:
        with transaction.atomic():
            log_action(request, title, DELETION, f"Eliminado desde {ORIGIN}.")
            title.delete()
    except ProtectedError:
        # Publishing.title is PROTECT: those publishings have to move to another title first.
        messages.error(request, _blocked_delete_message(label, title.publishing_set.count()))
    else:
        messages.success(request, _("Title deleted: %(title)s") % {"title": label})
    return redirect(back_url)


def _blocked_delete_message(name: str, publishings: int) -> str:
    """Why the title `name` cannot be deleted: the publishings it still groups. The count reuses the
    plural text of the title list's chip."""
    counted = ngettext("%(counter)s publishing", "%(counter)s publishings", publishings) % {"counter": publishings}
    return _("“%(name)s” cannot be deleted: it is the title of %(publishings)s.") % {
        "name": name,
        "publishings": counted,
    }
