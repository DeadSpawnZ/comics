"""After a rejected edit, the Gestión article, piece, publishing and reading arc pages keep showing the
stored row in their header (breadcrumb and delete button), not the values that were submitted: the
form validates into a copy of the row. A valid edit still saves the real row."""

import json
from unittest import mock

from django.contrib.admin.models import LogEntry
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.urls import reverse

from comics.models import Article, Collectable, Publishing, ReadingArc, Title
from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import (
    image_upload,
    make_article,
    make_collectable,
    make_dealer,
    make_edition,
    make_editorial,
    make_publishing,
    make_title,
    make_user,
)


class RejectedHeaderTestCase(ComiTestCase):
    """A signed-in Gestión user and the assertions on the header of an edit page."""

    def setUp(self) -> None:
        self.manager = make_user(role=ADMINISTRATORS)
        self.client.force_login(self.manager)

    def messages(self, response: HttpResponse) -> list[str]:
        """The flash messages queued by the request of `response`, as text."""
        return [str(message) for message in get_messages(response.wsgi_request)]

    def assert_header(self, response: HttpResponse, name: str) -> None:
        """`response` is the form shown again, with `name` in its breadcrumb and delete button."""
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<span class="is-current">{name}</span>', html=True)
        self.assertContains(response, f'data-delete-name="{name}"')


class ArticleHeaderTests(RejectedHeaderTestCase):
    """Article names may repeat, so a field error is the only rejection of the form."""

    def setUp(self) -> None:
        super().setUp()
        self.article = make_article(name="Spawn figure")
        self.url = reverse("manage_article_edit", args=[self.article.pk])

    def data(self, **fields: object) -> dict[str, object]:
        """A valid article post, with `fields` replacing or adding values."""
        values: dict[str, object] = {"name": "Spawn figure", "category": "figure", "limited_to": "", "description": ""}
        values.update(fields)
        return values

    def test_a_rejected_upload_is_not_shown_as_the_current_image(self) -> None:
        response = self.client.post(self.url, self.data(limited_to="0", image=image_upload()))
        self.assertEqual(set(response.context["form"].errors), {"limited_to"})
        self.assertNotContains(response, 'alt="Current image"')
        self.assertContains(response, 'id="image-placeholder"')
        self.assertFalse(Article.objects.get(pk=self.article.pk).image)

    def test_a_valid_edit_saves_the_stored_row(self) -> None:
        response = self.client.post(self.url, self.data(name="Renamed"))
        self.assertEqual(response.status_code, 302)
        self.article.refresh_from_db()
        self.assertEqual(self.article.name, "Renamed")
        self.assertEqual(self.messages(response), ["Article saved: Renamed"])


class PieceHeaderTests(RejectedHeaderTestCase):
    """The header of a piece names its stored article."""

    def setUp(self) -> None:
        super().setUp()
        self.collector = make_user()
        self.shop = make_dealer(owner=self.collector)
        self.spawn = make_article(name="Spawn figure")
        self.venom = make_article(name="Venom pin")
        self.piece = make_collectable(collector=self.collector, article=self.venom, participant=self.shop)
        self.url = reverse("manage_collectable_edit", args=[self.piece.pk])

    def data(self, **fields: object) -> dict[str, object]:
        """A valid post moving the piece to the Spawn figure, with `fields` replacing or adding values."""
        values: dict[str, object] = {
            "collector": self.collector.pk,
            "article": self.spawn.pk,
            "trade_type": Collectable.TradeChoices.BUYING,
            "trade_date": "2024-05-10",
            "amount": "100.00",
            "participant": self.shop.pk,
            "valuation": "0",
            "notes": "",
        }
        values.update(fields)
        return values

    def assert_unchanged(self) -> None:
        """The piece is still the stored one and nothing was logged."""
        self.piece.refresh_from_db()
        self.assertEqual(self.piece.article, self.venom)
        self.assertFalse(LogEntry.objects.exists())

    def test_a_duplicate_piece_keeps_the_stored_article(self) -> None:
        make_collectable(
            collector=self.collector,
            article=self.spawn,
            participant=self.shop,
            trade_date="2024-05-10",
            amount="100.00",
        )
        response = self.client.post(self.url, self.data())
        self.assertEqual(
            response.context["form"].non_field_errors(),
            ["That piece is already registered (same article, date, amount, type and participant)."],
        )
        self.assert_header(response, "Venom pin")
        self.assert_unchanged()

    def test_a_refusal_on_save_keeps_the_stored_article(self) -> None:
        with mock.patch.object(Collectable, "save", side_effect=ValidationError("Refused meanwhile")):
            response = self.client.post(self.url, self.data())
        self.assertEqual(response.context["form"].non_field_errors(), ["Refused meanwhile"])
        self.assert_header(response, "Venom pin")
        self.assert_unchanged()

    def test_a_valid_edit_saves_the_stored_row(self) -> None:
        response = self.client.post(self.url, self.data(save_continue="1"))
        self.assertTrue(response["Location"].startswith(f"{self.url}?"))
        self.piece.refresh_from_db()
        self.assertEqual(self.piece.article, self.spawn)
        self.assertEqual(self.messages(response), ["Piece saved: Spawn figure"])
        self.assertEqual(Collectable.objects.count(), 1)

    def test_save_and_add_another_after_an_edit_carries_the_saved_values(self) -> None:
        response = self.client.post(self.url, self.data(save_add_another="1"))
        self.assertTrue(response["Location"].startswith(f"{reverse('manage_collectable_new')}?"))
        self.assertIn(f"participant={self.shop.pk}", response["Location"])
        self.piece.refresh_from_db()
        self.assertEqual(self.piece.article, self.spawn)
        self.assertEqual(Collectable.objects.count(), 1)


class PublishingHeaderTests(RejectedHeaderTestCase):
    """The header of a publishing shows its stored publishing title."""

    def setUp(self) -> None:
        super().setUp()
        self.image = make_editorial(name="Image")
        self.title = make_title(name="Saga group")
        self.publishing = make_publishing(
            publishing_title="Saga", year=2012, serie="1st", title=self.title, editorials=[self.image]
        )
        self.url = reverse("manage_publishing_edit", args=[self.publishing.pk])

    def data(self, **values: object) -> dict[str, object]:
        """A valid post renaming the publishing, with `values` replacing or adding fields."""
        data: dict[str, object] = {
            "publishing_title": "Renamed",
            "title_name": "Saga group",
            "serie": "1st",
            "language": "en",
            "series_type": "ongoing",
            "date": "2012-03-14",
            "year": "2012",
            "editorials": [self.image.pk],
        }
        data.update(values)
        return data

    def assert_unchanged(self) -> None:
        """The publishing keeps its stored title and title (group)."""
        self.publishing.refresh_from_db()
        self.assertEqual((self.publishing.publishing_title, self.publishing.title), ("Saga", self.title))

    def test_a_duplicate_publishing_keeps_the_stored_title(self) -> None:
        make_publishing(publishing_title="Renamed", year=2012, serie="1st", language="en", series_type="ongoing")
        response = self.client.post(self.url, self.data())
        self.assertEqual(
            response.context["form"].non_field_errors(),
            ["A publishing with that title, year, series and language already exists for this kind of series."],
        )
        self.assert_header(response, "Saga")
        self.assert_unchanged()

    def test_a_refusal_on_save_keeps_the_stored_title_and_rolls_back_the_new_group(self) -> None:
        refusal = ValidationError("Duplicated publishing")
        with mock.patch.object(Publishing, "validate_duplicates", side_effect=refusal):
            response = self.client.post(self.url, self.data(title_name="Brand new"))
        self.assertEqual(response.context["form"].non_field_errors(), ["Duplicated publishing"])
        self.assert_header(response, "Saga")
        self.assert_unchanged()
        self.assertFalse(Title.objects.filter(name="Brand new").exists())

    def test_a_valid_edit_saves_the_stored_row(self) -> None:
        response = self.client.post(self.url, self.data(title_name="Brand new"))
        self.assertEqual(response.status_code, 302)
        self.publishing.refresh_from_db()
        self.assertEqual((self.publishing.publishing_title, self.publishing.title.name), ("Renamed", "Brand new"))
        self.assertEqual(self.messages(response), ["Publishing saved: Renamed (2012) 1st · EN · Image"])


class ArcHeaderTests(RejectedHeaderTestCase):
    """The header of a reading arc shows its stored name, whatever part of the post is rejected."""

    def setUp(self) -> None:
        super().setUp()
        self.first = make_edition().issue
        self.second = make_edition().issue
        self.arc = ReadingArc.objects.create(name="Origins")
        self.arc.set_issues([self.first.pk])
        self.url = reverse("manage_arc_edit", args=[self.arc.pk])

    def data(self, issues: list[int] | str | None = None, **fields: str) -> dict[str, str]:
        """A valid post renaming the arc; `issues` is a list of ids (sent as JSON) or the raw text to send."""
        ids = [self.first.pk, self.second.pk] if issues is None else issues
        values = {"name": "Renamed", "notes": "", "issues": ids if isinstance(ids, str) else json.dumps(ids)}
        values.update(fields)
        return values

    def assert_unchanged(self) -> None:
        """The arc keeps its stored name and issues."""
        self.arc.refresh_from_db()
        self.assertEqual(self.arc.name, "Origins")
        self.assertEqual(list(self.arc.entries.values_list("issue_id", flat=True)), [self.first.pk])

    def test_another_field_error_keeps_the_stored_name(self) -> None:
        # The name passes, so the form copies it to its instance before the notes are refused.
        response = self.client.post(self.url, self.data(notes="x" * 501))
        self.assertEqual(set(response.context["form"].errors), {"notes"})
        self.assert_header(response, "Origins")
        self.assert_unchanged()

    def test_a_duplicate_name_keeps_the_stored_name(self) -> None:
        ReadingArc.objects.create(name="Renamed")
        response = self.client.post(self.url, self.data())
        self.assertEqual(response.context["form"].errors, {"name": ["A reading arc with that name already exists."]})
        self.assert_header(response, "Origins")
        self.assert_unchanged()

    def test_an_issue_error_keeps_the_stored_name(self) -> None:
        # The name passes the form: the issues are refused by ReadingArc.clean_issue_ids.
        response = self.client.post(self.url, self.data(issues=[self.first.pk, self.first.pk]))
        self.assertEqual(response.context["issue_errors"], ["An issue is repeated in the reading arc."])
        self.assert_header(response, "Origins")
        self.assert_unchanged()

    def test_a_valid_edit_saves_the_stored_row(self) -> None:
        response = self.client.post(self.url, self.data())
        self.assertEqual(response.status_code, 302)
        self.arc.refresh_from_db()
        self.assertEqual(self.arc.name, "Renamed")
        self.assertEqual(list(self.arc.entries.values_list("issue_id", flat=True)), [self.first.pk, self.second.pk])
        self.assertEqual(self.messages(response), ["Reading arc saved: Renamed"])
