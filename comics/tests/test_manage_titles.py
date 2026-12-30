"""Gestión of the titles (Title): list with search and publishing counts, create, edit (rename) and
delete, which Publishing.title (PROTECT) blocks while publishings use it. Also the pencil of the
"Create publishing" dialog, which opens a title's Gestión page."""

import re
from unittest import mock
from urllib.parse import quote, urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.messages import get_messages
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.forms import TitleForm
from comics.models import Publishing, Title
from comics.roles import ADMINISTRATORS
from comics.views.listing import PAGE_SIZE, RECENT_COUNT_LONG

from .base import ComiTestCase
from .factories import make_edition, make_publishing, make_title, make_user


class ManageTitlesTestCase(ComiTestCase):
    """A Gestión user (signed in, not a superuser), a plain collector and helpers to read the messages."""

    def setUp(self) -> None:
        self.manager = make_user(role=ADMINISTRATORS)
        self.collector = make_user()
        self.client.force_login(self.manager)

    def get(self, url: str, **params: str) -> HttpResponse:
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def messages(self, response: HttpResponse) -> list[str]:
        return [str(message) for message in get_messages(response.wsgi_request)]

    def log(self, title: Title) -> LogEntry:
        return LogEntry.objects.get(object_id=str(title.pk), content_type__model="title")

    def add_publishings(self, title: Title, count: int) -> None:
        for _ in range(count):
            make_publishing(title=title)


class ManageTitlePermissionTests(ManageTitlesTestCase):
    """Every view follows management_required: anonymous users go to the login, collectors get 403."""

    def setUp(self) -> None:
        super().setUp()
        self.title = make_title(name="Batman")

    def pages(self) -> list[str]:
        return [
            reverse("manage_titles"),
            reverse("manage_title_new"),
            reverse("manage_title_edit", args=[self.title.pk]),
        ]

    def test_gestion_users_can_open_every_page(self) -> None:
        for url in self.pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_collectors_get_403(self) -> None:
        self.client.force_login(self.collector)
        for url in self.pages():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, {"name": "Changed"}).status_code, 403)
        delete_url = reverse("manage_title_delete", args=[self.title.pk])
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertEqual(list(Title.objects.values_list("name", flat=True)), ["Batman"])

    def test_anonymous_users_go_to_the_login(self) -> None:
        self.client.logout()
        delete_url = reverse("manage_title_delete", args=[self.title.pk])
        responses = [self.client.get(url) for url in self.pages()] + [self.client.post(delete_url)]
        for response in responses:
            with self.subTest(url=response.wsgi_request.path):
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Title.objects.filter(pk=self.title.pk).exists())

    def test_delete_only_accepts_post(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_title_delete", args=[self.title.pk])).status_code, 405)
        self.assertTrue(Title.objects.filter(pk=self.title.pk).exists())

    def test_missing_titles_are_404(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_title_edit", args=[999999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("manage_title_delete", args=[999999])).status_code, 404)


class ManageTitleListTests(ManageTitlesTestCase):
    url = reverse_lazy("manage_titles")

    def names(self, **params: str) -> list[str]:
        return [title.name for title in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_the_publishing_count(self) -> None:
        batman = make_title(name="Batman")
        self.add_publishings(batman, 3)
        spawn = make_title(name="Spawn")
        self.add_publishings(spawn, 1)
        make_title(name="Unused")

        response = self.get(self.url)
        counts = {title.name: title.publishing_count for title in response.context["page_obj"]}
        self.assertEqual(counts, {"Batman": 3, "Spawn": 1, "Unused": 0})
        self.assertContains(response, "3 publishings")
        self.assertRegex(response.content.decode(), r"1 publishing\s*</span>")
        self.assertContains(response, "0 publishings")
        self.assertContains(response, "3 titles")
        self.assertContains(response, reverse("manage_title_delete", args=[batman.pk]))

    def test_the_count_is_plain_text(self) -> None:
        # The publishing list has no filter by title, so the chip links nowhere; an unused title's
        # chip is not highlighted.
        self.add_publishings(make_title(name="Batman"), 2)
        make_title(name="Unused")
        content = self.get(self.url).content.decode()
        chip = r'<(\w+) class="md-assist-chip([^"]*)">\s*<span[^>]*>collections_bookmark</span>\s*{}'
        used = re.search(chip.format("2 publishings"), content)
        unused = re.search(chip.format("0 publishings"), content)
        self.assertEqual((used[1], used[2]), ("span", " md-assist-chip--primary"))
        self.assertEqual((unused[1], unused[2]), ("span", ""))

    def test_rows_leave_no_room_for_a_thumbnail(self) -> None:
        make_title(name="Batman")
        content = self.get(self.url).content.decode()
        self.assertIn('<li class="manage-row manage-row--no-thumb">', content)
        self.assertNotIn("manage-row__thumb", content)

    def test_rows_link_to_the_edit_page_back_to_the_list(self) -> None:
        batman = make_title(name="Batman")
        response = self.get(self.url, q="bat")
        back = f"next={quote(f'{self.url}?q=bat')}"  # the urlencode template filter keeps the slashes
        self.assertContains(response, f"{reverse('manage_title_edit', args=[batman.pk])}?{back}")

    def test_search_covers_the_name(self) -> None:
        make_title(name="Batman")
        make_title(name="Batgirl")
        make_title(name="Robin")
        self.assertEqual(self.names(q="BAT"), ["Batgirl", "Batman"])
        self.assertEqual(self.names(q="  robin "), ["Robin"])
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No titles match these filters.")
        self.assertContains(response, "0 titles")

    def test_filters_the_titles_without_editions(self) -> None:
        make_title(name="No publishings")
        self.add_publishings(make_title(name="Empty publishings"), 2)
        batman = make_title(name="Batman")
        self.add_publishings(batman, 1)  # one empty publishing next to one with editions
        used = make_publishing(title=batman)
        make_edition(publishing=used, number="1")
        make_edition(publishing=used, number="2")

        self.assertEqual(self.names(editions="none"), ["Empty publishings", "No publishings"])
        self.assertEqual(self.names(editions="none", q="empty"), ["Empty publishings"])
        self.assertEqual(self.names(editions="nope"), ["Batman", "Empty publishings", "No publishings"])

        response = self.get(self.url, editions="none")
        self.assertEqual(response.context["recent"], [])
        self.assertEqual([title.publishing_count for title in response.context["page_obj"]], [2, 0])
        self.assertContains(response, '<option value="none" selected>Without editions</option>', html=True)
        self.assertContains(response, "2 titles")
        self.assertContains(response, "Clear")
        # The rows and "New title" come back to the filtered list.
        self.assertContains(response, f"next={quote(f'{self.url}?editions=none')}")

    def test_sorted_by_name_and_paginated(self) -> None:
        for index in reversed(range(PAGE_SIZE + 1)):
            make_title(name=f"Title {index:03d}")
        self.assertEqual(self.names()[:2], ["Title 000", "Title 001"])
        self.assertEqual(len(self.names()), PAGE_SIZE)
        self.assertEqual(self.names(page="2"), [f"Title {PAGE_SIZE:03d}"])

    def test_the_latest_titles_go_first_on_the_unfiltered_first_page(self) -> None:
        titles = [make_title(name=f"Title {index:03d}") for index in range(PAGE_SIZE + 1)]
        self.add_publishings(titles[-1], 2)

        response = self.get(self.url)
        recent = response.context["recent"]
        self.assertEqual([title.pk for title in recent], [t.pk for t in reversed(titles)][:RECENT_COUNT_LONG])
        self.assertEqual(recent[0].publishing_count, 2)
        self.assertContains(response, "manage-rows--recent")
        self.assertContains(response, "Recently added")

        for params in [{"q": "Title"}, {"page": "2"}]:
            with self.subTest(params=params):
                response = self.get(self.url, **params)
                self.assertEqual(response.context["recent"], [])
                self.assertNotContains(response, "Recently added")

    def test_query_count_does_not_grow_with_the_titles(self) -> None:
        self.add_publishings(make_title(), 1)
        with CaptureQueriesContext(connection) as few:
            self.get(self.url)
        for _ in range(5):
            self.add_publishings(make_title(), 2)
        with CaptureQueriesContext(connection) as many:
            self.get(self.url)
        self.assertEqual(len(many), len(few))


class ManageTitleFormTests(ManageTitlesTestCase):
    new_url = reverse_lazy("manage_title_new")

    def test_new_form(self) -> None:
        response = self.get(self.new_url)
        self.assertIsNone(response.context["title"])
        self.assertContains(response, "New title")
        self.assertNotContains(response, "0 publishings")

    def test_creates_a_title_and_logs_it(self) -> None:
        back = f"{reverse('manage_titles')}?q=bat"
        response = self.client.post(self.new_url, {"name": "  Batman  ", "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)

        title = Title.objects.get()
        self.assertEqual(title.name, "Batman")
        entry = self.log(title)
        self.assertEqual(
            (entry.user, entry.action_flag, entry.change_message), (self.manager, ADDITION, "Creado desde Gestión.")
        )
        self.assertEqual(self.messages(response), ["Title created: Batman"])

    def test_save_and_continue_opens_the_new_title(self) -> None:
        response = self.client.post(self.new_url, {"name": "Batman", "save_continue": "1"})
        title = Title.objects.get()
        next_query = urlencode({"next": reverse("manage_titles")})
        expected = f"{reverse('manage_title_edit', args=[title.pk])}?{next_query}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_edit_page_shows_the_publishing_count(self) -> None:
        title = make_title(name="Batman")
        self.add_publishings(title, 2)
        response = self.get(reverse("manage_title_edit", args=[title.pk]))
        self.assertContains(response, "Edit title")
        self.assertContains(response, "2 publishings")
        self.assertContains(response, reverse("manage_title_delete", args=[title.pk]))

    def test_renames_a_title_and_logs_it(self) -> None:
        title = make_title(name="Batmn")
        self.add_publishings(title, 1)
        response = self.client.post(reverse("manage_title_edit", args=[title.pk]), {"name": "Batman"})
        self.assertRedirects(response, reverse("manage_titles"), fetch_redirect_response=False)
        title.refresh_from_db()
        self.assertEqual(title.name, "Batman")
        self.assertEqual(Publishing.objects.get().title, title)
        entry = self.log(title)
        self.assertEqual((entry.action_flag, entry.change_message), (CHANGE, "Modificado desde Gestión."))
        self.assertEqual(self.messages(response), ["Title saved: Batman"])

    def test_changing_only_the_case_of_its_own_name_is_not_a_duplicate(self) -> None:
        title = make_title(name="batman")
        response = self.client.post(reverse("manage_title_edit", args=[title.pk]), {"name": "Batman"})
        self.assertEqual(response.status_code, 302)
        title.refresh_from_db()
        self.assertEqual(title.name, "Batman")

    def test_a_duplicate_name_is_a_form_error_ignoring_case(self) -> None:
        make_title(name="Batman")
        other = make_title(name="Spawn")
        for url in [self.new_url, reverse("manage_title_edit", args=[other.pk])]:
            for name in ["Batman", " BATMAN "]:
                with self.subTest(url=url, name=name):
                    response = self.client.post(url, {"name": name})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(
                        response.context["form"].errors["name"], ["A title with that name already exists."]
                    )
                    self.assertContains(response, "A title with that name already exists.")
        self.assertEqual(sorted(Title.objects.values_list("name", flat=True)), ["Batman", "Spawn"])
        self.assertFalse(LogEntry.objects.filter(content_type__model="title").exists())

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the name just before the save.
        real_save = TitleForm.save

        def racing_save(form: TitleForm, *args: object, **kwargs: object) -> Title:
            Title.objects.create(name="Batman")
            return real_save(form, *args, **kwargs)

        title = make_title(name="Spawn")
        for url in [self.new_url, reverse("manage_title_edit", args=[title.pk])]:
            with self.subTest(url=url):
                with mock.patch.object(TitleForm, "save", racing_save):
                    response = self.client.post(url, {"name": "Batman"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["form"].errors["name"], ["A title with that name already exists."])
                self.assertContains(response, "A title with that name already exists.")
                self.assertEqual(self.messages(response), [])
        # The other request's row is rolled back with the refused save in this test.
        self.assertEqual(list(Title.objects.values_list("name", flat=True)), ["Spawn"])
        self.assertFalse(LogEntry.objects.filter(content_type__model="title").exists())

    def test_a_rejected_post_keeps_showing_the_stored_name(self) -> None:
        # A save the database refuses has already put the posted name on the form's instance; the page
        # still shows the stored one.
        real_save = TitleForm.save

        def racing_save(form: TitleForm, *args: object, **kwargs: object) -> Title:
            Title.objects.create(name="Batman")
            return real_save(form, *args, **kwargs)

        title = make_title(name="Spawn")
        with mock.patch.object(TitleForm, "save", racing_save):
            response = self.client.post(reverse("manage_title_edit", args=[title.pk]), {"name": "Batman"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="is-current">Spawn</span>')
        self.assertContains(response, 'data-delete-name="Spawn"')
        title.refresh_from_db()
        self.assertEqual(title.name, "Spawn")

    def test_a_missing_name_redisplays_the_form(self) -> None:
        response = self.client.post(self.new_url, {"name": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name"})
        self.assertContains(response, "Check the highlighted fields.")
        self.assertFalse(Title.objects.exists())

    def test_back_url_only_follows_local_urls(self) -> None:
        response = self.client.post(self.new_url, {"name": "Batman", "next": "https://evil.example/"})
        self.assertRedirects(response, reverse("manage_titles"), fetch_redirect_response=False)


class ManageTitleDeleteTests(ManageTitlesTestCase):
    def delete(self, title: Title, **data: str) -> HttpResponse:
        return self.client.post(reverse("manage_title_delete", args=[title.pk]), data)

    def assert_kept(self, title: Title, response: HttpResponse, message: str) -> None:
        self.assertRedirects(response, reverse("manage_titles"), fetch_redirect_response=False)
        self.assertTrue(Title.objects.filter(pk=title.pk).exists())
        self.assertEqual(self.messages(response), [message])
        # The history entry is rolled back with the failed deletion.
        self.assertFalse(LogEntry.objects.filter(object_id=str(title.pk), action_flag=DELETION).exists())

    def test_deletes_an_unused_title(self) -> None:
        title = make_title(name="Batman")
        back = f"{reverse('manage_titles')}?q=bat"
        response = self.delete(title, next=back)
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertFalse(Title.objects.exists())
        entry = self.log(title)
        self.assertEqual((entry.action_flag, entry.change_message), (DELETION, "Eliminado desde Gestión."))
        self.assertEqual(self.messages(response), ["Title deleted: Batman"])

    def test_a_title_used_by_one_publishing_is_kept(self) -> None:
        title = make_title(name="Batman")
        self.add_publishings(title, 1)
        response = self.delete(title)
        self.assert_kept(title, response, "“Batman” cannot be deleted: it is the title of 1 publishing.")
        self.assertEqual(Publishing.objects.filter(title=title).count(), 1)

    def test_a_title_used_by_several_publishings_is_kept(self) -> None:
        title = make_title(name="Batman")
        self.add_publishings(title, 3)
        response = self.delete(title)
        self.assert_kept(title, response, "“Batman” cannot be deleted: it is the title of 3 publishings.")
        self.assertEqual(Publishing.objects.filter(title=title).count(), 3)

    def test_a_publishing_added_after_the_protect_check_keeps_the_title(self) -> None:
        # Another request adds a publishing between Django's PROTECT check and the DELETE: the
        # database's foreign key refuses it. Here the publishing exists and the deletion raises that
        # refusal.
        title = make_title(name="Batman")
        self.add_publishings(title, 1)
        with mock.patch.object(Title, "delete", side_effect=IntegrityError("fk")):
            response = self.delete(title)
        self.assert_kept(title, response, "“Batman” cannot be deleted: it is the title of 1 publishing.")

    def test_a_refused_deletion_with_no_publishings_left_asks_to_try_again(self) -> None:
        title = make_title(name="Batman")
        with mock.patch.object(Title, "delete", side_effect=IntegrityError("fk")):
            response = self.delete(title)
        self.assert_kept(title, response, "“Batman” could not be deleted. Try again.")


class PublishingDialogTitlePencilTests(ManageTitlesTestCase):
    """The pencil next to the title select of the "Create publishing" dialog (edition form)."""

    def test_opens_the_gestion_page_of_the_chosen_title_for_a_non_superuser(self) -> None:
        self.assertFalse(self.manager.is_superuser)
        title = make_title(name="Batman")
        html = self.get(reverse("manage_edition_new")).content.decode()
        pencil = re.search(r'data-related-edit data-for="id_[\w-]*-title"\s+data-url-template="([^"]+)"', html)
        self.assertIsNotNone(pencil)
        self.assertEqual(pencil[1], reverse("manage_title_edit", args=[0]))
        self.assertNotIn(reverse("admin:comics_title_change", args=[0]), html)
        # related_links.js swaps the last "/0/" of the template for the chosen id.
        url = re.sub(r"/0/(?=[^/]*$)", f"/{title.pk}/", pencil[1])
        self.assertEqual(self.get(url).context["title"], title)
