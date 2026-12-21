"""Gestión of the editorials (Editorial) and their aliases (EditorialAlias), the other names by which
the catalogue import matches a publisher. The aliases are edited inside the editorial's page. The
"Create editorial" dialog and the import box (manage_publishings.editorial_create_api and
editorial_alias_create_api) create them too."""

from __future__ import annotations

import copy
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import BaseEditorialAliasFormSet, EditorialAliasFormSet, EditorialForm
from comics.models import Editorial, EditorialAlias
from comics.views.manage_editions import PAGE_SIZE
from comics.views.utils import log_action, safe_next_url

ORIGIN = "Gestión"  # where the history entries say the change was made
ALIASES_PREFIX = "aliases"


@management_required
def editorial_list(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()
    editorials = Editorial.objects.with_usage_counts().prefetch_related("aliases")
    if query:
        # A subquery instead of a join: an editorial with several matching aliases is listed once.
        aliased = EditorialAlias.objects.filter(name__icontains=query).values("editorial")
        editorials = editorials.filter(Q(name__icontains=query) | Q(pk__in=aliased))
    page_obj = Paginator(editorials.order_by("name", "pk"), PAGE_SIZE).get_page(request.GET.get("page"))
    return render(
        request,
        "manage/editorial_list.html",
        {
            "page_obj": page_obj,
            "elided_page_range": page_obj.paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "query": query,
        },
    )


@management_required
def editorial_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    editorial = get_object_or_404(Editorial.objects.with_usage_counts(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_editorials"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name. The aliases share that copy, so they are checked against the
    # name being saved.
    form = EditorialForm(request.POST or None, instance=copy.copy(editorial))
    aliases = EditorialAliasFormSet(request.POST or None, instance=form.instance, prefix=ALIASES_PREFIX)
    if request.method == "POST":
        # The editorial first: validating it sets the name its aliases are compared with.
        editorial_valid = form.is_valid()
        if aliases.is_valid() and editorial_valid:
            saved = _save(request, form, aliases)
            if saved is not None:
                if editorial is None:
                    message = _("Editorial created: %(editorial)s")
                else:
                    message = _("Editorial saved: %(editorial)s")
                messages.success(request, message % {"editorial": saved})
                if "save_continue" in request.POST:
                    edit_url = reverse("manage_editorial_edit", args=[saved.pk])
                    return redirect(f"{edit_url}?{urlencode({'next': back_url})}")
                return redirect(back_url)
    return render(
        request,
        "manage/editorial_form.html",
        {"editorial": editorial, "form": form, "aliases": aliases, "back_url": back_url},
    )


@management_required
@require_POST
def editorial_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    back_url = safe_next_url(request, reverse("manage_editorials"))
    with transaction.atomic():
        # Publishing.editorials is a ManyToManyField: deleting a used editorial would silently drop it
        # from its publishings, so the publishings are counted here. The row is locked first: linking
        # it to a publishing checks its foreign key with a shared lock on this row (InnoDB), so no
        # publishing can start using it between the count and the deletion.
        editorial = get_object_or_404(Editorial.objects.select_for_update(), pk=pk)
        label = str(editorial)
        publishings = editorial.publishing_set.count()
        if not publishings:
            log_action(request, editorial, DELETION, f"Eliminada desde {ORIGIN}.")
            editorial.delete()  # its aliases go with it (CASCADE)
    if publishings:
        messages.error(request, _blocked_delete_message(label, publishings))
    else:
        messages.success(request, _("Editorial deleted: %(editorial)s") % {"editorial": label})
    return redirect(back_url)


def _save(request: HttpRequest, form: EditorialForm, aliases: BaseEditorialAliasFormSet) -> Editorial | None:
    """Save the editorial, its aliases and the history entry, atomically; None (with the error on the
    form) when the database refuses a name: another request saved the same one since the forms
    checked it, or MySQL's collation equates two aliases that name_key tells apart."""
    created = form.instance.pk is None
    saving_aliases = False  # which save the database refused
    try:
        with transaction.atomic():
            saved = form.save()
            saving_aliases = True
            aliases.save()  # the formset's instance is `saved`, so new aliases get its pk
            log_action(request, saved, ADDITION if created else CHANGE, _change_message(created, aliases))
    except IntegrityError:
        if saving_aliases:
            form.add_error(
                None, _("The aliases could not be saved: one of them matches another alias. Check them and try again.")
            )
        else:
            form.add_error("name", form.duplicate_message)
        return None
    return saved


def _change_message(created: bool, aliases: BaseEditorialAliasFormSet) -> str:
    """The history text of a save (in Spanish, like every Gestión entry): where it was made and, when
    the aliases changed, which ones were added, renamed (by their new name) or deleted. Call after
    aliases.save()."""
    changes = []
    if aliases.new_objects:
        changes.append(f"alias añadidos: {', '.join(alias.name for alias in aliases.new_objects)}")
    if aliases.changed_objects:
        changes.append(f"alias modificados: {', '.join(alias.name for alias, _fields in aliases.changed_objects)}")
    if aliases.deleted_objects:
        changes.append(f"alias eliminados: {', '.join(alias.name for alias in aliases.deleted_objects)}")
    detail = f" ({'; '.join(changes)})" if changes else ""
    return f"{'Creada' if created else 'Modificada'} desde {ORIGIN}{detail}."


def _blocked_delete_message(name: str, publishings: int) -> str:
    """Why the editorial `name` cannot be deleted: the publishings that list it. The count reuses the
    plural text of the editorial list's chip."""
    counted = ngettext("%(counter)s publishing", "%(counter)s publishings", publishings) % {"counter": publishings}
    return _("“%(name)s” cannot be deleted: it is the editorial of %(publishings)s.") % {
        "name": name,
        "publishings": counted,
    }
