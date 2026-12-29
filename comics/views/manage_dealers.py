"""Gestión of the participants (Dealer): the shops and people on the other side of the purchases and
sales of comics (Collection) and collectables (Collectable)."""

from __future__ import annotations

import copy

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import ProtectedError, Q, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import DealerForm
from comics.helper import parse_id_or_none
from comics.models import Dealer
from comics.views.manage_crud import delete_or_explain, list_context, save_logged, saved_redirect
from comics.views.utils import safe_next_url


@management_required
def dealer_list(request: HttpRequest) -> HttpResponse:
    """The participants of every user; `?owner=<id>` narrows them to one owner (a malformed id is
    ignored)."""
    dealers = Dealer.objects.with_piece_counts().select_related("owner").order_by("name", "pk")
    owner_id = parse_id_or_none(request.GET.get("owner"))
    if owner_id is not None:
        dealers = dealers.filter(owner_id=owner_id)
    context = {
        **list_context(request, dealers, _search),
        "owners": User.objects.order_by("username"),
        "owner_filter": owner_id,
    }
    return render(request, "manage/dealer_list.html", context)


@management_required
def dealer_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    dealer = get_object_or_404(Dealer.objects.with_piece_counts().select_related("owner"), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_dealers"))
    initial = {} if dealer else {"owner": request.user.pk}
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name.
    form = DealerForm(request.POST or None, instance=copy.copy(dealer), initial=initial)
    if request.method == "POST" and form.is_valid():
        saved = save_logged(request, form, duplicate_message=form.duplicate_message)
        if saved is not None:
            message = _("Participant created: %(dealer)s") if dealer is None else _("Participant saved: %(dealer)s")
            return saved_redirect(
                request, saved, message % {"dealer": saved}, edit_url_name="manage_dealer_edit", back_url=back_url
            )
    return render(request, "manage/dealer_form.html", {"dealer": dealer, "form": form, "back_url": back_url})


@management_required
@require_POST
def dealer_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    dealer = get_object_or_404(Dealer, pk=pk)
    label = str(dealer)

    def blocked() -> str:
        counted = Dealer.objects.with_piece_counts().get(pk=pk)
        return _blocked_delete_message(label, counted.collection_count, counted.collectable_count)

    return delete_or_explain(
        request,
        dealer,
        back_url=safe_next_url(request, reverse("manage_dealers")),
        deleted_message=_("Participant deleted: %(dealer)s") % {"dealer": label},
        blocked_message=blocked,
        # Collection.participant and Collectable.participant are PROTECT: those pieces have to be moved
        # to another participant (or deleted) first. IntegrityError is the database's foreign key, when a
        # piece was added in the meantime.
        refused=(ProtectedError, IntegrityError),
    )


def _search(dealers: QuerySet[Dealer], query: str) -> QuerySet[Dealer]:
    """The participants whose name, real name or Facebook contains `query`."""
    return dealers.filter(Q(name__icontains=query) | Q(real_name__icontains=query) | Q(fb__icontains=query))


def _blocked_delete_message(name: str, collections: int, collectables: int) -> str:
    """Why the participant `name` cannot be deleted: the pieces of each kind that still use it (a kind
    with no pieces is left out). The counts reuse the plural texts of the participant's chips. With no
    pieces left (the database refused the delete for another reason) it asks to try again."""
    collection_pieces = ngettext("%(counter)s collection piece", "%(counter)s collection pieces", collections) % {
        "counter": collections
    }
    collectable_pieces = ngettext("%(counter)s collectable piece", "%(counter)s collectable pieces", collectables) % {
        "counter": collectables
    }
    if collections and collectables:
        return _("“%(name)s” cannot be deleted: it is the participant of %(collections)s and %(collectables)s.") % {
            "name": name,
            "collections": collection_pieces,
            "collectables": collectable_pieces,
        }
    if not collections and not collectables:
        # Refused although nothing uses it now (a piece added and removed again in the meantime).
        return _("“%(name)s” could not be deleted. Try again.") % {"name": name}
    pieces = collection_pieces if collections else collectable_pieces
    return _("“%(name)s” cannot be deleted: it is the participant of %(pieces)s.") % {"name": name, "pieces": pieces}
