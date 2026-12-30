"""The cover and date of each issue in the Gestión lists of issues (issue_picker.js): the
publishing_issues API and the edition form of a compilation, also when it is shown again with errors.
The arc form is covered by test_regression_manage_arcs, and which edition represents an issue by
test_main_edition."""

import json
from typing import Any

from django.db import connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import translation

from comics.models import CollectedIssue, Edition, Issue, ReadingArc
from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_edition, make_publishing, make_user
from .test_main_edition import set_thumbnail
from .test_versions import gestion_data


class IssuePayloadCase(ComiTestCase):
    """A publishing with issue 1 (cover, Dec 1996), issue 2 (no cover) and issue 3 (no editions)."""

    def setUp(self) -> None:
        self.client.force_login(make_user(role=ADMINISTRATORS))
        self.publishing = make_publishing(publishing_title="Spawn")
        first = make_edition(publishing=self.publishing, number="1", release_date="1996-12-01")
        self.cover = set_thumbnail(first, "a.jpg")
        self.covered = first.issue
        self.bare = make_edition(publishing=self.publishing, number="2", release_date="1997-01-15").issue
        self.empty = Issue.objects.create(publishing=self.publishing, number="3")

    def item(self, issue: Issue, cover: str | None, date: str | None) -> dict[str, Any]:
        return {"id": issue.pk, "label": str(issue), "number": issue.number, "cover": cover, "date": date}

    def add_issues(self, count: int) -> list[Issue]:
        """`count` more issues of the publishing, from number 10 on, each with a cover and a variant."""
        issues = []
        for number in range(10, 10 + count):
            edition = make_edition(publishing=self.publishing, number=str(number))
            make_edition(publishing=self.publishing, number=str(number), variant="B")
            set_thumbnail(edition, f"{number}.jpg")
            issues.append(edition.issue)
        return issues

    def count_queries(self, url: str) -> int:
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(url).status_code, 200)
        return len(queries)


class PublishingIssuesApiTests(IssuePayloadCase):
    def setUp(self) -> None:
        super().setUp()
        self.url = f"{reverse('manage_publishing_issues')}?publishing={self.publishing.pk}"

    def test_each_issue_has_its_cover_and_date(self) -> None:
        self.assertEqual(
            self.client.get(self.url).json()["results"],
            [
                self.item(self.covered, self.cover, "Dec 1996"),
                self.item(self.bare, None, "Jan 1997"),
                self.item(self.empty, None, None),
            ],
        )

    def test_the_date_is_in_the_active_language(self) -> None:
        with translation.override("es"):
            response = self.client.get(self.url, headers={"accept-language": "es"})
        self.assertEqual(response.json()["results"][0]["date"].lower(), "dic 1996")

    def test_the_queries_do_not_grow_with_the_issues(self) -> None:
        before = self.count_queries(self.url)
        self.add_issues(5)
        self.assertEqual(self.count_queries(self.url), before)


class CompilationFormTests(IssuePayloadCase):
    def setUp(self) -> None:
        super().setUp()
        self.compilation = make_edition()
        self.collect([self.bare, self.covered])
        self.url = reverse("manage_edition_edit", args=[self.compilation.pk])

    def collect(self, issues: list[Issue]) -> None:
        """Make the compilation collect `issues`, in that order."""
        self.compilation.collected_entries.all().delete()
        for order, issue in enumerate(issues, start=1):
            CollectedIssue.objects.create(edition=self.compilation, issue=issue, order=order)
        self.compilation.sync_compilation_state()

    def assert_collected(self, response: HttpResponse, *items: dict[str, Any]) -> None:
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form_data"]["collected"], list(items))

    def test_a_saved_compilation(self) -> None:
        response = self.client.get(self.url)
        self.assert_collected(
            response, self.item(self.bare, None, "Jan 1997"), self.item(self.covered, self.cover, "Dec 1996")
        )
        self.assertContains(response, 'id="collected-preview" hidden')

    def test_shown_again_with_errors(self) -> None:
        collected = json.dumps([self.covered.pk, self.empty.pk])
        edition = Edition.objects.get(pk=self.compilation.pk)
        data = gestion_data(edition, content="compilation", collected=collected, release_date="not a date")
        response = self.client.post(self.url, data)
        self.assertIn("release_date", response.context["form"].errors)
        self.assert_collected(
            response, self.item(self.covered, self.cover, "Dec 1996"), self.item(self.empty, None, None)
        )

    def test_the_queries_do_not_grow_with_the_issues(self) -> None:
        before = self.count_queries(self.url)
        self.collect([self.bare, self.covered, *self.add_issues(5)])
        self.assertEqual(self.count_queries(self.url), before)


class ArcFormTests(IssuePayloadCase):
    """What test_regression_manage_arcs does not pin."""

    def test_the_queries_do_not_grow_with_the_issues(self) -> None:
        arc = ReadingArc.objects.create(name="Origins")
        arc.set_issues([self.covered.pk])
        url = reverse("manage_arc_edit", args=[arc.pk])
        before = self.count_queries(url)
        arc.set_issues([self.covered.pk, *(issue.pk for issue in self.add_issues(5))])
        self.assertEqual(self.count_queries(url), before)
        self.assertContains(self.client.get(url), 'id="arc-preview" hidden')

    def test_the_queries_do_not_grow_when_shown_again_with_errors(self) -> None:
        issue_ids = [issue.pk for issue in self.add_issues(5)]
        counts = []
        for posted in (issue_ids[:1], issue_ids):
            with CaptureQueriesContext(connection) as queries:
                response = self.client.post(reverse("manage_arc_new"), {"name": "", "issues": json.dumps(posted)})
            self.assertEqual(len(response.context["form_data"]["issues"]), len(posted))
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])
