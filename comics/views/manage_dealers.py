"""Gestión of the participants (Dealer): the shops and people on the other side of the purchases and
sales of comics (Collection) and collectables (Collectable)."""

from __future__ import annotations

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import DealerForm
from comics.models import Dealer
from comics.views.manage_editions import PAGE_SIZE
from comics.views.utils import log_action, safe_next_url

ORIGIN = "Gestión"  # where the history entries say the change was made


@management_required
def dealer_list(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()
    dealers = Dealer.objects.with_piece_counts()
    if query:
        dealers = dealers.filter(Q(name__icontains=query) | Q(real_name__icontains=query) | Q(fb__icontains=query))
    page_obj = Paginator(dealers.order_by("name", "pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/dealer_list.html",
        {
            "page_obj": page_obj,
            "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "query": query,
        },
    )


@management_required
def dealer_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    dealer = get_object_or_404(Dealer.objects.with_piece_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_dealers"))
    form = DealerForm(request.POST or None, instance=dealer)
    if request.method == "POST" and form.is_valid():
        created = dealer is None
        with transaction.atomic():
            saved = form.save()
            label = "Creado" if created else "Modificado"
            log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde {ORIGIN}.")
        message = _("Participant created: %(dealer)s") if created else _("Participant saved: %(dealer)s")
        messages.success(request, message % {"dealer": saved})
        if "save_continue" in request.POST:
            return redirect(f"{reverse('manage_dealer_edit', args=[saved.pk])}?{urlencode({'next': back_url})}")
        return redirect(back_url)
    return render(request, "manage/dealer_form.html", {"dealer": dealer, "form": form, "back_url": back_url})


@management_required
@require_POST
def dealer_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    dealer = get_object_or_404(Dealer, pk=pk)
    label = str(dealer)
    back_url = safe_next_url(request, reverse("manage_dealers"))
    try:
        with transaction.atomic():
            log_action(request, dealer, DELETION, f"Eliminado desde {ORIGIN}.")
            dealer.delete()
    except ProtectedError:
        # Collection.participant and Collectable.participant are PROTECT: those pieces have to be
        # moved to another participant (or deleted) first.
        counted = Dealer.objects.with_piece_counts().get(pk=pk)
        messages.error(request, blocked_delete_message(label, counted.collection_count, counted.collectable_count))
    else:
        messages.success(request, _("Participant deleted: %(dealer)s") % {"dealer": label})
    return redirect(back_url)


def blocked_delete_message(name: str, collections: int, collectables: int) -> str:
    """Why the participant `name` cannot be deleted: the pieces of each kind that still use it (a kind
    with no pieces is left out)."""
    collection_pieces = ngettext("%(count)d collection piece", "%(count)d collection pieces", collections) % {
        "count": collections
    }
    collectable_pieces = ngettext("%(count)d collectable piece", "%(count)d collectable pieces", collectables) % {
        "count": collectables
    }
    if collections and collectables:
        return _("“%(name)s” cannot be deleted: it is the participant of %(collections)s and %(collectables)s.") % {
            "name": name,
            "collections": collection_pieces,
            "collectables": collectable_pieces,
        }
    pieces = collection_pieces if collections else collectable_pieces
    return _("“%(name)s” cannot be deleted: it is the participant of %(pieces)s.") % {"name": name, "pieces": pieces}
