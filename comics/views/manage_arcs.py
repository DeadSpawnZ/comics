"""Gestión: reading arcs (a named, ordered sequence of issues to read, possibly across titles and
publishings). Saving an arc also replaces its issues and re-evaluates its owners' achievements."""

from __future__ import annotations

import copy
import json
from typing import Any

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from comics.achievements.engine import schedule_reading_arc_owners
from comics.decorators import management_required
from comics.forms import ReadingArcForm, publishing_choices
from comics.models import Issue, ReadingArc, ReadingArcEntry
from comics.views.manage_crud import delete_with_history, save_logged, saved_redirect
from comics.views.utils import safe_next_url

COVER_STRIP_SIZE = 8


def _entry_payload(entry: ReadingArcEntry) -> dict[str, Any]:
    return {"id": entry.issue_id, "label": str(entry.issue), "cover": entry.cover_url}


@management_required
def arc_list(request: HttpRequest) -> HttpResponse:
    # Every arc as a card with its covers: no search or pages, so not list_context.
    cards = []
    for arc in ReadingArc.objects.all():
        entries = arc.entries_with_covers()
        cards.append(
            {
                "arc": arc,
                "total": len(entries),
                "covers": [entry for entry in entries if entry.cover_url][:COVER_STRIP_SIZE],
            }
        )
    return render(request, "manage/arc_list.html", {"cards": cards})


@management_required
def arc_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    arc = get_object_or_404(ReadingArc, pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_arcs"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name.
    form = ReadingArcForm(request.POST or None, instance=copy.copy(arc))
    issue_errors = []

    if request.method == "POST":
        try:
            issue_ids = json.loads(request.POST.get("issues") or "[]")
            if not isinstance(issue_ids, list):
                raise ValueError
        except ValueError:
            issue_ids = []
            issue_errors.append(_("The list of issues is not valid."))

        if form.is_valid() and not issue_errors:
            try:
                # The form's instance already holds the posted name and notes.
                cleaned_ids = form.instance.clean_issue_ids(issue_ids)
            except ValidationError as exc:
                issue_errors.extend(exc.messages)
            else:

                def save_issues(saved: ReadingArc) -> None:
                    saved.set_issues(cleaned_ids)
                    # set_issues inserts in bulk (no signals): owners may have completed it.
                    schedule_reading_arc_owners(saved.pk)

                # A name another request saved after the form checked it becomes the form's error.
                saved = save_logged(request, form, duplicate_message=form.duplicate_message, after_save=save_issues)
                if saved is not None:
                    message = _("Reading arc created: %(arc)s") if arc is None else _("Reading arc saved: %(arc)s")
                    return saved_redirect(
                        request, saved, message % {"arc": saved}, edit_url_name="manage_arc_edit", back_url=back_url
                    )

        # Keep what the user submitted when the form is shown again with errors. Only real ids are
        # kept: the list comes from the client and may hold anything (strings, lists, objects).
        submitted_ids = [i for i in issue_ids if isinstance(i, int) and not isinstance(i, bool)]
        submitted = {issue.pk: issue for issue in Issue.objects.filter(pk__in=submitted_ids)}
        items = [{"id": pk, "label": str(submitted[pk])} for pk in submitted_ids if pk in submitted]
    else:
        items = [_entry_payload(entry) for entry in arc.entries_with_covers()] if arc else []

    return render(
        request,
        "manage/arc_form.html",
        {
            "arc": arc,
            "form": form,
            "issue_errors": issue_errors,
            "back_url": back_url,
            "publishings": publishing_choices(),
            "form_data": {"issuesUrl": reverse("manage_publishing_issues"), "issues": items},
        },
    )


@management_required
@require_POST
def arc_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    arc = get_object_or_404(ReadingArc, pk=pk)
    label = str(arc)
    # Not delete_or_explain: nothing protects an arc (its entries cascade), so there is no refusal.
    delete_with_history(request, arc)
    messages.success(request, _("Reading arc deleted: %(arc)s") % {"arc": label})
    return redirect(safe_next_url(request, reverse("manage_arcs")))
