"""Participants (Dealer) are private to a user: the model rules, the participant list of the piece forms
and its API, the Django admin and the migrations that gave the existing participants an owner."""

from importlib import import_module

from django.apps import apps
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.state import StateApps
from django.http import HttpResponse
from django.test import TransactionTestCase, override_settings
from django.urls import reverse

from comics.models import Collectable, Collection, Dealer
from comics.roles import ADMINISTRATORS

from .base import TEST_MEDIA_ROOT, TEST_STORAGES, ComiTestCase
from .factories import (
    make_article,
    make_collectable,
    make_collection,
    make_dealer,
    make_edition,
    make_superuser,
    make_user,
)

assign_migration = import_module("comics.migrations.0128_assign_dealer_owner")

WRONG_OWNER = "The participant must belong to the collector of the piece."


class DealerOwnerTestCase(ComiTestCase):
    """Two collectors, each with a participant called "Toy Shop"."""

    def setUp(self) -> None:
        self.alice = make_user(username="alice")
        self.bob = make_user(username="bob")
        self.mine = make_dealer(owner=self.alice, name="Toy Shop")
        self.theirs = make_dealer(owner=self.bob, name="Toy Shop")
        self.edition = make_edition()
        self.article = make_article()


class DealerModelTests(DealerOwnerTestCase):
    def test_the_name_is_unique_per_owner(self) -> None:
        with self.assertRaises(IntegrityError), transaction.atomic():
            Dealer.objects.create(owner=self.alice, name="Toy Shop")
        self.assertEqual(Dealer.objects.filter(name="Toy Shop").count(), 2)

    def test_for_owner(self) -> None:
        self.assertEqual(list(Dealer.objects.for_owner(self.alice)), [self.mine])

    def test_a_piece_only_accepts_a_participant_of_its_collector(self) -> None:
        for piece in [
            Collection(collector=self.alice, edition=self.edition),
            Collectable(collector=self.alice, article=self.article),
        ]:
            with self.subTest(model=type(piece).__name__):
                piece.participant = self.theirs
                for check in (piece.clean, piece.save):
                    with self.assertRaises(ValidationError) as raised:
                        check()
                    self.assertEqual(raised.exception.message_dict, {"participant": [WRONG_OWNER]})
                self.assertFalse(type(piece).objects.exists())
                piece.participant = None
                piece.save()
                piece.participant = self.mine
                piece.save()
                # Nor can the piece move to another collector with its participant.
                piece.collector = self.bob
                with self.assertRaises(ValidationError):
                    piece.save()

    def test_the_owner_of_a_dealer_with_pieces_cannot_change(self) -> None:
        make_collection(collector=self.alice, edition=self.edition, participant=self.mine)
        self.mine.owner = self.bob
        self.mine.name = "Other"
        with self.assertRaises(ValidationError) as raised:
            self.mine.save()
        self.assertEqual(set(raised.exception.message_dict), {"owner"})


class PieceFormParticipantTests(DealerOwnerTestCase):
    """The participant of the four piece pages: comics and collectables, own and in Gestión."""

    def data(self, **fields: object) -> dict[str, object]:
        return {
            "edition": self.edition.pk,
            "article": self.article.pk,
            "trade_type": "buying",
            "trade_date": "2024-05-10",
            "amount": "100.00",
            "valuation": "0",
            "notes": "",
            "signatures-TOTAL_FORMS": "0",
            "signatures-INITIAL_FORMS": "0",
            **fields,
        }

    def listed(self, response: HttpResponse) -> list[object]:
        """The dealers the participant select offers."""
        self.assertEqual(response.status_code, 200)
        options = [str(value) for value, _label in response.context["form"]["participant"].field.widget.choices]
        self.assertEqual(options.pop(0), "")
        return [Dealer.objects.get(pk=value) for value in options]

    def test_own_forms_list_and_accept_only_own_dealers(self) -> None:
        self.client.force_login(self.alice)
        for name, model in [("comics_piece_new", Collection), ("collectables_piece_new", Collectable)]:
            with self.subTest(page=name):
                url = reverse(name)
                self.assertEqual(self.listed(self.client.get(url)), [self.mine])

                # Someone else's dealer and one that does not exist are the same error.
                errors = []
                for pk in [self.theirs.pk, 999999]:
                    response = self.client.post(url, self.data(participant=pk))
                    self.assertEqual(self.listed(response), [self.mine])
                    self.assertNotContains(response, WRONG_OWNER)
                    errors.append(response.context["form"].errors.as_data()["participant"][0])
                self.assertEqual([error.code for error in errors], ["invalid_choice", "invalid_choice"])
                self.assertFalse(model.objects.exists())

                self.assertEqual(self.client.post(url, self.data(participant=self.mine.pk)).status_code, 302)
                self.assertEqual(model.objects.get().participant, self.mine)

    def test_gestion_forms_follow_the_chosen_collector(self) -> None:
        manager = make_user(role=ADMINISTRATORS)
        self.client.force_login(manager)
        for name, model in [("manage_collection_new", Collection), ("manage_collectable_new", Collectable)]:
            with self.subTest(page=name):
                url = reverse(name)
                response = self.client.get(url)
                self.assertEqual(self.listed(response), [])  # the manager's: none
                self.assertContains(response, "js/custom/participant_select.js")
                self.assertContains(response, reverse("comics_api_participants"))
                self.assertEqual(self.listed(self.client.get(url, {"collector": self.bob.pk})), [self.theirs])

                # A rejected submission lists the dealers of the submitted collector.
                data = self.data(collector=self.bob.pk, participant=self.mine.pk)
                response = self.client.post(url, data)
                self.assertEqual(self.listed(response), [self.theirs])
                self.assertEqual(set(response.context["form"].errors), {"participant"})
                response = self.client.post(url, {**data, "participant": self.theirs.pk, "amount": "x"})
                self.assertContains(
                    response, f'<option value="{self.theirs.pk}" selected>Toy Shop</option>', html=True
                )

                data["participant"] = self.theirs.pk
                self.assertEqual(self.client.post(url, data).status_code, 302)
                self.assertEqual(model.objects.get().participant, self.theirs)

    def test_editing_a_piece_lists_the_dealers_of_its_collector(self) -> None:
        self.client.force_login(make_user(role=ADMINISTRATORS))
        comic = make_collection(collector=self.bob, edition=self.edition, participant=self.theirs)
        figure = make_collectable(collector=self.bob, article=self.article, participant=self.theirs)
        for name, piece in [("manage_collection_edit", comic), ("manage_collectable_edit", figure)]:
            with self.subTest(page=name):
                self.assertEqual(self.listed(self.client.get(reverse(name, args=[piece.pk]))), [self.theirs])


class ParticipantsApiTests(DealerOwnerTestCase):
    def ids(self, **params: object) -> list[int]:
        response = self.client.get(reverse("comics_api_participants"), params)
        self.assertEqual(response.status_code, 200)
        return [item["id"] for item in response.json()["results"]]

    def test_requires_login(self) -> None:
        self.assertEqual(self.client.get(reverse("comics_api_participants")).status_code, 302)

    def test_only_gestion_users_may_ask_about_another_collector(self) -> None:
        self.client.force_login(self.alice)
        self.assertEqual(self.ids(), [self.mine.pk])
        self.assertEqual(self.ids(collector=self.bob.pk), [self.mine.pk])

        self.client.force_login(make_user(role=ADMINISTRATORS))
        self.assertEqual(self.ids(), [])
        self.assertEqual(self.ids(collector=self.bob.pk), [self.theirs.pk])

    def test_results_are_sorted_and_labelled(self) -> None:
        make_dealer(owner=self.alice, name="Comic Store")
        self.client.force_login(self.alice)
        results = self.client.get(reverse("comics_api_participants")).json()["results"]
        self.assertEqual([item["label"] for item in results], ["Comic Store", "Toy Shop"])


class DealerAdminTests(DealerOwnerTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client.force_login(make_superuser())

    def test_pages_show_filter_and_search_the_owner(self) -> None:
        url = reverse("admin:comics_dealer_changelist")
        for params in [{"q": "alice"}, {"owner__id__exact": self.alice.pk}]:
            with self.subTest(params=params):
                response = self.client.get(url, params)
                self.assertEqual(list(response.context["cl"].result_list), [self.mine])
        response = self.client.get(reverse("admin:comics_dealer_change", args=[self.mine.pk]))
        self.assertContains(response, 'name="owner"')

    def test_pieces_with_another_users_dealer_are_a_form_error(self) -> None:
        data = {
            "collector": self.alice.pk,
            "edition": self.edition.pk,
            "article": self.article.pk,
            "trade_type": "buying",
            "trade_date": "2024-05-10",
            "amount": "1",
            "valuation": "0",
            "participant": self.theirs.pk,
            "signature_set-TOTAL_FORMS": "0",
            "signature_set-INITIAL_FORMS": "0",
        }
        for name in ["collection", "collectable"]:
            with self.subTest(model=name):
                url = reverse(f"admin:comics_{name}_add")
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["adminform"].form.errors, {"participant": [WRONG_OWNER]})
        # The plain select of the comics form says whose each participant is.
        self.assertContains(self.client.get(reverse("admin:comics_collection_add")), "Toy Shop (bob)")


@override_settings(STORAGES=TEST_STORAGES, MEDIA_ROOT=TEST_MEDIA_ROOT, LANGUAGE_CODE="en")
class DealerOwnerMigrationTests(TransactionTestCase):
    """0127-0129 on the test database. Migrating runs DDL, so this runs outside a transaction; the
    database is always left at the latest migration."""

    serialized_rollback = True
    before = [("comics", "0126_french_language_and_country")]
    after = [("comics", "0129_dealer_owner_required")]

    def migrate(self, targets: list[tuple[str, str]]) -> StateApps:
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return MigrationExecutor(connection).loader.project_state(targets).apps

    def tearDown(self) -> None:
        # A failed test may leave participants that would stop the migration again.
        User.objects.get_or_create(username=assign_migration.OWNER_USERNAME)
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_existing_dealers_go_to_deadspawnz_and_back(self) -> None:
        old = self.migrate(self.before)
        user_model = old.get_model("auth", "User")
        user_model.objects.create(username="first")
        owner = user_model.objects.create(username="DeadSpawnZ")
        for name in ["Toy Shop", "Comic Store"]:
            old.get_model("comics", "Dealer").objects.create(name=name)

        dealers = self.migrate(self.after).get_model("comics", "Dealer").objects
        owners = dict(dealers.values_list("name", "owner_id"))
        self.assertEqual(owners, {"Toy Shop": owner.pk, "Comic Store": owner.pk})

        old_dealers = self.migrate(self.before).get_model("comics", "Dealer").objects
        self.assertEqual(set(old_dealers.values_list("name", flat=True)), {"Toy Shop", "Comic Store"})
        with self.assertRaises(IntegrityError):
            old_dealers.create(name="Toy Shop")  # globally unique again

    def test_without_the_user_it_fails_and_can_be_run_again(self) -> None:
        old = self.migrate(self.before)
        user_model = old.get_model("auth", "User")
        user_model.objects.create(username="admin", is_superuser=True)
        old.get_model("comics", "Dealer").objects.create(name="Toy Shop")
        with self.assertRaisesMessage(RuntimeError, 'there is no user "DeadSpawnZ"'):
            self.migrate(self.after)

        owner = user_model.objects.create(username="DeadSpawnZ")
        dealer = self.migrate(self.after).get_model("comics", "Dealer").objects.get()
        self.assertEqual(dealer.owner_id, owner.pk)

    def test_without_dealers_the_user_is_not_needed(self) -> None:
        self.migrate(self.before)
        self.migrate(self.after)
        self.assertFalse(User.objects.filter(username=assign_migration.OWNER_USERNAME).exists())
        self.assertFalse(apps.get_model("comics", "Dealer").objects.exists())
