"""Regression pins for the Gestión publishing CRUD and the "Create" JSON APIs of the edition form.

The publishing list, form and delete, and the APIs that go through `_create` (plus the alias and
artist ones), before they move onto the shared helpers of comics.views.manage_crud. They complement
test_publishing_dialogs, test_publishing_series_type, test_import_aliases_artists and test_roles,
and only add what a refactor of the list, save and delete steps could break."""

from unittest import mock
from urllib.parse import urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.forms import EditorialDialogForm, PublishingDialogForm, TitleDialogForm
from comics.models import EditorialAlias, Publishing, Title
from comics.models.catalog import EditorialAliasManager

from .factories import make_edition, make_editorial, make_publishing, make_title, make_user
from .manage_regression import PAGE_SIZE, RECENT_COUNT, UNSAFE_NEXT, RegressionCase


def all_entries() -> list[tuple[str, int, str]]:
    """(model, action flag, change message) of every history entry, oldest first."""
    return list(LogEntry.objects.order_by("pk").values_list("content_type__model", "action_flag", "change_message"))


# ---------- List ----------


class PublishingListPins(RegressionCase):
    """Template, context keys, order, search, language filter, recent block and pagination."""

    url = reverse_lazy("manage_publishings")

    def titles(self, response: HttpResponse) -> list[str]:
        """Label "<publishing title> <year> <series>" of each publishing on the listed page."""
        return [f"{item.publishing_title} {item.year} {item.serie}" for item in response.context["page_obj"]]

    def test_template_and_context_keys(self) -> None:
        keys = {"recent", "page_obj", "elided_page_range", "query", "language", "language_choices"}
        self.assert_list_contract(self.url, "manage/publishing_list.html", keys)

    def test_order_is_title_then_year_then_series(self) -> None:
        make_publishing(publishing_title="Batman", year=2016, serie="3rd")
        make_publishing(publishing_title="Batman", year=2011, serie="2nd")
        make_publishing(publishing_title="Batman", year=2011, serie="1st")
        make_publishing(publishing_title="Aquaman", year=2020, serie="1st")
        self.assertEqual(
            self.titles(self.get(self.url)),
            ["Aquaman 2020 1st", "Batman 2011 1st", "Batman 2011 2nd", "Batman 2016 3rd"],
        )

    def test_search_by_publishing_title_or_title_is_stripped(self) -> None:
        make_publishing(publishing_title="Detective Comics", year=1990, title=make_title(name="Batman"))
        make_publishing(publishing_title="Spawn", year=1992)
        response = self.get(self.url, q="  batman ")
        self.assertEqual((self.titles(response), response.context["query"]), (["Detective Comics 1990 1st"], "batman"))
        self.assertEqual(self.titles(self.get(self.url, q="spa")), ["Spawn 1992 1st"])
        self.assertEqual(self.titles(self.get(self.url, q="nothing-like-this")), [])

    def test_language_filter_is_not_validated(self) -> None:
        make_publishing(publishing_title="Batman", language="en")
        make_publishing(publishing_title="Batman", language="es")
        response = self.get(self.url, language="es")
        languages = [item.language for item in response.context["page_obj"]]
        self.assertEqual((languages, response.context["language"]), (["es"], "es"))
        # Current behaviour: an unknown language is kept and matches nothing.
        response = self.get(self.url, language="xx")
        self.assertEqual((list(response.context["page_obj"]), response.context["language"]), ([], "xx"))

    def test_recent_block_is_the_newest_with_their_edition_count(self) -> None:
        publishings = [make_publishing(publishing_title=f"Series {index}") for index in range(RECENT_COUNT + 2)]
        make_edition(publishing=publishings[-1])
        recent = self.get(self.url).context["recent"]
        self.assertEqual([item.pk for item in recent], [item.pk for item in reversed(publishings)][:RECENT_COUNT])
        self.assertEqual(recent[0].edition_count, 1)
        self.assertEqual(self.get(self.url, q="Series").context["recent"], [])
        self.assertEqual(self.get(self.url, language="en").context["recent"], [])

    def queries(self) -> int:
        """Number of queries of one request to the list."""
        with CaptureQueriesContext(connection) as captured:
            self.get(self.url)
        return len(captured)

    def test_query_count_does_not_grow_with_the_publishings(self) -> None:
        # The rows list each publishing's editorials: they must stay prefetched.
        make_publishing(publishing_title="Series 0", editorials=[make_editorial()])
        few = self.queries()
        for index in range(1, 9):
            make_publishing(publishing_title=f"Series {index}", editorials=[make_editorial(), make_editorial()])
        self.assertEqual(self.queries(), few)

    def test_pagination_and_no_recent_block_past_the_first_page(self) -> None:
        for index in range(PAGE_SIZE + 1):
            make_publishing(publishing_title=f"Series {index:03d}")
        self.assert_pages(self.url)
        self.assertEqual(self.get(self.url, page="2").context["recent"], [])


# ---------- Form ----------


class PublishingFormPins(RegressionCase):
    """Rendered context, messages, one history entry per save, every redirect and rejected posts."""

    new_url = reverse_lazy("manage_publishing_new")

    def setUp(self) -> None:
        super().setUp()
        self.image = make_editorial(name="Image")

    def data(self, **values: object) -> dict[str, object]:
        """A valid publishing post (Saga, 2012, by Image), with `values` replacing or adding fields."""
        data: dict[str, object] = {
            "publishing_title": "Saga",
            "title_name": "",
            "serie": "1st",
            "language": "en",
            "series_type": "ongoing",
            "date": "2012-03-14",
            "year": "2012",
            "editorials": [self.image.pk],
        }
        data.update(values)
        return data

    def test_new_and_edit_pages(self) -> None:
        make_title(name="Spawn")
        make_title(name="Batman")
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/publishing_form.html")
        context = response.context
        self.assertEqual((context["publishing"], context["edition_count"]), (None, 0))
        self.assertEqual(context["back_url"], reverse("manage_publishings"))
        self.assertEqual(list(context["title_options"]), ["Batman", "Spawn"])
        publishing = make_publishing()
        make_edition(publishing=publishing)
        back = reverse("manage_publishings") + "?q=series"
        context = self.get(reverse("manage_publishing_edit", args=[publishing.pk]), next=back).context
        self.assertEqual((context["publishing"], context["edition_count"], context["back_url"]), (publishing, 1, back))

    def test_create_message_entry_and_safe_next(self) -> None:
        back = reverse("manage_publishings") + "?language=en"
        response = self.client.post(self.new_url, self.data(title_name="Saga group", next=back))
        self.assert_redirect(response, back)
        publishing = Publishing.objects.get()
        self.assertEqual(publishing.title.name, "Saga group")
        self.assertEqual(self.messages(response), ["Publishing created: Saga (2012) 1st · EN · Image"])
        # Only the publishing is logged, not the title the form created for it.
        self.assertEqual(all_entries(), [("publishing", ADDITION, "Creado desde Gestión.")])
        self.assertEqual(self.entries(publishing), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])

    def test_edit_message_entry_and_unsafe_next(self) -> None:
        publishing = make_publishing(publishing_title="Sgaa", year=2012, editorials=[self.image])
        url = reverse("manage_publishing_edit", args=[publishing.pk])
        response = self.client.post(url, self.data(next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_publishings"))
        self.assertEqual(self.messages(response), ["Publishing saved: Saga (2012) 1st · EN · Image"])
        self.assertEqual(self.entries(publishing), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])

    def test_save_continue_keeps_the_given_next(self) -> None:
        back = reverse("manage_publishings") + "?q=saga"
        response = self.client.post(self.new_url, self.data(save_continue="1", next=back))
        expected = self.continue_url("manage_publishing_edit", Publishing.objects.get().pk, back)
        self.assert_redirect(response, expected)

    def test_save_add_edition_opens_a_new_edition_ignoring_next(self) -> None:
        back = reverse("manage_publishings") + "?q=saga"
        response = self.client.post(self.new_url, self.data(save_add_edition="1", next=back))
        query = urlencode({"publishing": Publishing.objects.get().pk, "next": reverse("manage_editions")})
        self.assert_redirect(response, f"{reverse('manage_edition_new')}?{query}")

    def test_save_add_edition_wins_over_save_continue(self) -> None:
        response = self.client.post(self.new_url, self.data(save_add_edition="1", save_continue="1"))
        query = urlencode({"publishing": Publishing.objects.get().pk, "next": reverse("manage_editions")})
        self.assert_redirect(response, f"{reverse('manage_edition_new')}?{query}")

    def test_invalid_post_saves_logs_and_announces_nothing(self) -> None:
        response = self.client.post(self.new_url, self.data(publishing_title="", title_name="Brand new"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("publishing_title", response.context["form"].errors)
        self.assertFalse(Publishing.objects.exists())
        self.assertFalse(Title.objects.exists())
        self.assertEqual((all_entries(), self.messages(response)), ([], []))

    def test_a_refusal_on_save_is_a_form_error_and_rolls_back(self) -> None:
        refusal = ValidationError("Duplicated publishing")
        with mock.patch.object(Publishing, "validate_duplicates", side_effect=refusal):
            response = self.client.post(self.new_url, self.data(title_name="Brand new"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].non_field_errors(), ["Duplicated publishing"])
        # The title created for it is rolled back with the refused save.
        self.assertFalse(Publishing.objects.exists())
        self.assertFalse(Title.objects.exists())
        self.assertEqual((all_entries(), self.messages(response)), ([], []))

    def test_rejected_edit_header_shows_the_stored_title(self) -> None:
        # The form validates into a copy: the header reads the stored publishing, not the submitted title.
        publishing = make_publishing(publishing_title="Saga", year=2012, editorials=[self.image])
        url = reverse("manage_publishing_edit", args=[publishing.pk])
        response = self.client.post(url, self.data(publishing_title="Renamed", date=""))
        self.assertEqual(set(response.context["form"].errors), {"date"})
        self.assertContains(response, '<span class="is-current">Saga</span>', html=True)
        publishing.refresh_from_db()
        self.assertEqual(publishing.publishing_title, "Saga")


# ---------- Delete ----------


class PublishingDeletePins(RegressionCase):
    """POST only, permissions, messages, a single history entry and the redirect target."""

    def setUp(self) -> None:
        super().setUp()
        self.publishing = make_publishing(publishing_title="Batman", year=2016, editorials=[make_editorial(name="DC")])
        self.url = reverse("manage_publishing_delete", args=[self.publishing.pk])

    def test_post_only_and_permissions(self) -> None:
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.client.logout()
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Publishing.objects.filter(pk=self.publishing.pk).exists())

    def test_deletes_and_follows_a_safe_next(self) -> None:
        back = reverse("manage_publishings") + "?q=bat"
        response = self.client.post(self.url, {"next": back})
        self.assert_redirect(response, back)
        self.assertFalse(Publishing.objects.exists())
        self.assertEqual(self.messages(response), ["Publishing deleted: Batman (2016) 1st · EN · DC"])
        self.assertEqual(self.entries(self.publishing), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_next_goes_to_the_list(self) -> None:
        response = self.client.post(self.url, {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_publishings"))

    def test_a_publishing_with_editions_is_kept(self) -> None:
        make_edition(publishing=self.publishing)
        response = self.client.post(self.url)
        self.assert_redirect(response, reverse("manage_publishings"))
        self.assertTrue(Publishing.objects.filter(pk=self.publishing.pk).exists())
        self.assertEqual(
            self.messages(response),
            ["“Batman (2016) 1st · EN · DC” cannot be deleted: it has editions or issues. Delete or move them first."],
        )
        self.assertEqual(self.entries(self.publishing), [])


# ---------- "Create" JSON APIs ----------


class CreateApiPins(RegressionCase):
    """Exact history entries and the full body of the "created meanwhile" (IntegrityError) answer."""

    def setUp(self) -> None:
        super().setUp()
        self.dc = make_editorial(name="DC")

    def publishing_data(self) -> dict[str, object]:
        """A valid "Create publishing" post (with the dialog's prefix) for a new Batman title."""
        data: dict[str, object] = {
            "title": make_title(name="Batman").pk,
            "publishing_title": "Batman",
            "serie": "3rd",
            "language": "en",
            "series_type": "ongoing",
            "date": "2016-06-15",
            "year": "",
            "editorials": [self.dc.pk],
        }
        return {f"new_publishing-{key}": value for key, value in data.items()}

    def test_title_entry(self) -> None:
        response = self.client.post(reverse("manage_title_create_api"), {"new_title-name": "Batman"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(all_entries(), [("title", ADDITION, "Creado desde Gestión.")])

    def test_editorial_entry_is_feminine(self) -> None:
        data = {"new_editorial-name": "Image", "new_editorial-country": "US"}
        response = self.client.post(reverse("manage_editorial_create_api"), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(all_entries(), [("editorial", ADDITION, "Creada desde Gestión.")])

    def test_publishing_entry(self) -> None:
        response = self.client.post(reverse("manage_publishing_create_api"), self.publishing_data())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(all_entries(), [("publishing", ADDITION, "Creado desde Gestión.")])

    def test_rows_created_meanwhile(self) -> None:
        # The title API's answer is pinned by test_publishing_dialogs.
        cases = [
            (
                EditorialDialogForm,
                "manage_editorial_create_api",
                {"new_editorial-name": "Image", "new_editorial-country": "US"},
                "An editorial with that name already exists.",
            ),
            (
                PublishingDialogForm,
                "manage_publishing_create_api",
                self.publishing_data(),
                "A publishing with these values already exists.",
            ),
        ]
        # Both engines' duplicate refusals, as Django raises them (the driver's arguments).
        duplicates = [
            IntegrityError(1062, "Duplicate entry 'x' for key 'unique'"),
            IntegrityError("UNIQUE constraint failed: x"),
        ]
        for form_class, url_name, data, message in cases:
            for duplicate in duplicates:
                with self.subTest(url_name=url_name, duplicate=duplicate):
                    with mock.patch.object(form_class, "save", side_effect=duplicate):
                        response = self.client.post(reverse(url_name), data)
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json(), {"errors": {}, "non_field_errors": [message]})
        self.assertEqual(all_entries(), [])

    def test_a_refusal_that_is_not_a_duplicate_is_raised(self) -> None:
        # E.g. the title or an editorial deleted by another request after the form checked it: the
        # database refuses the foreign key, which must not be answered as an existing row. Raised like
        # save_logged does (a 500, which the dialogs answer with their generic "try again" message).
        # Both engines' refusals, since SQLite only checks foreign keys on commit.
        refusals = [
            IntegrityError(1452, "Cannot add or update a child row: a foreign key constraint fails"),
            IntegrityError("FOREIGN KEY constraint failed"),
        ]
        cases = [
            (TitleDialogForm, "manage_title_create_api", {"new_title-name": "Superman"}),
            (
                EditorialDialogForm,
                "manage_editorial_create_api",
                {"new_editorial-name": "Image", "new_editorial-country": "US"},
            ),
            (PublishingDialogForm, "manage_publishing_create_api", self.publishing_data()),
        ]
        for form_class, url_name, data in cases:
            for refusal in refusals:
                with (
                    self.subTest(url_name=url_name, refusal=refusal),
                    mock.patch.object(form_class, "save", side_effect=refusal),
                    self.assertRaises(IntegrityError),
                ):
                    self.client.post(reverse(url_name), data)
        self.assertEqual(all_entries(), [])

    def test_alias_entry_and_a_refusal_keyed_by_field(self) -> None:
        url = reverse("manage_editorial_alias_create_api")
        response = self.client.post(url, {"editorial": self.dc.pk, "name": "Detective"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(all_entries(), [("editorialalias", ADDITION, "Creado desde Gestión.")])
        refusal = ValidationError({"name": ["Taken meanwhile"]})
        with mock.patch.object(EditorialAliasManager, "remember", side_effect=refusal):
            response = self.client.post(url, {"editorial": self.dc.pk, "name": "Vertigo"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"errors": {"name": ["Taken meanwhile"]}, "non_field_errors": []})
        self.assertEqual(EditorialAlias.objects.count(), 1)

    def test_artist_entries(self) -> None:
        names = ["Ron Wilson", "Tom DeFalco"]
        response = self.client.post(reverse("manage_artists_create_api"), {"new_artist-name": names})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(all_entries(), [("artist", ADDITION, "Creado desde Gestión.")] * 2)
