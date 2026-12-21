"""Gestión of the artists (Artist): the people credited on issues (story credits), on edition covers
and on signatures. The edition form and the import box create them too
(manage_publishings.artists_create_api)."""

from __future__ import annotations

import copy
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import ArtistForm
from comics.models import Artist
from comics.views.manage_editions import PAGE_SIZE
from comics.views.utils import log_action, safe_next_url

ORIGIN = "Gestión"  # where the history entries say the change was made


@management_required
def artist_list(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()
    artists = Artist.objects.with_credit_counts()
    if query:
        artists = artists.filter(name__icontains=query)
    page_obj = Paginator(artists.order_by("name", "pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/artist_list.html",
        {
            "page_obj": page_obj,
            "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "query": query,
        },
    )


@management_required
def artist_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    artist = get_object_or_404(Artist.objects.with_credit_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_artists"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name and photo.
    form = ArtistForm(request.POST or None, request.FILES or None, instance=copy.copy(artist))
    if request.method == "POST" and form.is_valid():
        saved = _save(request, form, stored_photo=artist.photo.name if artist and artist.photo else "")
        if saved is not None:
            message = _("Artist created: %(artist)s") if artist is None else _("Artist saved: %(artist)s")
            messages.success(request, message % {"artist": saved})
            if "save_continue" in request.POST:
                return redirect(f"{reverse('manage_artist_edit', args=[saved.pk])}?{urlencode({'next': back_url})}")
            return redirect(back_url)
    return render(request, "manage/artist_form.html", {"artist": artist, "form": form, "back_url": back_url})


@management_required
@require_POST
def artist_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    artist = get_object_or_404(Artist, pk=pk)
    label = str(artist)
    back_url = safe_next_url(request, reverse("manage_artists"))
    try:
        with transaction.atomic():
            log_action(request, artist, DELETION, f"Eliminado desde {ORIGIN}.")
            _delete_with_photo(artist)
    except (ProtectedError, IntegrityError):
        # IssueCreator, EditionCoverArtist and Signature are PROTECT: those credits have to go first.
        # IntegrityError is the database's foreign key, when a credit was added in the meantime.
        counted = Artist.objects.with_credit_counts().get(pk=pk)
        messages.error(
            request,
            _blocked_delete_message(
                label, counted.story_credit_count, counted.cover_credit_count, counted.signature_count
            ),
        )
    else:
        messages.success(request, _("Artist deleted: %(artist)s") % {"artist": label})
    return redirect(back_url)


def _save(request: HttpRequest, form: ArtistForm, *, stored_photo: str) -> Artist | None:
    """Save `form` and log it, atomically; None (with the error on the form) when the database refuses
    the name, i.e. another request saved the same one since the form checked it. `stored_photo` is
    the file name the artist has in the database ("" for a new artist or one without a photo)."""
    created = form.instance.pk is None
    try:
        with transaction.atomic():
            saved = form.save()
            label = "Creado" if created else "Modificado"
            log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde {ORIGIN}.")
    except IntegrityError:
        # The new photo was written to storage before the refused INSERT/UPDATE: nothing points to it.
        written = form.instance.photo
        if written and written.name != stored_photo:
            written.storage.delete(written.name)
        form.add_error("name", form.duplicate_message)
        return None
    return saved


def _delete_with_photo(artist: Artist) -> None:
    """Delete `artist` and, once that is committed, its photo file (as the achievements' pictures
    are deleted, comics.achievements.gestion). Call inside a transaction: a refused deletion
    discards the file deletion with it."""
    photo = artist.photo
    name, storage = photo.name, photo.storage
    artist.delete()
    if name:
        transaction.on_commit(lambda: storage.delete(name))


def _blocked_delete_message(name: str, story_credits: int, cover_credits: int, signatures: int) -> str:
    """Why the artist `name` cannot be deleted: the credits of each kind that still use it (a kind with
    none is left out). The counts reuse the plural texts of the artist list's chips."""
    uses = []
    if story_credits:
        uses.append(
            ngettext("%(counter)s story credit", "%(counter)s story credits", story_credits)
            % {"counter": story_credits}
        )
    if cover_credits:
        uses.append(
            ngettext("%(counter)s cover credit", "%(counter)s cover credits", cover_credits)
            % {"counter": cover_credits}
        )
    if signatures:
        uses.append(ngettext("%(counter)s signature", "%(counter)s signatures", signatures) % {"counter": signatures})
    if len(uses) == 3:
        return _("“%(name)s” cannot be deleted: it has %(first)s, %(second)s and %(third)s.") % {
            "name": name,
            "first": uses[0],
            "second": uses[1],
            "third": uses[2],
        }
    if len(uses) == 2:
        return _("“%(name)s” cannot be deleted: it has %(first)s and %(second)s.") % {
            "name": name,
            "first": uses[0],
            "second": uses[1],
        }
    if uses:
        return _("“%(name)s” cannot be deleted: it has %(first)s.") % {"name": name, "first": uses[0]}
    # Refused although nothing credits it now (a credit added and removed again in the meantime).
    return _("“%(name)s” could not be deleted. Try again.") % {"name": name}
