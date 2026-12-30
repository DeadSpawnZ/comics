"""Regression pins for the Gestión reading arc CRUD before it moves onto the shared helpers of
comics.views.manage_crud. They complement test_malformed_input (malformed issue lists), test_catalogue
(creating an arc completes chronicler) and test_roles (who may open the pages), and only add what a
refactor of the list, save and delete steps could break."""

import json
from urllib.parse import urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.http import HttpResponse
from django.urls import reverse, reverse_lazy

from comics.models import Edition, Issue, ReadingArc

from .factories import make_collection, make_edition, make_user
from .manage_regression import UNSAFE_NEXT, RegressionCase
from .test_achievements import held


def make_arc(name: str = "Origins", issues: list[Issue] | None = None) -> ReadingArc:
    """A reading arc with `issues` in that order."""
    arc = ReadingArc.objects.create(name=name)
    arc.set_issues([issue.pk for issue in issues or []])
    return arc


def covered_issue(name: str) -> Issue:
    """An issue whose only edition has a thumbnail named `name`."""
    edition = make_edition()
    Edition.objects.filter(pk=edition.pk).update(thumbnail=f"images/thumbnails/{name}")
    return edition.issue


class ArcListPins(RegressionCase):
    """Template, cards (arc, total, capped cover strip), order by name and no pagination."""

    url = reverse_lazy("manage_arcs")

    def test_template_and_context_keys(self) -> None:
        self.assert_list_contract(self.url, "manage/arc_list.html", {"cards"})

    def test_cards_are_ordered_by_name_and_never_paginated(self) -> None:
        for index in range(26):
            make_arc(name=f"Arc {index:03d}")
        make_arc(name="A first one")
        cards = self.get(self.url).context["cards"]
        self.assertEqual(len(cards), 27)
        self.assertEqual([card["arc"].name for card in cards[:2]], ["A first one", "Arc 000"])
        self.assertEqual(set(cards[0]), {"arc", "total", "covers"})

    def test_total_counts_every_issue_and_the_strip_keeps_eight_covers(self) -> None:
        covered = [covered_issue(f"cover{index}.jpg") for index in range(9)]
        bare = make_edition().issue
        make_arc(issues=[bare, *covered])
        card = self.get(self.url).context["cards"][0]
        self.assertEqual(card["total"], 10)
        urls = [entry.cover_url for entry in card["covers"]]
        self.assertEqual(urls, [f"/media/images/thumbnails/cover{index}.jpg" for index in range(8)])


class ArcFormPins(RegressionCase):
    """Rendered context, messages, one history entry per save, `next` handling, issue errors,
    duplicates and what the header shows after a rejected edit."""

    new_url = reverse_lazy("manage_arc_new")

    def setUp(self) -> None:
        super().setUp()
        self.first = make_edition().issue
        self.second = make_edition().issue

    def data(self, issues: list[object] | str | None = None, **fields: str) -> dict[str, str]:
        """A valid post; `issues` is a list of ids (sent as JSON) or the raw text to send."""
        ids = [self.first.pk, self.second.pk] if issues is None else issues
        values = {"name": "Origins", "notes": "", "issues": ids if isinstance(ids, str) else json.dumps(ids)}
        values.update(fields)
        return values

    def edit_url(self, arc: ReadingArc) -> str:
        """The edit page of `arc`."""
        return reverse("manage_arc_edit", args=[arc.pk])

    def item(self, issue: Issue, cover: str | None = None) -> dict[str, object]:
        """`issue` as the page's script gets it (the date is the one make_edition gives)."""
        return {"id": issue.pk, "label": str(issue), "number": issue.number, "cover": cover, "date": "Jan 2000"}

    def issue_ids(self, arc: ReadingArc) -> list[int]:
        """The issue ids of `arc` in reading order."""
        return list(arc.entries.values_list("issue_id", flat=True))

    def test_new_page_context(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/arc_form.html")
        context = response.context
        rendered = (context["arc"], context["back_url"], context["issue_errors"])
        self.assertEqual(rendered, (None, reverse("manage_arcs"), []))
        self.assertEqual(context["form_data"], {"issuesUrl": reverse("manage_publishing_issues"), "issues": []})
        self.assertIn("publishings", context)
        self.assertContains(response, '<span class="is-current">New</span>', html=True)

    def test_edit_page_lists_the_issues_in_order_with_their_covers(self) -> None:
        covered = covered_issue("cover.jpg")
        arc = make_arc(issues=[covered, self.first])
        back = reverse("manage_arcs") + "?x=1"
        context = self.get(self.edit_url(arc), next=back).context
        self.assertEqual((context["arc"], context["back_url"]), (arc, back))
        expected = [
            self.item(covered, cover="/media/images/thumbnails/cover.jpg"),
            self.item(self.first),
        ]
        self.assertEqual(context["form_data"]["issues"], expected)

    def test_create_saves_the_issues_in_order_with_one_entry_and_a_message(self) -> None:
        response = self.client.post(self.new_url, self.data(issues=[self.second.pk, self.first.pk]))
        self.assert_redirect(response, reverse("manage_arcs"))
        arc = ReadingArc.objects.get()
        self.assertEqual(self.issue_ids(arc), [self.second.pk, self.first.pk])
        self.assertEqual(self.messages(response), ["Reading arc created: Origins"])
        self.assertEqual(self.entries(arc), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_create_with_save_continue_opens_the_edit_page_with_the_next(self) -> None:
        back = reverse("manage_arcs") + "?x=1"
        response = self.client.post(self.new_url, self.data(save_continue="1", next=back))
        self.assert_redirect(response, self.continue_url("manage_arc_edit", ReadingArc.objects.get().pk, back))

    def test_save_continue_without_next_carries_the_list(self) -> None:
        arc = make_arc()
        response = self.client.post(self.edit_url(arc), self.data(save_continue="1"))
        self.assert_redirect(response, self.continue_url("manage_arc_edit", arc.pk, reverse("manage_arcs")))

    def test_edit_replaces_the_issues_and_follows_a_safe_next(self) -> None:
        arc = make_arc(name="Old", issues=[self.first])
        back = reverse("manage_home")
        response = self.client.post(self.edit_url(arc), self.data(issues=[self.second.pk], next=back))
        self.assert_redirect(response, back)
        arc.refresh_from_db()
        self.assertEqual((arc.name, self.issue_ids(arc)), ("Origins", [self.second.pk]))
        self.assertEqual(self.messages(response), ["Reading arc saved: Origins"])
        self.assertEqual(self.entries(arc), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_next_goes_to_the_list(self) -> None:
        response = self.client.post(self.new_url, self.data(next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_arcs"))
        arc = make_arc(name="Other")
        response = self.client.post(self.edit_url(arc), self.data(name="Other", next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_arcs"))

    def test_an_empty_issue_list_is_saved(self) -> None:
        arc = make_arc(issues=[self.first])
        response = self.client.post(self.edit_url(arc), self.data(issues=""))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.issue_ids(arc), [])

    def assert_rejected(self, response: HttpResponse, issue_errors: list[str]) -> None:
        """Re-rendered with `issue_errors`, and nothing saved, logged or announced."""
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["issue_errors"], issue_errors)
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_issue_list_errors(self) -> None:
        missing = Issue.objects.order_by("-pk").first().pk + 1000
        cases = {
            "not json": ("[1,", ["The list of issues is not valid."]),
            "not a list": (json.dumps({"id": self.first.pk}), ["The list of issues is not valid."]),
            "repeated": ([self.first.pk, self.first.pk], ["An issue is repeated in the reading arc."]),
            "missing": ([self.first.pk, missing], ["One of the issues no longer exists."]),
            "both": (
                [missing, missing],
                ["An issue is repeated in the reading arc.", "One of the issues no longer exists."],
            ),
        }
        for label, (issues, errors) in cases.items():
            with self.subTest(label):
                self.assert_rejected(self.client.post(self.new_url, self.data(issues=issues)), errors)
        self.assertFalse(ReadingArc.objects.exists())

    def test_a_rejected_issue_list_keeps_the_existing_submitted_issues(self) -> None:
        missing = Issue.objects.order_by("-pk").first().pk + 1000
        covered = covered_issue("cover.jpg")
        response = self.client.post(self.new_url, self.data(issues=[self.second.pk, missing, covered.pk]))
        items = response.context["form_data"]["issues"]
        expected = [self.item(self.second), self.item(covered, cover="/media/images/thumbnails/cover.jpg")]
        self.assertEqual(items, expected)

    def test_invalid_form_saves_logs_and_announces_nothing(self) -> None:
        arc = make_arc(issues=[self.first])
        response = self.client.post(self.edit_url(arc), self.data(name="", issues=[self.second.pk]))
        self.assert_rejected(response, [])
        self.assertEqual(set(response.context["form"].errors), {"name"})
        arc.refresh_from_db()
        self.assertEqual((arc.name, self.issue_ids(arc)), ("Origins", [self.first.pk]))
        # A name that fails validation never reaches the instance: the header keeps the stored one.
        self.assertContains(response, '<span class="is-current">Origins</span>', html=True)

    def test_duplicate_name(self) -> None:
        make_arc(name="Origins")
        response = self.client.post(self.new_url, self.data())
        self.assertEqual(response.context["form"].errors, {"name": ["A reading arc with that name already exists."]})
        self.assertEqual(ReadingArc.objects.count(), 1)
        self.assertFalse(LogEntry.objects.exists())

    def test_rejected_rename_header_shows_the_stored_name(self) -> None:
        # The form validates into a copy: the header reads the stored arc, not the submitted name.
        make_arc(name="Taken")
        arc = make_arc(name="Origins")
        response = self.client.post(self.edit_url(arc), self.data(name="Taken"))
        self.assertEqual(set(response.context["form"].errors), {"name"})
        self.assertContains(response, '<span class="is-current">Origins</span>', html=True)
        response = self.client.post(self.edit_url(arc), self.data(name="Renamed", issues="[1,"))
        self.assertEqual(response.context["issue_errors"], ["The list of issues is not valid."])
        self.assertContains(response, '<span class="is-current">Origins</span>', html=True)
        arc.refresh_from_db()
        self.assertEqual(arc.name, "Origins")


class ArcOwnersPins(RegressionCase):
    """Editing an arc evaluates its owners after the commit (set_issues inserts without signals)."""

    def setUp(self) -> None:
        # Fixtures inside committed(): a pending evaluation would absorb the one under test.
        with self.committed():
            super().setUp()

    def test_editing_an_arc_into_an_owned_issue_completes_chronicler(self) -> None:
        with self.committed():
            reader = make_user()
            owned = make_edition()
            make_collection(collector=reader, edition=owned)
            arc = make_arc(issues=[make_edition().issue])
        self.assertEqual(held(reader, "chronicler"), 0)
        data = {"name": "Origins", "notes": "", "issues": json.dumps([owned.issue_id])}
        with self.committed():
            response = self.client.post(reverse("manage_arc_edit", args=[arc.pk]), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(held(reader, "chronicler"), 1)


class ArcDeletePins(RegressionCase):
    """POST only, message, one DELETION entry, `next` handling, entries removed and issues kept."""

    def setUp(self) -> None:
        super().setUp()
        self.issue = make_edition().issue
        self.arc = make_arc(issues=[self.issue])
        self.url = reverse("manage_arc_delete", args=[self.arc.pk])

    def test_get_is_not_allowed(self) -> None:
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertTrue(ReadingArc.objects.filter(pk=self.arc.pk).exists())

    def test_delete_with_a_safe_next(self) -> None:
        back = reverse("manage_arcs") + "?x=1"
        response = self.client.post(self.url, {"next": back})
        self.assert_redirect(response, back)
        self.assertFalse(ReadingArc.objects.exists())
        self.assertTrue(Issue.objects.filter(pk=self.issue.pk).exists())
        self.assertFalse(self.issue.arc_entries.exists())
        self.assertEqual(self.messages(response), ["Reading arc deleted: Origins"])
        self.assertEqual(self.entries(self.arc), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_or_missing_next_goes_to_the_list(self) -> None:
        response = self.client.post(self.url, {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_arcs"))
        other = make_arc(name="Other")
        response = self.client.post(reverse("manage_arc_delete", args=[other.pk]))
        self.assert_redirect(response, reverse("manage_arcs"))


class ArcPermissionPins(RegressionCase):
    """Writes refused to non-Gestión users and anonymous visitors, and missing arcs not found."""

    def setUp(self) -> None:
        super().setUp()
        self.arc = make_arc()
        self.url = reverse("manage_arc_delete", args=[self.arc.pk])

    def test_writes_need_the_gestion_permission(self) -> None:
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assertEqual(self.client.post(reverse("manage_arc_new"), {"name": "New", "issues": "[]"}).status_code, 403)
        self.client.logout()
        login = f"{reverse('login')}?{urlencode({'next': self.url})}"
        self.assert_redirect(self.client.post(self.url), login)
        self.assertEqual(list(ReadingArc.objects.values_list("name", flat=True)), ["Origins"])
        self.assertFalse(LogEntry.objects.exists())

    def test_missing_arcs_are_not_found(self) -> None:
        missing = self.arc.pk + 1000
        edit, delete = reverse("manage_arc_edit", args=[missing]), reverse("manage_arc_delete", args=[missing])
        for method, url in (("get", edit), ("post", edit), ("post", delete)):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url, {"name": "New", "issues": "[]"}).status_code, 404)
        self.assertFalse(LogEntry.objects.exists())
