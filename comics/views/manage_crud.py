"""Plain helpers shared by the Gestión CRUD views: the searchable, paginated list, saving a form
together with its history entry, the redirect after a save, and deleting a row with its history
entry or explaining why it is still in use."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Model, ProtectedError, QuerySet
from django.forms import BaseModelForm
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import Promise

from comics.db_errors import is_duplicate_key
from comics.views.listing import page_context
from comics.views.utils import log_action

ORIGIN = "Gestión"  # where the history entries say the change was made

M = TypeVar("M", bound=Model)


def list_context(
    request: HttpRequest, objects: QuerySet[M], search: Callable[[QuerySet[M], str], QuerySet[M]]
) -> dict[str, Any]:
    """The context of a Gestión list page: the requested `page` of `objects` (already ordered), narrowed
    by `search` when the `q` parameter has text, with its elided page range and the stripped query."""
    query = request.GET.get("q", "").strip()
    if query:
        objects = search(objects, query)
    return {**page_context(request, objects), "query": query}


def save_logged(
    request: HttpRequest,
    form: BaseModelForm[M],
    *,
    duplicate_message: str | Promise,
    on_refused: Callable[[], None] | None = None,
    after_save: Callable[[M], object] | None = None,
) -> M | None:
    """Save the valid `form` and its history entry, like save_with_history (which runs `after_save`
    inside the same transaction). Return None, with `duplicate_message` on the name field, when the
    database refuses the name as a duplicate: another request saved the same one after the form
    checked it. The refusal rolls the whole transaction back, so nothing `after_save` did (rows written,
    work scheduled for after the commit) remains. Any other refusal (e.g. a foreign key to a row
    deleted meanwhile) is raised again, as save_with_history does. A rule the model checks again in
    save() (ValidationError) also returns None, with its own message on the form. `on_refused` runs
    first on every IntegrityError, duplicate or not, and on that ValidationError, e.g. to remove a file
    the refused save had already written; other errors (e.g. an OperationalError) do not run it."""
    try:
        return save_with_history(request, form, after_save=after_save)
    except IntegrityError as error:
        if on_refused is not None:
            on_refused()
        if not is_duplicate_key(error):
            raise
        form.add_error("name", duplicate_message)
        return None
    except ValidationError as error:
        if on_refused is not None:
            on_refused()
        form.add_error(None, error)
        return None


def save_with_history(
    request: HttpRequest,
    form: BaseModelForm[M],
    *,
    after_save: Callable[[M], object] | None = None,
    created_label: str = "Creado",
) -> M:
    """Save the valid `form` and its history entry ("Creado"/"Modificado desde Gestión."), atomically.
    `created_label` replaces "Creado", e.g. "Creada" for a model whose Spanish name is feminine.
    `after_save` runs with the saved row inside the same transaction, before the entry is written,
    e.g. to save its related rows or schedule work for after the commit. A refusal of the database
    (IntegrityError) is raised; save_logged turns a duplicate name into a form error instead. Whether
    the entry is an addition is decided on each call from `form.instance.pk`, which a failed INSERT
    leaves unset, so a retry of a refused creation (save_with_fresh_code) still logs one."""
    created = form.instance.pk is None
    with transaction.atomic():
        saved = form.save()
        if after_save is not None:
            after_save(saved)
        label = created_label if created else "Modificado"
        log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde {ORIGIN}.")
    return saved


def edit_url(edit_url_name: str, pk: int, back_url: str) -> str:
    """The edit page `edit_url_name` of the row `pk`, which goes back to `back_url` (its `next`)."""
    return f"{reverse(edit_url_name, args=[pk])}?{urlencode({'next': back_url})}"


def saved_redirect(
    request: HttpRequest, saved: Model, message: str, *, edit_url_name: str, back_url: str
) -> HttpResponseRedirect:
    """Show the success `message` and go back to `back_url`; with "Save and continue editing"
    (`save_continue` in the post), open the edit page `edit_url_name` of `saved` instead, which keeps
    `back_url` as its `next`."""
    messages.success(request, message)
    if "save_continue" in request.POST:
        return redirect(edit_url(edit_url_name, saved.pk, back_url))
    return redirect(back_url)


def delete_with_history(request: HttpRequest, obj: Model, *, delete: Callable[[], object] | None = None) -> None:
    """Delete `obj` and log it ("Eliminado desde Gestión."), atomically: a deletion that raises logs
    nothing. `delete` replaces obj.delete() (e.g. to remove its files too, or to refuse it) and runs
    inside the transaction."""
    with transaction.atomic():
        log_action(request, obj, DELETION, f"Eliminado desde {ORIGIN}.")
        (delete or obj.delete)()


def delete_or_explain(
    request: HttpRequest,
    obj: Model,
    *,
    back_url: str,
    deleted_message: str,
    blocked_message: Callable[[], str],
    delete: Callable[[], object] | None = None,
    refused: tuple[type[Exception], ...] = (ProtectedError,),
) -> HttpResponseRedirect:
    """Delete `obj` with its history entry (delete_with_history, which runs `delete`), then show
    `deleted_message` and go back to `back_url`. When the deletion raises one of `refused` (by default
    the ProtectedError of a PROTECT foreign key), nothing is deleted or logged and the error
    `blocked_message()` is shown instead; it is called after the rollback, so it can count what still
    uses `obj`."""
    try:
        delete_with_history(request, obj, delete=delete)
    except refused:
        messages.error(request, blocked_message())
    else:
        messages.success(request, deleted_message)
    return redirect(back_url)
