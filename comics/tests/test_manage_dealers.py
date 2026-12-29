"""Gestión of the participants (Dealer): list with search and usage counts, create, edit and delete,
which Collection.participant and Collectable.participant (PROTECT) block while pieces use it."""

import re
from unittest import mock
from urllib.parse import quote, urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.messages import get_messages
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.forms import DealerForm
from comics.models import Collectable, Collection, Dealer
from comics.roles import ADMINISTRATORS
from comics.views.listing import PAGE_SIZE

from .base import ComiTestCase
from .factories import make_article, make_collectable, make_collection, make_dealer, make_edition, make_user


class ManageDealersTestCase(ComiTestCase):
    """A Gestión user (signed in), a plain collector and helpers to add pieces and read the messages."""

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

    def log(self, dealer: Dealer) -> LogEntry:
        return LogEntry.objects.get(object_id=str(dealer.pk), content_type__model="dealer")

    def add_pieces(self, dealer: Dealer, *, collections: int = 0, collectables: int = 0) -> None:
        for _ in range(collections):
            make_collection(collector=self.collector, edition=make_edition(), participant=dealer)
        for _ in range(collectables):
            make_collectable(collector=self.collector, article=make_article(), participant=dealer)


class ManageDealerPermissionTests(ManageDealersTestCase):
    """Every view follows management_required: anonymous users go to the login, collectors get 403."""

    def setUp(self) -> None:
        super().setUp()
        self.dealer = make_dealer(owner=self.collector, name="Toy Shop")

    def pages(self) -> list[str]:
        return [
            reverse("manage_dealers"),
            reverse("manage_dealer_new"),
            reverse("manage_dealer_edit", args=[self.dealer.pk]),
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
        delete_url = reverse("manage_dealer_delete", args=[self.dealer.pk])
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertEqual(list(Dealer.objects.values_list("name", flat=True)), ["Toy Shop"])

    def test_anonymous_users_go_to_the_login(self) -> None:
        self.client.logout()
        delete_url = reverse("manage_dealer_delete", args=[self.dealer.pk])
        responses = [self.client.get(url) for url in self.pages()] + [self.client.post(delete_url)]
        for response in responses:
            with self.subTest(url=response.wsgi_request.path):
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Dealer.objects.filter(pk=self.dealer.pk).exists())

    def test_delete_only_accepts_post(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_dealer_delete", args=[self.dealer.pk])).status_code, 405)
        self.assertTrue(Dealer.objects.filter(pk=self.dealer.pk).exists())

    def test_missing_dealers_are_404(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_dealer_edit", args=[999999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("manage_dealer_delete", args=[999999])).status_code, 404)


class ManageDealerListTests(ManageDealersTestCase):
    url = reverse_lazy("manage_dealers")

    def names(self, **params: str) -> list[str]:
        return [dealer.name for dealer in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_the_data_and_both_counts_without_multiplying_them(self) -> None:
        shop = make_dealer(owner=self.collector, name="Toy Shop", real_name="Juan Pérez", fb="toyshop.mx")
        self.add_pieces(shop, collections=3, collectables=2)
        make_dealer(owner=self.collector, name="Unused")

        response = self.get(self.url)
        rows = {dealer.name: dealer for dealer in response.context["page_obj"]}
        self.assertEqual((rows["Toy Shop"].collection_count, rows["Toy Shop"].collectable_count), (3, 2))
        self.assertEqual((rows["Unused"].collection_count, rows["Unused"].collectable_count), (0, 0))
        self.assertContains(response, "Juan Pérez")
        self.assertContains(response, "toyshop.mx")
        self.assertContains(response, "3 collection pieces")
        self.assertContains(response, "2 collectable pieces")
        self.assertContains(response, "2 participants")
        self.assertContains(response, f"Owner: {self.collector.username} · Juan Pérez · Facebook: toyshop.mx")
        self.assertContains(response, f"{reverse('manage_collections')}?participant={shop.pk}")
        self.assertContains(response, reverse("manage_dealer_delete", args=[shop.pk]))

    def test_rows_leave_no_room_for_a_thumbnail(self) -> None:
        make_dealer(owner=self.collector, name="Toy Shop")
        content = self.get(self.url).content.decode()
        self.assertIn('<li class="manage-row manage-row--no-thumb">', content)
        self.assertNotIn("manage-row__thumb", content)

    def test_the_collection_chip_only_links_when_there_are_pieces(self) -> None:
        # With no collection pieces the filtered collection list would be empty: plain text instead.
        used = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(used, collections=1)
        unused = make_dealer(owner=self.collector, name="Unused")
        content = self.get(self.url).content.decode()
        chip = r'<(\w+) class="md-assist-chip([^"]*)"[^>]*>\s*<span[^>]*>inventory_2</span>\s*{}'
        linked = re.search(chip.format("1 collection piece"), content)
        plain = re.search(chip.format("0 collection pieces"), content)
        self.assertEqual((linked[1], linked[2]), ("a", " text-decoration-none md-assist-chip--primary"))
        self.assertEqual((plain[1], plain[2]), ("span", ""))
        self.assertIn(f"?participant={used.pk}", content)
        self.assertNotIn(f"?participant={unused.pk}", content)

    def test_rows_link_to_the_edit_page_back_to_the_list(self) -> None:
        shop = make_dealer(owner=self.collector, name="Toy Shop")
        response = self.get(self.url, q="toy")
        back = f"next={quote(f'{self.url}?q=toy')}"  # the urlencode template filter keeps the slashes
        self.assertContains(response, f"{reverse('manage_dealer_edit', args=[shop.pk])}?{back}")

    def test_search_covers_name_real_name_and_facebook(self) -> None:
        make_dealer(owner=self.collector, name="Toy Shop")
        make_dealer(owner=self.collector, name="Comic Store", real_name="Ana Toyota")
        make_dealer(owner=self.collector, name="Venom Corner", fb="facebook.com/toys-and-more")
        make_dealer(owner=self.collector, name="Batman Place")
        self.assertEqual(self.names(q="toy"), ["Comic Store", "Toy Shop", "Venom Corner"])
        self.assertEqual(self.names(q="  batman "), ["Batman Place"])
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No participants match this search.")
        self.assertContains(response, "0 participants")

    def test_filters_by_owner(self) -> None:
        make_dealer(owner=self.collector, name="Toy Shop")
        make_dealer(owner=self.manager, name="Toy Shop")
        make_dealer(owner=self.manager, name="Comic Store")
        response = self.get(self.url, owner=str(self.manager.pk))
        self.assertEqual([dealer.name for dealer in response.context["page_obj"]], ["Comic Store", "Toy Shop"])
        self.assertContains(
            response, f'<option value="{self.manager.pk}" selected>{self.manager.username}</option>', html=True
        )
        self.assertContains(response, "Clear")
        self.assertEqual(self.names(owner=str(self.manager.pk), q="toy"), ["Toy Shop"])
        self.assertEqual(len(self.names(owner="abc")), 3)  # malformed: ignored

    def test_sorted_by_name_and_paginated(self) -> None:
        for index in reversed(range(PAGE_SIZE + 1)):
            make_dealer(owner=self.collector, name=f"Dealer {index:03d}")
        self.assertEqual(self.names()[:2], ["Dealer 000", "Dealer 001"])
        self.assertEqual(len(self.names()), PAGE_SIZE)
        self.assertEqual(self.names(page="2"), [f"Dealer {PAGE_SIZE:03d}"])

    def test_query_count_does_not_grow_with_the_dealers(self) -> None:
        self.add_pieces(make_dealer(owner=self.collector), collections=1, collectables=1)
        with CaptureQueriesContext(connection) as few:
            self.get(self.url)
        for _ in range(5):
            self.add_pieces(make_dealer(owner=self.collector), collections=2, collectables=1)
        with CaptureQueriesContext(connection) as many:
            self.get(self.url)
        self.assertEqual(len(many), len(few))


class ManageDealerFormTests(ManageDealersTestCase):
    new_url = reverse_lazy("manage_dealer_new")

    def data(self, **fields: str) -> dict[str, str]:
        values = {"owner": str(self.collector.pk), "name": "Toy Shop", "real_name": "", "fb": ""}
        values.update(fields)
        return values

    def test_new_form(self) -> None:
        response = self.get(self.new_url)
        self.assertIsNone(response.context["dealer"])
        self.assertEqual(response.context["form"]["owner"].value(), self.manager.pk)
        self.assertContains(response, "New participant")
        self.assertNotContains(response, "collection piece")

    def test_creates_a_dealer_and_logs_it(self) -> None:
        back = f"{reverse('manage_dealers')}?q=toy"
        response = self.client.post(self.new_url, self.data(real_name="Juan Pérez", fb="toyshop.mx", next=back))
        self.assertRedirects(response, back, fetch_redirect_response=False)

        dealer = Dealer.objects.get()
        self.assertEqual((dealer.name, dealer.real_name, dealer.fb), ("Toy Shop", "Juan Pérez", "toyshop.mx"))
        self.assertEqual(dealer.owner, self.collector)
        entry = self.log(dealer)
        self.assertEqual(
            (entry.user, entry.action_flag, entry.change_message), (self.manager, ADDITION, "Creado desde Gestión.")
        )
        self.assertEqual(self.messages(response), ["Participant created: Toy Shop"])

    def test_save_and_continue_opens_the_new_dealer(self) -> None:
        response = self.client.post(self.new_url, self.data(save_continue="1"))
        dealer = Dealer.objects.get()
        next_query = urlencode({"next": reverse("manage_dealers")})
        expected = f"{reverse('manage_dealer_edit', args=[dealer.pk])}?{next_query}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_edit_page_shows_the_usage_counts(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(dealer, collections=1, collectables=2)
        response = self.get(reverse("manage_dealer_edit", args=[dealer.pk]))
        self.assertContains(response, "Edit participant")
        self.assertContains(response, "1 collection piece")
        self.assertContains(response, "2 collectable pieces")
        self.assertContains(response, f"{reverse('manage_collections')}?participant={dealer.pk}")

    def test_edits_a_dealer_and_logs_it(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Old name")
        url = reverse("manage_dealer_edit", args=[dealer.pk])
        response = self.client.post(url, self.data(name="New name", fb="newname"))
        self.assertRedirects(response, reverse("manage_dealers"), fetch_redirect_response=False)
        dealer.refresh_from_db()
        self.assertEqual((dealer.name, dealer.fb), ("New name", "newname"))
        entry = self.log(dealer)
        self.assertEqual((entry.action_flag, entry.change_message), (CHANGE, "Modificado desde Gestión."))
        self.assertEqual(self.messages(response), ["Participant saved: New name"])

    def test_keeping_its_own_name_is_not_a_duplicate(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        response = self.client.post(reverse("manage_dealer_edit", args=[dealer.pk]), self.data(real_name="Juan"))
        self.assertEqual(response.status_code, 302)
        dealer.refresh_from_db()
        self.assertEqual(dealer.real_name, "Juan")

    def test_a_duplicate_name_is_a_form_error(self) -> None:
        make_dealer(owner=self.collector, name="Toy Shop")
        other = make_dealer(owner=self.collector, name="Comic Store")
        for url in [self.new_url, reverse("manage_dealer_edit", args=[other.pk])]:
            with self.subTest(url=url):
                response = self.client.post(url, self.data())
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.context["form"].errors["name"], ["A participant with that name already exists."]
                )
                self.assertContains(response, "A participant with that name already exists.")
        self.assertEqual(Dealer.objects.filter(name="Toy Shop").count(), 1)
        self.assertFalse(LogEntry.objects.filter(content_type__model="dealer").exists())

    def test_the_same_name_of_another_owner_is_not_a_duplicate(self) -> None:
        make_dealer(owner=self.manager, name="Toy Shop")
        self.assertEqual(self.client.post(self.new_url, self.data()).status_code, 302)
        self.assertEqual(Dealer.objects.filter(name="Toy Shop").count(), 2)

    def test_the_owner_changes_only_without_pieces(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        url = reverse("manage_dealer_edit", args=[dealer.pk])
        self.assertFalse(self.get(url).context["form"].owner_locked)
        self.assertEqual(self.client.post(url, self.data(owner=str(self.manager.pk))).status_code, 302)
        dealer.refresh_from_db()
        self.assertEqual(dealer.owner, self.manager)

    def test_the_owner_of_a_dealer_with_pieces_is_locked(self) -> None:
        message = "The owner cannot change: this participant already has pieces."
        for pieces in [{"collections": 1}, {"collectables": 1}]:
            with self.subTest(pieces=pieces):
                dealer = make_dealer(owner=self.collector)
                self.add_pieces(dealer, **pieces)
                url = reverse("manage_dealer_edit", args=[dealer.pk])
                response = self.get(url)
                choices = list(response.context["form"].fields["owner"].widget.choices)
                self.assertEqual(choices, [(self.collector.pk, self.collector.username)])
                self.assertContains(response, message)

                # A forged or outdated submission is refused with the reason, not ignored.
                response = self.client.post(url, self.data(name=dealer.name, owner=str(self.manager.pk)))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["form"].errors["owner"], [message])
                dealer.refresh_from_db()
                self.assertEqual(dealer.owner, self.collector)
                # The rest can still be edited.
                response = self.client.post(url, self.data(name=dealer.name, real_name="Juan"))
                self.assertEqual(response.status_code, 302)

    def test_a_piece_added_while_the_owner_changes_is_a_form_error(self) -> None:
        # The piece appears after the form checked the owner: Dealer.save refuses the change.
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        real_save = DealerForm.save

        def racing_save(form: DealerForm, *args: object, **kwargs: object) -> Dealer:
            self.add_pieces(Dealer.objects.get(pk=dealer.pk), collections=1)
            return real_save(form, *args, **kwargs)

        with mock.patch.object(DealerForm, "save", racing_save):
            response = self.client.post(
                reverse("manage_dealer_edit", args=[dealer.pk]), self.data(owner=str(self.manager.pk))
            )
        self.assertEqual(response.status_code, 200)
        self.assertIn("owner", response.context["form"].errors)
        dealer.refresh_from_db()
        self.assertEqual(dealer.owner, self.collector)

    def test_a_fixed_owner_replaces_the_field_and_keeps_the_duplicate_check(self) -> None:
        make_dealer(owner=self.manager, name="Toy Shop")
        form = DealerForm({"name": "Toy Shop", "owner": self.collector.pk}, owner=self.manager)
        self.assertNotIn("owner", form.fields)
        self.assertEqual(form.errors["name"], ["A participant with that name already exists."])
        form = DealerForm({"name": "Toy Shop", "owner": self.manager.pk}, owner=self.collector)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().owner, self.collector)

    def test_a_rejected_post_keeps_showing_the_stored_name(self) -> None:
        make_dealer(owner=self.collector, name="Toy Shop")
        dealer = make_dealer(owner=self.collector, name="Comic Store")
        response = self.client.post(reverse("manage_dealer_edit", args=[dealer.pk]), self.data())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="is-current">Comic Store</span>')
        self.assertContains(response, 'data-delete-name="Comic Store"')
        dealer.refresh_from_db()
        self.assertEqual(dealer.name, "Comic Store")

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the name just before the save.
        real_save = DealerForm.save
        collector = self.collector

        def racing_save(form: DealerForm, *args: object, **kwargs: object) -> Dealer:
            Dealer.objects.create(owner=collector, name="Toy Shop")
            return real_save(form, *args, **kwargs)

        dealer = make_dealer(owner=self.collector, name="Comic Store")
        for url in [self.new_url, reverse("manage_dealer_edit", args=[dealer.pk])]:
            with self.subTest(url=url):
                with mock.patch.object(DealerForm, "save", racing_save):
                    response = self.client.post(url, self.data())
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.context["form"].errors["name"], ["A participant with that name already exists."]
                )
                self.assertContains(response, "A participant with that name already exists.")
                self.assertEqual(self.messages(response), [])
        # The other request's row is rolled back with the refused save in this test.
        self.assertEqual(list(Dealer.objects.values_list("name", flat=True)), ["Comic Store"])
        self.assertFalse(LogEntry.objects.filter(content_type__model="dealer").exists())

    def test_a_missing_name_redisplays_the_form(self) -> None:
        response = self.client.post(self.new_url, self.data(name="  "))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name"})
        self.assertContains(response, "Check the highlighted fields.")
        self.assertFalse(Dealer.objects.exists())

    def test_back_url_only_follows_local_urls(self) -> None:
        response = self.client.post(self.new_url, self.data(next="https://evil.example/"))
        self.assertRedirects(response, reverse("manage_dealers"), fetch_redirect_response=False)


class ManageDealerDeleteTests(ManageDealersTestCase):
    def delete(self, dealer: Dealer, **data: str) -> HttpResponse:
        return self.client.post(reverse("manage_dealer_delete", args=[dealer.pk]), data)

    def assert_kept(self, dealer: Dealer, response: HttpResponse, message: str) -> None:
        self.assertRedirects(response, reverse("manage_dealers"), fetch_redirect_response=False)
        self.assertTrue(Dealer.objects.filter(pk=dealer.pk).exists())
        self.assertEqual(self.messages(response), [message])
        # The history entry is rolled back with the failed deletion.
        self.assertFalse(LogEntry.objects.filter(object_id=str(dealer.pk), action_flag=DELETION).exists())

    def test_deletes_an_unused_dealer(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        back = f"{reverse('manage_dealers')}?q=toy"
        response = self.delete(dealer, next=back)
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertFalse(Dealer.objects.exists())
        entry = self.log(dealer)
        self.assertEqual((entry.action_flag, entry.change_message), (DELETION, "Eliminado desde Gestión."))
        self.assertEqual(self.messages(response), ["Participant deleted: Toy Shop"])

    def test_a_dealer_used_by_a_collection_piece_is_kept(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(dealer, collections=1)
        response = self.delete(dealer)
        self.assert_kept(dealer, response, "“Toy Shop” cannot be deleted: it is the participant of 1 collection piece.")
        self.assertEqual(Collection.objects.filter(participant=dealer).count(), 1)

    def test_a_dealer_used_by_collectable_pieces_is_kept(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(dealer, collectables=2)
        response = self.delete(dealer)
        self.assert_kept(
            dealer, response, "“Toy Shop” cannot be deleted: it is the participant of 2 collectable pieces."
        )
        self.assertEqual(Collectable.objects.filter(participant=dealer).count(), 2)

    def test_a_dealer_used_by_both_kinds_names_both_counts(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(dealer, collections=2, collectables=1)
        response = self.delete(dealer)
        self.assert_kept(
            dealer,
            response,
            "“Toy Shop” cannot be deleted: it is the participant of 2 collection pieces and 1 collectable piece.",
        )

    def test_a_piece_added_after_the_protect_check_keeps_the_dealer(self) -> None:
        # Another request adds a piece between Django's PROTECT check and the DELETE: the database's
        # foreign key refuses it. Here the piece exists and the deletion raises that refusal.
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        self.add_pieces(dealer, collections=1)
        with mock.patch.object(Dealer, "delete", side_effect=IntegrityError("fk")):
            response = self.delete(dealer)
        self.assert_kept(dealer, response, "“Toy Shop” cannot be deleted: it is the participant of 1 collection piece.")

    def test_a_refused_deletion_with_no_pieces_left_asks_to_try_again(self) -> None:
        dealer = make_dealer(owner=self.collector, name="Toy Shop")
        with mock.patch.object(Dealer, "delete", side_effect=IntegrityError("fk")):
            response = self.delete(dealer)
        self.assert_kept(dealer, response, "“Toy Shop” could not be deleted. Try again.")
