"""The format of an edition and its publishing's series type (comics.models.series_types): the format
proposed for new editions, and the combinations refused wherever an edition or a publishing is saved."""

import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.urls import reverse

from comics.catalog_sources.batches import set_publishing
from comics.change_requests import approve, submit
from comics.history import versions_of
from comics.import_batch_values import set_defaults, set_row_overrides
from comics.models import Edition, ImportBatch, Publishing, Title
from comics.models.series_types import COLLECTED_SERIES_TYPES, DEFAULT_FORMATS, PERIODICAL_FORMATS
from comics.roles import ADMINISTRATORS
from comics.versions import apply_changes, revert_to_version

from .base import ComiTestCase
from .factories import make_edition, make_editorial, make_publishing, make_superuser, make_user
from .test_change_requests import edition_data
from .test_import_batch_creation import BatchCreationTestCase, proposal
from .test_import_batches import make_number

SeriesType = Publishing.SeriesTypeChoices
Format = Edition.FormatChoices

TPB_REFUSES_SINGLE = (
    "“Trade paperback” publishings cannot have “Single issue” editions: change the format or choose another publishing."
)


def form_data(publishing: Publishing, **changes: Any) -> dict[str, Any]:
    """The edition form (Gestión's and the admin's fields) as posted for a new edition."""
    data = {
        "publishing": publishing.pk,
        "number": "1",
        "variant": "A",
        "printing": "1st",
        "format": "single_issue",
        "rarity": "common",
        "release_date": "2000-01-01",
        "cover_price": "0",
    }
    data.update(changes)
    return data


class DefaultFormatTests(ComiTestCase):
    def test_every_series_type_has_its_format(self) -> None:
        expected = {
            "ongoing": "single_issue",
            "limited": "single_issue",
            "one_shot": "single_issue",
            "annual": "single_issue",
            "magazine": "magazine",
            "trade_paperback": "trade_paperback",
            "graphic_novel": "trade_paperback",
            "hardcover": "hardcover",
            "omnibus": "hardcover",
        }
        # A series type added without a format (or without a line here) fails.
        self.assertEqual({kind.value for kind in DEFAULT_FORMATS}, set(SeriesType.values))
        self.assertEqual({kind: Publishing(series_type=kind).default_format for kind in SeriesType.values}, expected)

    def test_no_type_proposes_a_format_it_refuses(self) -> None:
        for kind in COLLECTED_SERIES_TYPES:
            with self.subTest(kind=kind):
                self.assertNotIn(DEFAULT_FORMATS[kind], PERIODICAL_FORMATS)


class ProposedFormatTests(ComiTestCase):
    """What the Gestión edition page starts with and hands edition_form.js."""

    def setUp(self) -> None:
        self.client.force_login(make_user(role=ADMINISTRATORS))
        self.tpb = make_publishing(series_type=SeriesType.TRADE_PAPERBACK)

    def test_a_new_edition_from_a_publishing_starts_with_its_format(self) -> None:
        response = self.client.get(f"{reverse('manage_edition_new')}?publishing={self.tpb.pk}")
        self.assertEqual(response.context["form"]["format"].value(), "trade_paperback")
        self.assertContains(response, '<option value="trade_paperback" selected>', html=False)

    def test_an_unknown_publishing_keeps_the_default_format(self) -> None:
        response = self.client.get(f"{reverse('manage_edition_new')}?publishing=999999")
        self.assertEqual(response.context["form"]["format"].value(), "single_issue")

    def test_the_page_knows_each_publishing_format(self) -> None:
        omnibus = make_publishing(series_type=SeriesType.OMNIBUS)
        data = self.client.get(reverse("manage_edition_new")).context["form_data"]
        self.assertEqual(data["publishingFormats"], {self.tpb.pk: "trade_paperback", omnibus.pk: "hardcover"})
        self.assertTrue(data["fillFormat"])

    def test_a_saved_edition_keeps_its_format(self) -> None:
        edition = make_edition(publishing=self.tpb, format=Format.HARDCOVER)
        response = self.client.get(f"{reverse('manage_edition_edit', args=[edition.pk])}?publishing={self.tpb.pk}")
        self.assertEqual(response.context["form"]["format"].value(), "hardcover")
        self.assertFalse(response.context["form_data"]["fillFormat"])

    def test_a_form_sent_back_with_errors_keeps_its_format(self) -> None:
        url = f"{reverse('manage_edition_new')}?publishing={self.tpb.pk}"
        response = self.client.post(url, {"publishing": self.tpb.pk, "format": "digital"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"]["format"].value(), "digital")
        self.assertFalse(response.context["form_data"]["fillFormat"])

    def test_a_publishing_created_in_the_dialog_answers_its_format(self) -> None:
        data = {
            "title": Title.objects.create(name="Spawn").pk,
            "publishing_title": "Spawn Origins",
            "serie": "1st",
            "language": "en",
            "series_type": "omnibus",
            "date": "2010-01-01",
            "editorials": [make_editorial().pk],
        }
        url = reverse("manage_publishing_create_api")
        response = self.client.post(url, {f"new_publishing-{name}": value for name, value in data.items()})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["format"], "hardcover")


class RefusedFormatTests(ComiTestCase):
    def test_a_collected_publishing_only_accepts_collected_and_digital_formats(self) -> None:
        for kind in ("trade_paperback", "hardcover", "omnibus", "graphic_novel"):
            publishing = make_publishing(series_type=kind)
            for edition_format in Format.values:
                edition = Edition(
                    publishing=publishing,
                    number="1",
                    variant=edition_format,
                    format=edition_format,
                    release_date=datetime.date(2000, 1, 1),
                )
                with self.subTest(kind=kind, format=edition_format):
                    if edition_format in ("single_issue", "prestige", "ashcan", "magazine"):
                        for check in (edition.full_clean, edition.save):
                            with self.assertRaises(ValidationError) as caught:
                                check()
                            self.assertEqual(set(caught.exception.message_dict), {"format"})
                    else:
                        edition.full_clean()
                        edition.save()
            self.assertEqual(
                set(publishing.edition_set.values_list("format", flat=True)),
                {"trade_paperback", "hardcover", "digital"},
            )

    def test_a_periodical_publishing_accepts_every_format(self) -> None:
        for kind in Publishing.PERIODICAL_TYPES:
            publishing = make_publishing(series_type=kind)
            for edition_format in Format.values:
                with self.subTest(kind=kind, format=edition_format):
                    edition = make_edition(publishing=publishing, format=edition_format)
                    edition.full_clean(exclude=["issue"])

    def test_the_forms_show_it_on_the_format(self) -> None:
        tpb = make_publishing(series_type=SeriesType.TRADE_PAPERBACK)
        self.client.force_login(make_superuser())
        proposed = {**form_data(tpb), "reason": "It is missing."}
        inlines = {
            f"{prefix}-{name}": "0"
            for prefix in ("cover_artist_entries", "collected_entries")
            for name in ("TOTAL_FORMS", "INITIAL_FORMS")
        }
        posts = {
            reverse("manage_edition_new"): (form_data(tpb), lambda response: response.context["form"]),
            reverse("admin:comics_edition_add"): (
                {**form_data(tpb), **inlines},
                lambda response: response.context["adminform"].form,
            ),
            reverse("comics_request_new", args=["edicion"]): (proposed, lambda response: response.context["form"]),
        }
        for url, (data, form_of) in posts.items():
            with self.subTest(url=url):
                response = self.client.post(url, data)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(form_of(response).errors, {"format": [TPB_REFUSES_SINGLE]})
        self.assertFalse(Edition.objects.exists())

    def test_a_correction_proposed_by_a_collector_is_refused(self) -> None:
        edition = make_edition(publishing=make_publishing(series_type=SeriesType.TRADE_PAPERBACK))
        self.client.force_login(make_user())
        url = reverse("comics_edition_suggest", args=[edition.pk])
        response = self.client.post(url, edition_data(edition, format="single_issue"))
        self.assertEqual(response.context["form"].errors, {"format": [TPB_REFUSES_SINGLE]})

    def test_a_request_that_became_contradictory_is_not_applied(self) -> None:
        publishing = make_publishing()
        edition = make_edition(publishing=publishing, format=Format.TRADE_PAPERBACK)
        request = submit(
            author=make_user(),
            model=Edition,
            changes={"format": "single_issue"},
            label=edition.short_name,
            reason="The cover says otherwise.",
            target=edition,
        )
        publishing.series_type = SeriesType.TRADE_PAPERBACK
        publishing.save()
        with self.assertRaisesMessage(ValidationError, TPB_REFUSES_SINGLE):
            approve(request, user=make_user(role=ADMINISTRATORS))
        edition.refresh_from_db()
        self.assertEqual(edition.format, "trade_paperback")

    def test_moving_an_edition_to_a_collected_publishing_is_refused(self) -> None:
        # Only the publishing changes: save() still checks the format.
        edition = make_edition()
        tpb = make_publishing(series_type=SeriesType.TRADE_PAPERBACK)
        with self.assertRaisesMessage(ValidationError, TPB_REFUSES_SINGLE):
            apply_changes(edition, {"publishing": tpb}, user=None)
        self.assertNotEqual(Edition.objects.get(pk=edition.pk).publishing_id, tpb.pk)

    def test_a_version_with_a_refused_format_is_not_restored(self) -> None:
        publishing = make_publishing()
        edition = make_edition(publishing=publishing)
        single = versions_of(Edition, edition.pk).first()
        edition.format = Format.TRADE_PAPERBACK
        edition.save()
        publishing.series_type = SeriesType.TRADE_PAPERBACK
        publishing.save()
        self.client.force_login(make_user(role=ADMINISTRATORS))
        with self.assertRaisesMessage(ValidationError, TPB_REFUSES_SINGLE):
            revert_to_version(single, user=None)
        url = reverse("manage_edition_revert", args=[edition.pk, single.history_id])
        self.assertContains(self.client.post(url, {"reason": "Back"}, follow=True), "This version cannot be restored")
        self.assertEqual(Edition.objects.get(pk=edition.pk).format, "trade_paperback")


class SeriesTypeChangeTests(ComiTestCase):
    """The rule from the publishing's side: its editions limit the types it can take."""

    def setUp(self) -> None:
        self.publishing = make_publishing(publishing_title="Spawn", year=1992, editorials=[make_editorial()])
        self.client.force_login(make_superuser())

    def change_type(self, url_name: str, series_type: str) -> Any:
        data = {
            "title": Title.objects.get_or_create(name="Spawn")[0].pk,
            "publishing_title": "Spawn",
            "serie": self.publishing.serie,
            "language": "en",
            "series_type": series_type,
            "date": "1992-05-01",
            "year": "1992",
            "editorials": [editorial.pk for editorial in self.publishing.editorials.all()],
        }
        return self.client.post(reverse(url_name, args=[self.publishing.pk]), data)

    def test_a_collected_type_is_refused_while_an_edition_cannot_have_it(self) -> None:
        make_edition(publishing=self.publishing, format=Format.TRADE_PAPERBACK)
        make_edition(publishing=self.publishing)
        one = (
            "1 edition of this publishing has a format “Trade paperback” publishings cannot have: change its "
            "format first."
        )
        response = self.change_type("manage_publishing_edit", "trade_paperback")
        self.assertEqual(response.context["form"].errors, {"series_type": [one]})

        make_edition(publishing=self.publishing, format=Format.PRESTIGE)
        response = self.change_type("admin:comics_publishing_change", "trade_paperback")
        errors = response.context["adminform"].form.errors
        self.assertEqual(set(errors), {"series_type"})
        self.assertIn("2 editions of this publishing have a format", errors["series_type"][0])

        self.publishing.series_type = SeriesType.OMNIBUS
        with self.assertRaisesMessage(ValidationError, "2 editions of this publishing have a format"):
            self.publishing.save()
        self.publishing.refresh_from_db()
        self.assertEqual(self.publishing.series_type, "ongoing")

    def test_a_collected_type_is_accepted_with_collected_editions(self) -> None:
        for edition_format in (Format.TRADE_PAPERBACK, Format.HARDCOVER, Format.DIGITAL):
            make_edition(publishing=self.publishing, format=edition_format)
        self.assertEqual(self.change_type("manage_publishing_edit", "trade_paperback").status_code, 302)
        self.publishing.refresh_from_db()
        self.assertEqual(self.publishing.series_type, "trade_paperback")

    def test_another_periodical_type_is_accepted_with_any_edition(self) -> None:
        make_edition(publishing=self.publishing)
        self.assertEqual(self.change_type("manage_publishing_edit", "limited").status_code, 302)


class BatchFormatTests(BatchCreationTestCase):
    """The format of an import row: its own, the batch's, the catalogue's, then its publishing's."""

    def setUp(self) -> None:
        super().setUp()
        self.tpb = make_publishing(series_type=SeriesType.TRADE_PAPERBACK)
        self.group = make_number(self.batch)
        silent = {key: value for key, value in proposal("A").items() if key != "format"}
        self.silent = self.row(self.group, 101, 0, "A", proposal=silent)
        ImportBatch.objects.filter(pk=self.batch.pk).update(publishing=self.tpb)
        self.batch.refresh_from_db()

    def page_format(self) -> tuple[str, str]:
        """The (value, note) the batch page shows as the format of its only row."""
        self.client.force_login(make_user(role=ADMINISTRATORS))
        page = self.client.get(reverse("manage_import_batch", args=[self.batch.pk]))
        [row] = page.context["numbers"][0].row_list
        return next((item.value, item.note) for item in row.summary if item.label == "Format")

    def test_a_silent_row_shows_and_gets_the_format_of_the_publishing(self) -> None:
        self.assertEqual(self.page_format(), ("TPB - Trade Paperback", "preselected"))
        [created] = self.create().created
        self.assertEqual(created.edition.format, "trade_paperback")

    def test_the_format_follows_the_publishing_chosen_for_the_batch(self) -> None:
        set_publishing(self.batch, make_publishing(series_type=SeriesType.OMNIBUS))
        self.assertEqual(self.page_format(), ("HC - Hardcover", "preselected"))
        ImportBatch.objects.filter(pk=self.batch.pk).update(publishing=None)
        self.assertEqual(self.page_format(), ("Single issue", "preselected"))

    def test_the_batch_format_wins_over_the_publishing_and_the_row_over_both(self) -> None:
        set_defaults(self.batch, {"format": "hardcover"})
        self.assertEqual(self.page_format(), ("HC - Hardcover", ""))
        set_row_overrides(self.batch, self.silent, {"format": "digital"})
        self.assertEqual(self.page_format(), ("Digital", ""))
        [created] = self.create().created
        self.assertEqual(created.edition.format, "digital")

    def test_a_catalogue_format_the_publishing_refuses_fails_the_row(self) -> None:
        self.silent.proposal = proposal("A")  # the catalogue says "single issue"
        self.silent.save()
        self.assertEqual(self.page_format(), ("Single issue", ""))
        [failed] = self.create().failed
        self.assertEqual(failed.errors, {"format": [TPB_REFUSES_SINGLE]})
        set_row_overrides(self.batch, self.silent, {"format": "trade_paperback"})
        [created] = self.create().created
        self.assertEqual(created.edition.format, "trade_paperback")
