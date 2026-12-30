"""Gestión of the publishings (Publishing), and the JSON APIs behind the "Create" dialogs and the
import box of the edition form, which create titles, editorials, publishings, editorial aliases and
artists."""

from __future__ import annotations

import copy
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q, QuerySet
from django.forms import BaseForm, ModelForm
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from comics.db_errors import is_duplicate_key
from comics.decorators import management_required
from comics.forms import (
    ArtistCreateForm,
    EditorialAliasForm,
    EditorialDialogForm,
    PublishingDialogForm,
    PublishingManageForm,
    TitleDialogForm,
    publishing_label,
)
from comics.models import Artist, EditorialAlias, Publishing, Title
from comics.views.listing import RECENT_COUNT_LONG
from comics.views.manage_crud import ORIGIN, M, delete_or_explain, list_context, save_with_history, saved_redirect
from comics.views.utils import log_action, safe_next_url


@management_required
def publishing_list(request: HttpRequest) -> HttpResponse:
    # Not validated: an unknown language is kept and matches nothing.
    language = request.GET.get("language", "")

    all_publishings = Publishing.objects.annotate(edition_count=Count("edition", distinct=True)).prefetch_related(
        "editorials"
    )
    listed = all_publishings.filter(language=language) if language else all_publishings
    context = list_context(request, listed.order_by("publishing_title", "year", "serie"), _search)

    # The latest additions go first (only on the unfiltered first page), then the A-Z list.
    first_page = context["page_obj"].number == 1
    filtered = context["query"] or language
    recent = list(all_publishings.order_by("-id")[:RECENT_COUNT_LONG]) if first_page and not filtered else []
    context.update({"recent": recent, "language": language, "language_choices": Publishing.LangAbbr.choices})
    return render(request, "manage/publishing_list.html", context)


@management_required
def publishing_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    publishing = get_object_or_404(Publishing, pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_publishings"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored publishing title.
    form = PublishingManageForm(request.POST or None, instance=copy.copy(publishing))

    if request.method == "POST" and form.is_valid():
        try:
            # The rollback of a refused save also drops the title the form created for it.
            saved = save_with_history(request, form)
        except ValidationError as exc:  # Publishing.save() checks duplicates too
            form.add_error(None, exc)
        else:
            if publishing is None:
                message = _("Publishing created: %(publishing)s")
            else:
                message = _("Publishing saved: %(publishing)s")
            message %= {"publishing": publishing_label(saved)}
            if "save_add_edition" in request.POST:
                # Wins over "Save and continue", and its edition goes back to the edition list.
                messages.success(request, message)
                query = urlencode({"publishing": saved.pk, "next": reverse("manage_editions")})
                return redirect(f"{reverse('manage_edition_new')}?{query}")
            return saved_redirect(request, saved, message, edit_url_name="manage_publishing_edit", back_url=back_url)

    return render(
        request,
        "manage/publishing_form.html",
        {
            "publishing": publishing,
            "form": form,
            "back_url": back_url,
            "title_options": Title.objects.order_by("name").values_list("name", flat=True),
            "edition_count": publishing.edition_set.count() if publishing else 0,
        },
    )


@management_required
@require_POST
def publishing_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    publishing = get_object_or_404(Publishing, pk=pk)
    label = publishing_label(publishing)
    return delete_or_explain(
        request,
        publishing,
        back_url=safe_next_url(request, reverse("manage_publishings")),
        deleted_message=_("Publishing deleted: %(publishing)s") % {"publishing": label},
        # Edition.publishing and Issue.publishing are PROTECT: those have to be deleted (or moved) first.
        blocked_message=lambda: _in_use_message(label),
    )


def _search(publishings: QuerySet[Publishing], query: str) -> QuerySet[Publishing]:
    """The publishings whose publishing title or title (group) contains `query`."""
    return publishings.filter(Q(publishing_title__icontains=query) | Q(title__name__icontains=query))


def _in_use_message(name: str) -> str:
    """Why the publishing `name` cannot be deleted: editions or issues still belong to it."""
    return _("“%(name)s” cannot be deleted: it has editions or issues. Delete or move them first.") % {"name": name}


# ---------- "Create" dialogs and import helpers of the edition form (JSON APIs) ----------
#
# Each one validates with its form (the same rules as the Gestión pages and the models), creates the
# row and answers {"id", "label"} so the page can add it to its selects (the alias and artist APIs
# answer what they created, see each one); or 400 with
# {"errors": {field: [messages]}, "non_field_errors": [messages]}, the field names without the
# form's prefix. POST only, with the CSRF token like any form.


def _invalid(form: BaseForm) -> JsonResponse:
    errors = {name: [str(message) for message in messages] for name, messages in form.errors.items()}
    non_field = errors.pop(NON_FIELD_ERRORS, [])
    return JsonResponse({"errors": errors, "non_field_errors": non_field}, status=400)


def _create(request: HttpRequest, form: ModelForm[M], duplicate: str, *, created_label: str = "Creado") -> M | None:
    """Save the valid `form` with its history entry (save_with_history, "<created_label> desde
    Gestión."); None, with the error among the form's non-field errors, when a model rule refuses it or
    the database refuses it as a duplicate (`duplicate`: another request created the same row in the
    meantime). Any other refusal of the database (e.g. a foreign key to a row deleted meanwhile) is
    raised again, as save_logged does; the dialogs answer a response without errors with their generic
    "try again" message. Not save_logged itself: that one puts the duplicate on the name field, which
    the publishing form does not have."""
    try:
        return save_with_history(request, form, created_label=created_label)
    except ValidationError as exc:  # Publishing.save() checks duplicates too
        form.add_error(None, exc)
        return None
    except IntegrityError as error:
        if not is_duplicate_key(error):
            raise
        form.add_error(None, duplicate)
        return None


@management_required
@require_POST
def title_create_api(request: HttpRequest) -> JsonResponse:
    form = TitleDialogForm(request.POST)
    duplicate = _("A title with that name already exists.")
    title = _create(request, form, duplicate) if form.is_valid() else None
    if title is None:
        return _invalid(form)
    return JsonResponse({"id": title.pk, "label": title.name})


@management_required
@require_POST
def editorial_create_api(request: HttpRequest) -> JsonResponse:
    form = EditorialDialogForm(request.POST)
    duplicate = _("An editorial with that name already exists.")
    # Feminine, like the entries of the editorial pages (manage_editorials).
    editorial = _create(request, form, duplicate, created_label="Creada") if form.is_valid() else None
    if editorial is None:
        return _invalid(form)
    return JsonResponse({"id": editorial.pk, "label": editorial.name})


@management_required
@require_POST
def publishing_create_api(request: HttpRequest) -> JsonResponse:
    """Also answers the publishing title, which the edition form uses to name the edition's own issue,
    and the start date and the default format, which it proposes for the edition."""
    form = PublishingDialogForm(request.POST)
    duplicate = _("A publishing with these values already exists.")
    publishing = _create(request, form, duplicate) if form.is_valid() else None
    if publishing is None:
        return _invalid(form)
    return JsonResponse(
        {
            "id": publishing.pk,
            "label": publishing.select_label,
            "publishing_title": publishing.publishing_title,
            "date": publishing.date.isoformat(),
            "format": publishing.default_format,
        }
    )


@management_required
@require_POST
def editorial_alias_create_api(request: HttpRequest) -> JsonResponse:
    """Remember a catalogue's publisher name as an alias of an existing editorial, so the next import
    matches it. Answers {"id", "name", "editorial": {"id", "label"}, "created"}; remembering an alias
    the editorial already has answers it again ("created": false) and logs nothing."""
    form = EditorialAliasForm(request.POST)
    if not form.is_valid():
        return _invalid(form)
    try:
        with transaction.atomic():
            alias, created = EditorialAlias.objects.remember(form.cleaned_data["editorial"], form.cleaned_data["name"])
            if created:
                log_action(request, alias, ADDITION, f"Creado desde {ORIGIN}.")
    except ValidationError as exc:  # keyed by the form's fields (name, editorial)
        form.add_error(None, exc)
        return _invalid(form)
    except IntegrityError:  # another request remembered the same name in the meantime
        form.add_error("name", _("That alias already exists."))
        return _invalid(form)
    return JsonResponse(
        {
            "id": alias.pk,
            "name": alias.name,
            "editorial": {"id": alias.editorial_id, "label": alias.editorial.name},
            "created": created,
        }
    )


def _ensure_artists(request: HttpRequest, names: list[str]) -> list[tuple[Artist, bool]]:
    """Artist.objects.ensure_named(names), logging the ones created; all or nothing."""
    with transaction.atomic():
        results = Artist.objects.ensure_named(names)
        for artist, created in results:
            if created:
                log_action(request, artist, ADDITION, f"Creado desde {ORIGIN}.")
    return results


@management_required
@require_POST
def artists_create_api(request: HttpRequest) -> JsonResponse:
    """Create the artists named in the request (`new_artist-name`, repeated for several, e.g. every
    artist an import did not find). Answers, in the order asked, {"artists": [{"requested", "id",
    "name", "created"}]}: a name an artist already has (ignoring case, accents and repeated spaces)
    answers that artist, so repeating a request creates nothing twice."""
    form = ArtistCreateForm(request.POST)
    if not form.is_valid():
        return _invalid(form)
    names = form.cleaned_data["name"]
    try:
        results = _ensure_artists(request, names)
    except IntegrityError:
        # Another request created one of them in the meantime: a second attempt finds it by name.
        try:
            results = _ensure_artists(request, names)
        except IntegrityError:
            form.add_error(None, _("The artists could not be created. Try again."))
            return _invalid(form)
    return JsonResponse(
        {
            "artists": [
                {"requested": name, "id": artist.pk, "name": artist.name, "created": created}
                for name, (artist, created) in zip(names, results, strict=True)
            ]
        }
    )
