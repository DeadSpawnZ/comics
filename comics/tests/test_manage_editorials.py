"""Gestión of the editorials (Editorial) and their aliases (EditorialAlias): list with search over
names and aliases and publishing counts, create and edit with the aliases inline, and delete, which
Gestión blocks while publishings list the editorial (Publishing.editorials has no database protection)."""

import re
from types import SimpleNamespace
from unittest import mock
from urllib.parse import quote, urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.messages import get_messages
from django.db import connection
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.forms import EditorialForm
from comics.models import Editorial, EditorialAlias, Publishing
from comics.roles import ADMINISTRATORS
from comics.views.manage_editions import PAGE_SIZE

from .base import ComiTestCase
from .factories import make_editorial, make_publishing, make_user


def form_data(
    name: str,
    country: str = "US",
    *,
    existing: list[tuple[EditorialAlias, str, bool]] | None = None,
    new: list[str] | None = None,
    **extra: str,
) -> dict[str, str]:
    """The post of the editorial page: its fields and the alias formset. `existing` holds (alias, the
    name posted for it, whether it is marked for deletion); `new` the names typed in the empty rows."""
    existing = existing or []
    new = new or []
    data = {
        "name": name,
        "country": country,
        "aliases-TOTAL_FORMS": str(len(existing) + len(new)),
        "aliases-INITIAL_FORMS": str(len(existing)),
        "aliases-MIN_NUM_FORMS": "0",
        "aliases-MAX_NUM_FORMS": "1000",
        **extra,
    }
    for index, (alias, value, delete) in enumerate(existing):
        data[f"aliases-{index}-id"] = str(alias.pk)
        data[f"aliases-{index}-name"] = value
        if delete:
            data[f"aliases-{index}-DELETE"] = "on"
    for index, value in enumerate(new, start=len(existing)):
        data[f"aliases-{index}-name"] = value
    return data


def alias_of(editorial: Editorial, name: str) -> EditorialAlias:
    return EditorialAlias.objects.create(editorial=editorial, name=name)


class ManageEditorialsTestCase(ComiTestCase):
    """A Gestión user (signed in, not a superuser), a plain collector and helpers to read the results."""

    new_url = reverse_lazy("manage_editorial_new")

    def setUp(self) -> None:
        self.manager = make_user(role=ADMINISTRATORS)
        self.collector = make_user()
        self.client.force_login(self.manager)

    def get(self, url: str, **params: str) -> HttpResponse:
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def edit_url(self, editorial: Editorial) -> str:
        return reverse("manage_editorial_edit", args=[editorial.pk])

    def messages(self, response: HttpResponse) -> list[str]:
        return [str(message) for message in get_messages(response.wsgi_request)]

    def log(self, editorial: Editorial) -> LogEntry:
        return LogEntry.objects.get(object_id=str(editorial.pk), content_type__model="editorial")

    def alias_names(self, editorial: Editorial) -> list[str]:
        return list(editorial.aliases.order_by("name").values_list("name", flat=True))

    def add_publishings(self, editorial: Editorial, count: int) -> None:
        for _ in range(count):
            make_publishing(editorials=[editorial])

    def assert_rejected(self, response: HttpResponse) -> None:
        self.assertEqual(response.status_code, 200)
        self.assertFalse(LogEntry.objects.filter(content_type__model="editorial").exists())
        self.assertEqual(self.messages(response), [])

    def alias_errors(self, response: HttpResponse) -> list[list[str]]:
        return [form.errors.get("name", []) for form in response.context["aliases"].forms]


class ManageEditorialPermissionTests(ManageEditorialsTestCase):
    """Every view follows management_required: anonymous users go to the login, collectors get 403."""

    def setUp(self) -> None:
        super().setUp()
        self.editorial = make_editorial(name="Marvel")

    def pages(self) -> list[str]:
        return [reverse("manage_editorials"), str(self.new_url), self.edit_url(self.editorial)]

    def test_gestion_users_can_open_every_page(self) -> None:
        for url in self.pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_collectors_get_403(self) -> None:
        self.client.force_login(self.collector)
        for url in self.pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, form_data("Changed")).status_code, 403)
        delete_url = reverse("manage_editorial_delete", args=[self.editorial.pk])
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertEqual(list(Editorial.objects.values_list("name", flat=True)), ["Marvel"])

    def test_anonymous_users_go_to_the_login(self) -> None:
        self.client.logout()
        delete_url = reverse("manage_editorial_delete", args=[self.editorial.pk])
        responses = [self.client.get(url) for url in self.pages()] + [self.client.post(delete_url)]
        for response in responses:
            with self.subTest(url=response.wsgi_request.path):
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Editorial.objects.filter(pk=self.editorial.pk).exists())

    def test_delete_only_accepts_post(self) -> None:
        delete_url = reverse("manage_editorial_delete", args=[self.editorial.pk])
        self.assertEqual(self.client.get(delete_url).status_code, 405)
        self.assertTrue(Editorial.objects.filter(pk=self.editorial.pk).exists())

    def test_missing_editorials_are_404(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_editorial_edit", args=[999999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("manage_editorial_delete", args=[999999])).status_code, 404)


class ManageEditorialListTests(ManageEditorialsTestCase):
    url = reverse_lazy("manage_editorials")

    def names(self, **params: str) -> list[str]:
        return [editorial.name for editorial in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_country_aliases_and_publishing_count(self) -> None:
        marvel = make_editorial(name="Marvel Comics", country=Editorial.CountryAbbr.US)
        alias_of(marvel, "Marvel")
        alias_of(marvel, "Marvel Worldwide")
        self.add_publishings(marvel, 3)
        televisa = make_editorial(name="Televisa", country=Editorial.CountryAbbr.MX)
        self.add_publishings(televisa, 1)
        make_editorial(name="Unused", country=Editorial.CountryAbbr.ES)

        response = self.get(self.url)
        counts = {
            editorial.name: (editorial.publishing_count, editorial.alias_count)
            for editorial in response.context["page_obj"]
        }
        self.assertEqual(counts, {"Marvel Comics": (3, 2), "Televisa": (1, 0), "Unused": (0, 0)})
        content = response.content.decode()
        self.assertIn("US · Aliases: Marvel, Marvel Worldwide", content)
        self.assertIn("MX · No aliases", content)
        self.assertContains(response, "3 publishings")
        self.assertRegex(content, r"1 publishing\s*</span>")
        self.assertContains(response, "0 publishings")
        self.assertContains(response, "3 editorials")
        self.assertContains(response, reverse("manage_editorial_delete", args=[marvel.pk]))

    def test_the_count_is_plain_text(self) -> None:
        # The publishing list has no filter by editorial, so the chip links nowhere; an unused
        # editorial's chip is not highlighted.
        self.add_publishings(make_editorial(name="Marvel"), 2)
        make_editorial(name="Unused")
        content = self.get(self.url).content.decode()
        chip = r'<(\w+) class="md-assist-chip([^"]*)">\s*<span[^>]*>collections_bookmark</span>\s*{}'
        used = re.search(chip.format("2 publishings"), content)
        unused = re.search(chip.format("0 publishings"), content)
        self.assertEqual((used[1], used[2]), ("span", " md-assist-chip--primary"))
        self.assertEqual((unused[1], unused[2]), ("span", ""))

    def test_rows_have_no_thumbnail(self) -> None:
        make_editorial(name="Marvel")
        content = self.get(self.url).content.decode()
        self.assertIn('<li class="manage-row manage-row--no-thumb">', content)
        self.assertNotIn("manage-row__thumb", content)

    def test_delete_button_warns_that_the_aliases_go_too(self) -> None:
        marvel = make_editorial(name="Marvel Comics")
        alias_of(marvel, "Marvel")
        dc = make_editorial(name="DC Comics")
        alias_of(dc, "DC")
        alias_of(dc, "National Periodical")
        make_editorial(name="Unused")
        content = self.get(self.url).content.decode()
        self.assertIn('data-delete-note="It has 1 alias, which is deleted with it."', content)
        self.assertIn('data-delete-note="It has 2 aliases, which are deleted with it."', content)
        self.assertEqual(content.count("data-delete-note="), 2)
        self.assertIn('id="deleteDialogNote"', content)

    def test_the_delete_note_is_escaped_for_its_attribute(self) -> None:
        # A translation with quotes or ampersands must not break out of the double-quoted attribute.
        editorial = SimpleNamespace(alias_count=1)
        with mock.patch("django.utils.translation.ngettext", return_value='It has "%(counter)s" alias & more.'):
            html = render_to_string("manage/includes/editorial_delete_note.html", {"editorial": editorial})
        self.assertEqual(html.strip(), 'data-delete-note="It has &quot;1&quot; alias &amp; more."')

    def test_rows_link_to_the_edit_page_back_to_the_list(self) -> None:
        marvel = make_editorial(name="Marvel")
        response = self.get(self.url, q="mar")
        back = f"next={quote(f'{self.url}?q=mar')}"  # the urlencode template filter keeps the slashes
        self.assertContains(response, f"{self.edit_url(marvel)}?{back}")

    def test_search_covers_the_name_and_the_aliases_without_repeating_rows(self) -> None:
        marvel = make_editorial(name="Marvel Comics")
        alias_of(marvel, "Marvel")
        alias_of(marvel, "Marvel Worldwide")
        alias_of(make_editorial(name="Editorial Vid"), "Vid Marvel")
        make_editorial(name="DC Comics")
        # Both aliases of Marvel Comics match, and its name too: it is listed once.
        self.assertEqual(self.names(q="MARVEL"), ["Editorial Vid", "Marvel Comics"])
        self.assertEqual(self.names(q="worldwide"), ["Marvel Comics"])
        self.assertEqual(self.names(q="  comics "), ["DC Comics", "Marvel Comics"])
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No editorials match this search.")
        self.assertContains(response, "0 editorials")

    def test_sorted_by_name_and_paginated(self) -> None:
        for index in reversed(range(PAGE_SIZE + 1)):
            make_editorial(name=f"Editorial {index:03d}")
        self.assertEqual(self.names()[:2], ["Editorial 000", "Editorial 001"])
        self.assertEqual(len(self.names()), PAGE_SIZE)
        self.assertEqual(self.names(page="2"), [f"Editorial {PAGE_SIZE:03d}"])

    def test_query_count_does_not_grow_with_the_editorials(self) -> None:
        first = make_editorial()
        alias_of(first, "First alias")
        self.add_publishings(first, 1)
        with CaptureQueriesContext(connection) as few:
            self.get(self.url)
        for index in range(5):
            editorial = make_editorial()
            alias_of(editorial, f"Alias {index} a")
            alias_of(editorial, f"Alias {index} b")
            self.add_publishings(editorial, 2)
        with CaptureQueriesContext(connection) as many:
            self.get(self.url)
        self.assertEqual(len(many), len(few))


class ManageEditorialCreateTests(ManageEditorialsTestCase):
    def test_new_form_has_an_empty_alias_row(self) -> None:
        response = self.get(self.new_url)
        self.assertIsNone(response.context["editorial"])
        self.assertContains(response, "New editorial")
        self.assertNotContains(response, "0 publishings")
        content = response.content.decode()
        self.assertIn('name="aliases-TOTAL_FORMS" value="1"', content)
        self.assertIn('name="aliases-0-name"', content)
        # Only stored aliases offer a delete checkbox.
        self.assertNotIn('name="aliases-0-DELETE"', content)

    def test_creates_an_editorial_with_its_aliases_and_logs_it(self) -> None:
        back = f"{reverse('manage_editorials')}?q=mar"
        response = self.client.post(
            self.new_url, form_data("  Marvel Comics  ", new=["Marvel", " Marvel   Worldwide "], next=back)
        )
        self.assertRedirects(response, back, fetch_redirect_response=False)

        editorial = Editorial.objects.get()
        self.assertEqual((editorial.name, editorial.country), ("Marvel Comics", "US"))
        self.assertEqual(self.alias_names(editorial), ["Marvel", "Marvel Worldwide"])
        entry = self.log(editorial)
        self.assertEqual(
            (entry.user, entry.action_flag, entry.change_message),
            (self.manager, ADDITION, "Creada desde Gestión (alias añadidos: Marvel, Marvel Worldwide)."),
        )
        self.assertFalse(LogEntry.objects.filter(content_type__model="editorialalias").exists())
        self.assertEqual(self.messages(response), ["Editorial created: Marvel Comics"])

    def test_an_empty_alias_row_is_ignored(self) -> None:
        response = self.client.post(self.new_url, form_data("Marvel", new=[""]))
        self.assertEqual(response.status_code, 302)
        editorial = Editorial.objects.get()
        self.assertEqual(self.alias_names(editorial), [])
        self.assertEqual(self.log(editorial).change_message, "Creada desde Gestión.")

    def test_save_and_continue_opens_the_new_editorial(self) -> None:
        response = self.client.post(self.new_url, form_data("Marvel", save_continue="1"))
        editorial = Editorial.objects.get()
        next_query = urlencode({"next": reverse("manage_editorials")})
        expected = f"{self.edit_url(editorial)}?{next_query}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_an_alias_equal_to_the_new_name_is_rejected(self) -> None:
        response = self.client.post(self.new_url, form_data("Marvel Comics", new=["marvel cómics"]))
        self.assert_rejected(response)
        self.assertEqual(
            self.alias_errors(response), [["“Marvel Comics” is the name of an editorial: it needs no alias."]]
        )
        self.assertFalse(Editorial.objects.exists())

    def test_missing_fields_redisplay_the_form(self) -> None:
        response = self.client.post(self.new_url, form_data("  ", country=""))
        self.assert_rejected(response)
        self.assertEqual(set(response.context["form"].errors), {"name", "country"})
        self.assertContains(response, "Check the highlighted fields.")
        self.assertFalse(Editorial.objects.exists())

    def test_back_url_only_follows_local_urls(self) -> None:
        response = self.client.post(self.new_url, form_data("Marvel", next="https://evil.example/"))
        self.assertRedirects(response, reverse("manage_editorials"), fetch_redirect_response=False)


class ManageEditorialEditTests(ManageEditorialsTestCase):
    def test_edit_page_shows_the_stored_aliases_and_the_publishing_count(self) -> None:
        editorial = make_editorial(name="Marvel Comics")
        alias = alias_of(editorial, "Marvel")
        self.add_publishings(editorial, 2)
        response = self.get(self.edit_url(editorial))
        self.assertContains(response, "Edit editorial")
        self.assertContains(response, "2 publishings")
        self.assertContains(response, reverse("manage_editorial_delete", args=[editorial.pk]))
        self.assertContains(response, 'data-delete-note="It has 1 alias, which is deleted with it."')
        content = response.content.decode()
        self.assertIn('name="aliases-TOTAL_FORMS" value="2"', content)
        self.assertIn(f'name="aliases-0-id" value="{alias.pk}"', content)
        self.assertIn('name="aliases-0-DELETE"', content)
        self.assertIn('name="aliases-1-name"', content)
        self.assertNotIn('name="aliases-1-DELETE"', content)

    def test_renames_and_adds_edits_and_deletes_aliases_in_one_save(self) -> None:
        editorial = make_editorial(name="Marvel", country=Editorial.CountryAbbr.MX)
        renamed = alias_of(editorial, "Marvel Worldwid")
        dropped = alias_of(editorial, "Timely")
        self.add_publishings(editorial, 1)
        data = form_data(
            "Marvel Comics",
            existing=[(renamed, "Marvel Worldwide", False), (dropped, "Timely", True)],
            new=["Marvel"],
        )
        response = self.client.post(self.edit_url(editorial), data)
        self.assertRedirects(response, reverse("manage_editorials"), fetch_redirect_response=False)

        editorial.refresh_from_db()
        self.assertEqual((editorial.name, editorial.country), ("Marvel Comics", "US"))
        self.assertEqual(self.alias_names(editorial), ["Marvel", "Marvel Worldwide"])
        renamed.refresh_from_db()
        self.assertEqual(renamed.key, "marvel worldwide")
        self.assertFalse(EditorialAlias.objects.filter(pk=dropped.pk).exists())
        self.assertEqual(list(Publishing.objects.get().editorials.all()), [editorial])
        entry = self.log(editorial)
        self.assertEqual(
            (entry.action_flag, entry.change_message),
            (
                CHANGE,
                "Modificada desde Gestión (alias añadidos: Marvel; alias modificados: Marvel Worldwide; "
                "alias eliminados: Timely).",
            ),
        )
        self.assertEqual(self.messages(response), ["Editorial saved: Marvel Comics"])

    def test_saving_without_alias_changes_logs_a_plain_message(self) -> None:
        editorial = make_editorial(name="Marvel")
        alias = alias_of(editorial, "Marvel Comics Group")
        response = self.client.post(
            self.edit_url(editorial), form_data("Marvel", existing=[(alias, alias.name, False)])
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.log(editorial).change_message, "Modificada desde Gestión.")
        self.assertEqual(self.alias_names(editorial), ["Marvel Comics Group"])

    def test_changing_only_the_case_of_its_own_name_is_not_a_duplicate(self) -> None:
        editorial = make_editorial(name="marvel")
        response = self.client.post(self.edit_url(editorial), form_data("Marvel"))
        self.assertEqual(response.status_code, 302)
        editorial.refresh_from_db()
        self.assertEqual(editorial.name, "Marvel")

    def test_a_duplicate_name_is_a_form_error_ignoring_case(self) -> None:
        make_editorial(name="Marvel")
        other = make_editorial(name="DC")
        for url in [str(self.new_url), self.edit_url(other)]:
            for name in ["Marvel", " MARVEL "]:
                with self.subTest(url=url, name=name):
                    response = self.client.post(url, form_data(name))
                    self.assert_rejected(response)
                    self.assertEqual(
                        response.context["form"].errors["name"], ["An editorial with that name already exists."]
                    )
        self.assertEqual(sorted(Editorial.objects.values_list("name", flat=True)), ["DC", "Marvel"])

    def test_a_name_that_is_an_alias_is_rejected(self) -> None:
        marvel = make_editorial(name="Marvel Comics")
        alias_of(marvel, "Timely")
        other = make_editorial(name="DC")
        message = "“Timely” is an alias of Marvel Comics: delete the alias first."
        for url in [str(self.new_url), self.edit_url(other)]:
            with self.subTest(url=url):
                response = self.client.post(url, form_data("timely"))
                self.assert_rejected(response)
                self.assertEqual(response.context["form"].errors["name"], [message])
        self.assertEqual(sorted(Editorial.objects.values_list("name", flat=True)), ["DC", "Marvel Comics"])

    def test_renaming_to_its_own_alias_needs_the_alias_deleted_first(self) -> None:
        # Known limit (BACKLOG): the name is checked against the stored aliases, so deleting that alias
        # in the same save is not enough.
        editorial = make_editorial(name="Marvel Comics")
        alias = alias_of(editorial, "Marvel")
        response = self.client.post(self.edit_url(editorial), form_data("Marvel", existing=[(alias, "Marvel", True)]))
        self.assert_rejected(response)
        self.assertEqual(
            response.context["form"].errors["name"],
            ["“Marvel” is an alias of Marvel Comics: delete the alias first."],
        )
        # The page keeps showing the stored name.
        self.assertContains(response, '<span class="is-current">Marvel Comics</span>')
        self.assertEqual(self.alias_names(editorial), ["Marvel"])

    def test_an_alias_equal_to_another_editorials_name_is_rejected(self) -> None:
        make_editorial(name="DC Comics")
        editorial = make_editorial(name="Marvel")
        response = self.client.post(self.edit_url(editorial), form_data("Marvel", new=["dc  comics"]))
        self.assert_rejected(response)
        self.assertEqual(self.alias_errors(response), [["“DC Comics” is the name of an editorial: it needs no alias."]])
        self.assertContains(response, "“DC Comics” is the name of an editorial: it needs no alias.")
        self.assertEqual(self.alias_names(editorial), [])

    def test_an_alias_equal_to_its_own_new_name_is_rejected(self) -> None:
        # The alias is checked against the name being saved, not the stored one.
        editorial = make_editorial(name="Marvel")
        alias = alias_of(editorial, "Marvel Comics Group")
        data = form_data("Marvel Comics", existing=[(alias, "marvel comics", False)])
        response = self.client.post(self.edit_url(editorial), data)
        self.assert_rejected(response)
        self.assertEqual(
            self.alias_errors(response), [["“Marvel Comics” is the name of an editorial: it needs no alias."]]
        )
        editorial.refresh_from_db()
        self.assertEqual(editorial.name, "Marvel")
        self.assertEqual(self.alias_names(editorial), ["Marvel Comics Group"])

    def test_an_alias_of_another_editorial_is_rejected(self) -> None:
        alias_of(make_editorial(name="Marvel Comics"), "Marvel")
        editorial = make_editorial(name="Marvel Mexico")
        response = self.client.post(self.edit_url(editorial), form_data("Marvel Mexico", new=["MARVEL"]))
        self.assert_rejected(response)
        self.assertEqual(self.alias_errors(response), [["“Marvel” is already an alias of Marvel Comics."]])

    def test_two_aliases_that_normalize_the_same_are_a_form_error(self) -> None:
        editorial = make_editorial(name="Vid")
        response = self.client.post(
            self.edit_url(editorial), form_data("Vid", new=["Editorial Vid", " editorial  VÍD "])
        )
        self.assert_rejected(response)
        self.assertEqual(
            self.alias_errors(response),
            [[], ["“Editorial Vid” is repeated: aliases are compared ignoring case, accents and spaces."]],
        )
        self.assertContains(response, "Check the highlighted fields.")
        self.assertEqual(self.alias_names(editorial), [])

    def test_a_deleted_row_does_not_count_as_a_repeat(self) -> None:
        editorial = make_editorial(name="Vid")
        first = alias_of(editorial, "Editorial Vid")
        second = alias_of(editorial, "Vid Editora")
        data = form_data("Vid", existing=[(first, "Editorial Vid", False), (second, "editorial vid", True)])
        response = self.client.post(self.edit_url(editorial), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.alias_names(editorial), ["Editorial Vid"])

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the name just before the save.
        real_save = EditorialForm.save

        def racing_save(form: EditorialForm, *args: object, **kwargs: object) -> Editorial:
            Editorial.objects.create(name="Marvel", country=Editorial.CountryAbbr.US)
            return real_save(form, *args, **kwargs)

        with mock.patch.object(EditorialForm, "save", racing_save):
            response = self.client.post(self.new_url, form_data("Marvel", new=["Marvel Comics"]))
        self.assert_rejected(response)
        self.assertEqual(response.context["form"].errors["name"], ["An editorial with that name already exists."])
        self.assertContains(response, "An editorial with that name already exists.")
        self.assertFalse(Editorial.objects.exists())
        self.assertFalse(EditorialAlias.objects.exists())

    def test_an_alias_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        other = make_editorial(name="Marvel Comics")
        editorial = make_editorial(name="Marvel Mexico")
        real_save = EditorialForm.save

        def racing_save(form: EditorialForm, *args: object, **kwargs: object) -> Editorial:
            alias_of(other, "Marvel")
            return real_save(form, *args, **kwargs)

        with mock.patch.object(EditorialForm, "save", racing_save):
            response = self.client.post(self.edit_url(editorial), form_data("Marvel México", new=["Marvel"]))
        self.assert_rejected(response)
        message = "The aliases could not be saved: one of them matches another alias. Check them and try again."
        self.assertEqual(response.context["form"].non_field_errors(), [message])
        self.assertContains(response, message)
        # The rename is rolled back with the refused alias.
        editorial.refresh_from_db()
        self.assertEqual(editorial.name, "Marvel Mexico")
        self.assertFalse(EditorialAlias.objects.exists())

    def test_catalogue_matching_follows_a_rename_and_new_aliases(self) -> None:
        editorial = make_editorial(name="Marvel")
        response = self.client.post(self.edit_url(editorial), form_data("Marvel Comics", new=["Marvel"]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Editorial.objects.matching("  marvel CÓMICS "), editorial)
        self.assertEqual(Editorial.objects.matching("MARVEL"), editorial)
        self.assertIsNone(Editorial.objects.matching("Marvel Worldwide"))


class ManageEditorialDeleteTests(ManageEditorialsTestCase):
    def delete(self, editorial: Editorial, **data: str) -> HttpResponse:
        return self.client.post(reverse("manage_editorial_delete", args=[editorial.pk]), data)

    def assert_kept(self, editorial: Editorial, response: HttpResponse, message: str) -> None:
        self.assertRedirects(response, reverse("manage_editorials"), fetch_redirect_response=False)
        self.assertTrue(Editorial.objects.filter(pk=editorial.pk).exists())
        self.assertEqual(self.messages(response), [message])
        self.assertFalse(LogEntry.objects.filter(object_id=str(editorial.pk), action_flag=DELETION).exists())

    def test_deletes_an_unused_editorial_with_its_aliases(self) -> None:
        editorial = make_editorial(name="Marvel Comics")
        alias_of(editorial, "Marvel")
        alias_of(editorial, "Timely")
        kept = make_editorial(name="DC")
        alias_of(kept, "DC Comics")
        back = f"{reverse('manage_editorials')}?q=mar"
        response = self.delete(editorial, next=back)
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertEqual(list(Editorial.objects.values_list("name", flat=True)), ["DC"])
        self.assertEqual(list(EditorialAlias.objects.values_list("name", flat=True)), ["DC Comics"])
        entry = self.log(editorial)
        self.assertEqual((entry.action_flag, entry.change_message), (DELETION, "Eliminada desde Gestión."))
        self.assertEqual(self.messages(response), ["Editorial deleted: Marvel Comics"])

    def test_an_editorial_of_one_publishing_is_kept(self) -> None:
        editorial = make_editorial(name="Marvel")
        alias_of(editorial, "Marvel Comics")
        self.add_publishings(editorial, 1)
        response = self.delete(editorial)
        self.assert_kept(editorial, response, "“Marvel” cannot be deleted: it is the editorial of 1 publishing.")
        self.assertEqual(list(Publishing.objects.get().editorials.all()), [editorial])
        self.assertEqual(self.alias_names(editorial), ["Marvel Comics"])

    def test_an_editorial_of_several_publishings_is_kept(self) -> None:
        editorial = make_editorial(name="Marvel")
        other = make_editorial(name="Panini")
        self.add_publishings(editorial, 2)
        make_publishing(editorials=[editorial, other])
        response = self.delete(editorial)
        self.assert_kept(editorial, response, "“Marvel” cannot be deleted: it is the editorial of 3 publishings.")
        self.assertEqual(Publishing.objects.filter(editorials=editorial).count(), 3)
