"""Gestión of the artists (Artist): the people credited on issues (story credits), on edition covers
and on signatures. The edition form and the import box create them too
(manage_publishings.artists_create_api)."""

from __future__ import annotations

import copy

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import ArtistForm
from comics.models import Artist
from comics.views.manage_crud import delete_or_explain, list_context, save_logged, saved_redirect
from comics.views.utils import safe_next_url


@management_required
def artist_list(request: HttpRequest) -> HttpResponse:
    context = list_context(request, Artist.objects.with_credit_counts().order_by("name", "pk"), _search)
    return render(request, "manage/artist_list.html", context)


@management_required
def artist_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    artist = get_object_or_404(Artist.objects.with_credit_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_artists"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name and photo.
    form = ArtistForm(request.POST or None, request.FILES or None, instance=copy.copy(artist))
    if request.method == "POST" and form.is_valid():
        stored_photo = artist.photo.name if artist and artist.photo else ""
        saved = save_logged(
            request,
            form,
            duplicate_message=form.duplicate_message,
            on_refused=lambda: _discard_written_photo(form, stored_photo),
        )
        if saved is not None:
            message = _("Artist created: %(artist)s") if artist is None else _("Artist saved: %(artist)s")
            return saved_redirect(
                request, saved, message % {"artist": saved}, edit_url_name="manage_artist_edit", back_url=back_url
            )
    return render(request, "manage/artist_form.html", {"artist": artist, "form": form, "back_url": back_url})


@management_required
@require_POST
def artist_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    artist = get_object_or_404(Artist, pk=pk)
    label = str(artist)

    def blocked() -> str:
        counted = Artist.objects.with_credit_counts().get(pk=pk)
        return _blocked_delete_message(
            label, counted.story_credit_count, counted.cover_credit_count, counted.signature_count
        )

    return delete_or_explain(
        request,
        artist,
        back_url=safe_next_url(request, reverse("manage_artists")),
        deleted_message=_("Artist deleted: %(artist)s") % {"artist": label},
        blocked_message=blocked,
        delete=lambda: _delete_with_photo(artist),
        # IssueCreator, EditionCoverArtist and Signature are PROTECT: those credits have to go first.
        # IntegrityError is the database's foreign key, when a credit was added in the meantime.
        refused=(ProtectedError, IntegrityError),
    )


def _search(artists: QuerySet[Artist], query: str) -> QuerySet[Artist]:
    """The artists whose name contains `query`."""
    return artists.filter(name__icontains=query)


def _discard_written_photo(form: ArtistForm, stored_photo: str) -> None:
    """After a refused save: delete the new photo the save wrote to storage before the refused
    INSERT/UPDATE, since nothing points to it. `stored_photo` is the file name the artist has in the
    database ("" for a new artist or one without a photo), which is kept."""
    written = form.instance.photo
    if written and written.name != stored_photo:
        written.storage.delete(written.name)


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
