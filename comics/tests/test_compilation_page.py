"""The public page of a compilation lists its issues as rows: order number, cover of the issue's main
edition (or a placeholder), title and release date."""

import re

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import translation
from django.utils.html import strip_tags

from comics.models import CollectedIssue, Issue

from .base import ComiTestCase
from .factories import make_edition, make_publishing, make_user
from .test_main_edition import set_thumbnail


class CompilationPageTests(ComiTestCase):
    def setUp(self) -> None:
        self.client.force_login(make_user())
        self.publishing = make_publishing(publishing_title="Spawn")
        self.compilation = make_edition()
        self.url = reverse("comics_edition_detail", args=[self.compilation.pk])

    def issue(self, number: str, release_date: str, thumbnail: str = "") -> Issue:
        """An issue of the publishing with one edition, which has a cover if `thumbnail` is given."""
        edition = make_edition(publishing=self.publishing, number=number, release_date=release_date)
        if thumbnail:
            set_thumbnail(edition, thumbnail)
        return edition.issue

    def collect(self, *issues: Issue) -> None:
        """Add `issues` to the compilation, in that order."""
        start = self.compilation.collected_entries.count() + 1
        for order, issue in enumerate(issues, start=start):
            CollectedIssue.objects.create(edition=self.compilation, issue=issue, order=order)
        self.compilation.sync_compilation_state()

    def rows(self) -> list[str]:
        """The HTML of each row, in the order of the page."""
        html = self.client.get(self.url).content.decode()
        return re.findall(r'<li class="arc-reading-item">.*?</li>', html, flags=re.DOTALL)

    def test_rows_in_reading_order_with_cover_title_and_date(self) -> None:
        second = self.issue("2", "1997-01-15", thumbnail="two.jpg")
        first = self.issue("1", "1996-12-01", thumbnail="one.jpg")
        self.collect(second, first)
        rows = self.rows()
        self.assertEqual(
            [" ".join(strip_tags(row).split()) for row in rows], [f"1 {second} Jan 1997", f"2 {first} Dec 1996"]
        )
        self.assertIn('src="/media/images/thumbnails/two.jpg"', rows[0])
        self.assertIn('src="/media/images/thumbnails/one.jpg"', rows[1])

    def test_a_placeholder_without_a_cover_and_no_date_without_editions(self) -> None:
        self.collect(self.issue("1", "1996-12-01"), Issue.objects.create(publishing=self.publishing, number="2"))
        bare, empty = self.rows()
        for row in (bare, empty):
            self.assertNotIn("<img", row)
            self.assertIn('aria-hidden="true">image</span>', row)
        self.assertIn("Dec 1996", bare)
        self.assertNotIn("arc-reading-item__date", empty)

    def test_the_date_is_in_the_active_language(self) -> None:
        self.collect(self.issue("1", "1996-12-01"))
        with translation.override("es"):
            html = self.client.get(self.url, headers={"accept-language": "es"}).content.decode()
        self.assertIn("dic 1996", html.lower())

    def test_the_queries_do_not_grow_with_the_issues(self) -> None:
        counts = []
        for numbers in (range(1, 2), range(2, 7)):
            self.collect(*(self.issue(str(number), "2000-01-01", f"{number}.jpg") for number in numbers))
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self.client.get(self.url).status_code, 200)
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    def test_a_single_issue_has_no_rows(self) -> None:
        self.assertEqual(self.rows(), [])
