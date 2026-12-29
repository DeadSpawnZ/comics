"""Plain helpers shared by the simple Gestión CRUDs (participants, titles, artists and editorials): the
searchable, paginated list, saving a form together with its history entry, the redirect after a save,
and deleting a row or explaining why it is still in use."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Model, ProtectedError, QuerySet
from django.forms import BaseModelForm
from django.http import HttpRequest, HttpResponseRedirect
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.functional import Promise

from comics.views.manage_editions import PAGE_SIZE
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
    page_obj = Paginator(objects, PAGE_SIZE).get_page(request.GET.get("page"))
    return {
        "page_obj": page_obj,
        "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
        "query": query,
    }


def save_logged(
    request: HttpRequest,
    form: BaseModelForm,
    *,
    duplicate_message: str | Promise,
    on_refused: Callable[[], None] | None = None,
) -> Model | None:
    """Save the valid `form` and its history entry ("Creado"/"Modificado desde Gestión."), atomically.
    Return None, with `duplicate_message` on the name field, when the database refuses the name: another
    request saved the same one after the form checked it. The same for a rule the model checks again in
    save() (ValidationError), with its own message. `on_refused` runs first in those cases, e.g. to
    remove a file the refused save had already written."""
    created = form.instance.pk is None
    try:
        with transaction.atomic():
            saved = form.save()
            label = "Creado" if created else "Modificado"
            log_action(request, saved, ADDITION if created else CHANGE, f"{label} desde {ORIGIN}.")
    except IntegrityError:
        if on_refused is not None:
            on_refused()
        form.add_error("name", duplicate_message)
        return None
    except ValidationError as error:
        if on_refused is not None:
            on_refused()
        form.add_error(None, error)
        return None
    return saved


def saved_redirect(
    request: HttpRequest, saved: Model, message: str, *, edit_url_name: str, back_url: str
) -> HttpResponseRedirect:
    """Show the success `message` and go back to `back_url`; with "Save and continue editing"
    (`save_continue` in the post), open the edit page `edit_url_name` of `saved` instead, which keeps
    `back_url` as its `next`."""
    messages.success(request, message)
    if "save_continue" in request.POST:
        return redirect(f"{reverse(edit_url_name, args=[saved.pk])}?{urlencode({'next': back_url})}")
    return redirect(back_url)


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
    """Delete `obj` and log it ("Eliminado desde Gestión."), atomically, then show `deleted_message` and
    go back to `back_url`. When the deletion raises one of `refused` (by default the ProtectedError of a
    PROTECT foreign key), nothing is deleted or logged and the error `blocked_message()` is shown
    instead; it is called after the rollback, so it can count what still uses `obj`. `delete` replaces
    obj.delete() (e.g. to remove its files too) and runs inside the transaction."""
    try:
        with transaction.atomic():
            log_action(request, obj, DELETION, f"Eliminado desde {ORIGIN}.")
            (delete or obj.delete)()
    except refused:
        messages.error(request, blocked_message())
    else:
        messages.success(request, deleted_message)
    return redirect(back_url)
