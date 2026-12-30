"""The main edition of an issue (comics.models.main_editions): the automatic rule, the manual choice
(Issue.main_edition) and what clears it, the covers shown, and the Gestión and admin forms."""

import datetime
from typing import Any

from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.urls import reverse

from comics.forms import IssueSectionForm
from comics.forms.change_requests import IssueProposalForm
from comics.history import CREATED, DELETED, versions_of
from comics.models import Edition, Issue, ReadingArc, editions_in_main_order, issue_covers, issue_previews
from comics.roles import ADMINISTRATORS
from comics.versions import apply_changes, revert_to_version, version_entries

from .base import ComiTestCase
from .factories import make_edition, make_publishing, make_superuser, make_user
from .test_versions import gestion_data


def set_thumbnail(edition: Edition, name: str) -> str:
    """Give `edition` a thumbnail and return its URL."""
    Edition.objects.filter(pk=edition.pk).update(thumbnail=f"images/thumbnails/{name}")
    return f"/media/images/thumbnails/{name}"


def main_edition_of(issue: Issue) -> Edition | None:
    """The main edition of `issue` as saved in the database (None without editions)."""
    editions = editions_in_main_order([issue.pk]).get(issue.pk)
    return editions[0] if editions else None


class MainEditionCase(ComiTestCase):
    """An issue (number 1 of `publishing`) to which each test adds editions."""

    def setUp(self) -> None:
        self.publishing = make_publishing(publishing_title="Spawn")

    def add(self, variant: str = "A", **fields: Any) -> Edition:
        """An edition of the issue (in its publishing unless another one is given)."""
        fields.setdefault("publishing", self.publishing)
        return make_edition(number="1", variant=variant, **fields)

    def add_foreign(self, variant: str = "A", **fields: Any) -> Edition:
        """An edition of the issue in another publishing (the issue must already exist)."""
        return self.add(variant, publishing=make_publishing(), issue=self.issue, **fields)

    @property
    def issue(self) -> Issue:
        """The issue as it is in the database, created if needed."""
        return Issue.objects.get_or_create(publishing=self.publishing, number="1")[0]

    def choose(self, edition: Edition | None) -> None:
        issue = self.issue
        issue.main_edition = edition
        issue.save()


class AutomaticRuleTests(MainEditionCase):
    def assert_main(self, edition: Edition) -> None:
        self.assertEqual(main_edition_of(self.issue), edition)

    def test_an_issue_without_editions_has_none(self) -> None:
        self.assertIsNone(main_edition_of(self.issue))
        self.assertEqual(issue_covers([self.issue.pk]), {})

    def test_the_a_cover_wins_over_a_variant_added_first(self) -> None:
        self.add("B")
        self.assert_main(self.add("A"))

    def test_other_a_covers_do_not_win_over_the_plain_one(self) -> None:
        self.add_foreign("A")
        self.add("A", ratio="1:25", printing="3rd")
        self.add("A", retailer_exclusive="Unknown Comics")
        self.add("A", event_exclusive="SDCC 2025")
        self.add("A", printing="2nd")
        self.assert_main(self.add("A"))

    def test_an_incentive_a_cover_is_not_plain(self) -> None:
        self.add("A", ratio="1:25")
        self.assert_main(self.add("B"))

    def test_without_a_plain_a_another_regular_first_printing_of_its_publishing(self) -> None:
        self.add("A", printing="2nd")
        self.add_foreign("A")
        self.add("C", ratio="1:10")
        own = self.add("D")
        self.add("B")  # the same step: the first one added wins
        self.assert_main(own)

    def test_a_regular_first_printing_of_another_publishing_before_the_rest(self) -> None:
        self.add("A", printing="2nd")
        self.add("B", retailer_exclusive="Unknown Comics")
        foreign = self.add_foreign("B")
        self.add_foreign("A")
        self.assert_main(foreign)

    def test_otherwise_the_first_one_added(self) -> None:
        first = self.add("B", printing="2nd")
        self.add("A", ratio="1:25")
        self.add("A", printing="2nd")
        self.assert_main(first)

    def test_the_release_date_does_not_count(self) -> None:
        main = self.add("A", release_date="2020-01-01")
        self.add("B", release_date="1990-01-01")
        self.assert_main(main)


class ManualChoiceTests(MainEditionCase):
    def setUp(self) -> None:
        super().setUp()
        self.plain = self.add("A")
        self.chosen = self.add("B", printing="2nd")
        self.choose(self.chosen)

    def assert_cleared(self) -> None:
        """The issue is back to automatic, and its latest version says so."""
        self.assertIsNone(self.issue.main_edition_id)
        self.assertEqual(main_edition_of(self.issue), self.plain)
        self.assertIsNone(versions_of(Issue, self.issue.pk).first().main_edition_id)

    def test_it_wins_until_it_is_removed(self) -> None:
        self.assertEqual(main_edition_of(self.issue), self.chosen)
        self.choose(None)
        self.assertEqual(main_edition_of(self.issue), self.plain)

    def test_it_is_ignored_when_the_edition_is_not_of_the_issue(self) -> None:
        # A stale choice, as only a direct update could leave it.
        Edition.objects.filter(pk=self.chosen.pk).update(issue=make_edition().issue)
        self.assertEqual(self.issue.main_edition_id, self.chosen.pk)
        self.assertEqual(main_edition_of(self.issue), self.plain)

    def test_cleared_when_the_edition_moves_to_another_number(self) -> None:
        self.chosen.number = "2"
        self.chosen.save()
        self.assert_cleared()
        self.assertEqual(main_edition_of(Issue.objects.get(number="2")), self.chosen)

    def test_cleared_when_the_edition_becomes_a_compilation(self) -> None:
        self.chosen.collected_entries.create(issue=make_edition().issue, order=1)
        self.chosen.sync_compilation_state()
        self.assert_cleared()

    def test_cleared_when_the_edition_is_deleted(self) -> None:
        versions = versions_of(Issue, self.issue.pk).count()
        manager = make_user()
        self.chosen._history_user = manager
        self.chosen.delete()
        self.assert_cleared()
        self.assertEqual(versions_of(Issue, self.issue.pk).count(), versions + 1)
        self.assertEqual(versions_of(Issue, self.issue.pk).first().history_user, manager)

    def test_kept_when_another_edition_leaves_or_is_deleted(self) -> None:
        versions = versions_of(Issue, self.issue.pk).count()
        other = self.add("C")
        other.number = "2"
        other.save()
        self.plain.delete()
        self.assertEqual(self.issue.main_edition, self.chosen)
        self.assertEqual(versions_of(Issue, self.issue.pk).count(), versions)

    def test_an_issue_left_without_editions_is_only_deleted(self) -> None:
        self.plain.delete()
        issue_id = self.issue.pk
        self.chosen.number = "2"
        self.chosen.save()
        self.assertFalse(Issue.objects.filter(pk=issue_id).exists())
        types = list(versions_of(Issue, issue_id).values_list("history_type", flat=True))
        self.assertEqual((types[0], types[-1], types.count(DELETED)), (DELETED, CREATED, 1))
        self.assertEqual(versions_of(Issue, issue_id)[1].main_edition_id, self.chosen.pk)

    def test_the_model_refuses_an_edition_of_another_issue(self) -> None:
        issue = self.issue
        issue.main_edition = make_edition()
        with self.assertRaises(ValidationError) as caught:
            issue.full_clean()
        self.assertEqual(list(caught.exception.message_dict), ["main_edition"])
        with self.assertRaises(ValidationError):
            apply_changes(self.issue, {"main_edition": make_edition()}, user=None)
        with self.assertRaises(ValidationError):
            Issue(publishing=self.publishing, number="5", main_edition=self.chosen).full_clean()
        self.assertEqual(self.issue.main_edition, self.chosen)
        self.issue.full_clean()

    def test_a_stale_choice_does_not_block_other_changes(self) -> None:
        Edition.objects.filter(pk=self.chosen.pk).update(issue=make_edition().issue)
        apply_changes(self.issue, {"synopsis": "New"}, user=None)
        data = {"synopsis": "Newer", "creators": [], "metron_id": "", "comicvine_id": "", "gcd_id": "", "reason": "x"}
        form = IssueProposalForm(data, instance=self.issue)
        self.assertNotIn("main_edition", form.fields)
        self.assertTrue(form.is_valid(), form.errors)


class VersionTests(MainEditionCase):
    def setUp(self) -> None:
        super().setUp()
        self.add("A")
        self.chosen = self.add("B")
        self.choose(self.chosen)
        self.with_choice = versions_of(Issue, self.issue.pk).first()

    def test_the_history_names_the_edition(self) -> None:
        change = version_entries(Issue, self.issue.pk)[0].changes[0]
        self.assertEqual((str(change.label), change.old, change.new), ("Main edition", "—", "Spawn #1 B"))

    def test_reverting_restores_the_choice(self) -> None:
        self.choose(None)
        revert_to_version(self.with_choice, user=None)
        self.assertEqual(self.issue.main_edition, self.chosen)

    def test_reverting_after_the_edition_was_deleted_is_automatic(self) -> None:
        self.chosen.delete()
        self.assertIsNone(revert_to_version(self.with_choice, user=None).main_edition_id)
        self.assertIsNone(self.issue.main_edition_id)

    def test_reverting_after_the_edition_moved_is_automatic(self) -> None:
        self.chosen.number = "2"
        self.chosen.save()
        revert_to_version(self.with_choice, user=None)
        self.assertIsNone(self.issue.main_edition_id)


class CoverTests(MainEditionCase):
    def test_the_next_edition_in_order_with_a_thumbnail(self) -> None:
        reprint = self.add("A", printing="2nd")
        variant, main = self.add("B"), self.add("A")
        self.assertEqual(issue_covers([self.issue.pk]), {})
        for edition, name in ((reprint, "reprint.jpg"), (variant, "b.jpg"), (main, "a.jpg")):
            url = set_thumbnail(edition, name)
            self.assertEqual(issue_covers([self.issue.pk]), {self.issue.pk: url})
        self.choose(reprint)
        self.assertEqual(issue_covers([self.issue.pk]), {self.issue.pk: "/media/images/thumbnails/reprint.jpg"})

    def test_an_empty_thumbnail_does_not_count(self) -> None:
        Edition.objects.filter(pk=self.add("A").pk).update(thumbnail="")
        url = set_thumbnail(self.add("B"), "b.jpg")
        self.assertEqual(issue_covers([self.issue.pk]), {self.issue.pk: url})

    def test_one_query_for_any_number_of_issues(self) -> None:
        issues = []
        for index in range(5):
            edition = make_edition(number="1", variant="B")
            set_thumbnail(make_edition(publishing=edition.publishing, number="1"), f"{index}.jpg")
            issues.append(edition.issue)
        with self.assertNumQueries(1):
            covers = issue_covers(issue.pk for issue in issues)
        expected = {issue.pk: f"/media/images/thumbnails/{index}.jpg" for index, issue in enumerate(issues)}
        self.assertEqual(covers, expected)

    def test_previews_take_the_date_from_the_main_edition(self) -> None:
        url = set_thumbnail(self.add("B", release_date="1996-11-01"), "b.jpg")
        self.add("A", release_date="1996-12-01")  # the main one, without a thumbnail
        bare = make_edition(release_date="2001-05-01").issue
        issue = self.issue
        with self.assertNumQueries(1):
            previews = issue_previews([issue.pk, bare.pk, 0])
        self.assertEqual(set(previews), {issue.pk, bare.pk})
        shown = previews[issue.pk]
        self.assertEqual((shown.cover_url, shown.release_date), (url, datetime.date(1996, 12, 1)))
        self.assertIsNone(previews[bare.pk].cover_url)

    def test_reading_arcs_show_the_main_edition(self) -> None:
        older = self.add("B", release_date="1990-01-01")
        set_thumbnail(older, "b.jpg")
        url = set_thumbnail(self.add("A", release_date="2000-01-01"), "a.jpg")
        bare = make_edition().issue
        arc = ReadingArc.objects.create(name="Origins")
        arc.set_issues([self.issue.pk, bare.pk])
        with self.assertNumQueries(2):  # the entries, their editions
            self.assertEqual([entry.cover_url for entry in arc.entries_with_covers()], [url, None])
        self.choose(older)
        self.assertEqual(arc.entries_with_covers()[0].cover_url, "/media/images/thumbnails/b.jpg")


class EditionFormTests(MainEditionCase):
    """The select in the "Issue data" section of the Gestión edition form."""

    SELECT = 'name="issue_data-main_edition"'

    def setUp(self) -> None:
        super().setUp()
        self.client.force_login(make_user(role=ADMINISTRATORS))
        self.variant = self.add("B")
        self.plain = self.add("A")

    def url(self, edition: Edition) -> str:
        return reverse("manage_edition_edit", args=[edition.pk])

    def save(self, edition: Edition, main: Edition | str | None, **changes: Any) -> HttpResponse:
        """Post the page of `edition`, opened on its current issue, choosing `main` (None: automatic)."""
        data = gestion_data(edition, **{"issue_data-shown": edition.issue_id})
        data["issue_data-main_edition"] = getattr(main, "pk", main) or ""
        data.update(changes)
        return self.client.post(self.url(edition), data)

    def test_offers_automatic_first_and_the_editions(self) -> None:
        response = self.client.get(self.url(self.variant))
        self.assertContains(response, self.SELECT)
        choices = response.context["issue_form"].fields["main_edition"].widget.choices
        self.assertEqual(
            [(value, str(label)) for value, label in choices],
            [
                ("", "Automatic (Spawn #1 A · 1st · English)"),
                (self.plain.pk, "Spawn #1 A · 1st · English"),
                (self.variant.pk, "Spawn #1 B · 1st · English"),
            ],
        )

    def test_automatic_names_what_the_rule_picks_and_the_choice_is_selected(self) -> None:
        self.choose(self.variant)
        response = self.client.get(self.url(self.plain))
        self.assertContains(response, "Automatic (Spawn #1 A · 1st · English)")
        self.assertContains(
            response, f'<option value="{self.variant.pk}" selected>Spawn #1 B · 1st · English</option>', html=True
        )

    def test_hidden_with_a_single_edition_and_on_a_new_one(self) -> None:
        self.assertNotContains(self.client.get(self.url(make_edition())), self.SELECT)
        self.assertNotContains(self.client.get(reverse("manage_edition_new")), self.SELECT)

    def test_saves_the_choice_and_back_to_automatic(self) -> None:
        self.assertEqual(self.save(self.plain, self.variant).status_code, 302)
        self.assertEqual(self.issue.main_edition, self.variant)
        self.assertEqual(self.save(self.plain, None).status_code, 302)
        self.assertIsNone(self.issue.main_edition_id)

    def test_a_page_that_did_not_show_it_changes_nothing(self) -> None:
        self.choose(self.variant)
        data = gestion_data(self.plain, **{"issue_data-shown": self.issue.pk, "issue_data-synopsis": "New"})
        self.assertEqual(self.client.post(self.url(self.plain), data).status_code, 302)
        self.assertEqual((self.issue.synopsis, self.issue.main_edition), ("New", self.variant))

    def test_refuses_an_edition_of_another_issue(self) -> None:
        response = self.save(self.plain, make_edition())
        self.assertEqual(response.status_code, 200)
        self.assertIn("main_edition", response.context["issue_form"].errors)
        self.assertIsNone(self.issue.main_edition_id)

    def test_moving_the_edition_refuses_a_choice_left_behind(self) -> None:
        target = make_edition(number="7").issue
        response = self.save(self.plain, self.variant, issue=target.pk, notes="moved")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"this edition is saved on {target}.")
        target.refresh_from_db()
        self.plain.refresh_from_db()
        self.assertIsNone(target.main_edition_id)
        self.assertEqual((self.plain.issue, self.plain.notes), (self.issue, ""))  # nothing was saved

    def test_moving_the_edition_chosen_in_the_same_post(self) -> None:
        old_issue, target = self.issue, make_edition(number="7").issue
        self.assertEqual(self.save(self.plain, self.plain, issue=target.pk).status_code, 302)
        target.refresh_from_db()
        self.assertEqual(target.main_edition, self.plain)  # it belongs to the issue it was saved on
        old_issue.refresh_from_db()
        self.assertIsNone(old_issue.main_edition_id)

    def test_moving_the_chosen_edition_clears_it_on_the_issue_it_leaves(self) -> None:
        self.choose(self.variant)
        issue_id, target = self.issue.pk, make_edition(number="7").issue
        self.assertEqual(self.save(self.variant, self.variant, issue=target.pk).status_code, 302)
        self.assertIsNone(Issue.objects.get(pk=issue_id).main_edition_id)
        target.refresh_from_db()
        self.assertIsNone(target.main_edition_id)  # an unchanged value is not copied
        self.assertIsNone(versions_of(Issue, issue_id).first().main_edition_id)

    def test_back_to_automatic_does_not_clear_the_choice_of_another_issue(self) -> None:
        self.choose(self.variant)
        other = make_edition(number="7")
        target = other.issue
        Issue.objects.filter(pk=target.pk).update(main_edition=other)
        self.assertEqual(self.save(self.plain, None, issue=target.pk).status_code, 302)
        target.refresh_from_db()
        self.assertEqual(target.main_edition, other)

    def test_turning_the_chosen_edition_into_a_compilation(self) -> None:
        self.choose(self.variant)
        collected = make_edition().issue
        response = self.save(self.variant, self.variant, content="compilation", collected=f"[{collected.pk}]")
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(self.issue.main_edition_id)
        self.assertIsNone(versions_of(Issue, self.issue.pk).first().main_edition_id)

    def test_deleting_it_in_gestion_records_one_version_by_the_user(self) -> None:
        manager = make_user(role=ADMINISTRATORS)
        self.client.force_login(manager)
        self.choose(self.variant)
        versions = versions_of(Issue, self.issue.pk).count()
        self.client.post(reverse("manage_edition_delete", args=[self.variant.pk]))
        self.assertFalse(Edition.objects.filter(pk=self.variant.pk).exists())
        latest = versions_of(Issue, self.issue.pk).first()
        self.assertEqual((latest.main_edition_id, latest.history_user), (None, manager))
        self.assertEqual(versions_of(Issue, self.issue.pk).count(), versions + 1)

    def test_the_form_without_an_issue_has_no_field(self) -> None:
        self.assertNotIn("main_edition", IssueSectionForm({"synopsis": "x"}, instance=Issue(), prefix=None).fields)


class AdminTests(MainEditionCase):
    def setUp(self) -> None:
        super().setUp()
        self.client.force_login(make_superuser())
        self.plain, self.variant = self.add("A"), self.add("B")
        self.url = reverse("admin:comics_issue_change", args=[self.issue.pk])

    def post(self, main: Edition) -> HttpResponse:
        data = {"publishing": self.publishing.pk, "number": "1", "synopsis": "", "main_edition": main.pk}
        for prefix, total in (("creator_entries", 0), ("editions", 0)):
            data.update({f"{prefix}-TOTAL_FORMS": total, f"{prefix}-INITIAL_FORMS": total})
        return self.client.post(self.url, data)

    def test_the_page_does_not_list_every_edition(self) -> None:
        self.choose(self.variant)
        response = self.client.get(self.url)
        self.assertContains(response, f'<option value="{self.variant.pk}" selected>')
        self.assertNotContains(response, f'<option value="{self.plain.pk}"')

    def test_saves_an_edition_of_the_issue_only(self) -> None:
        response = self.post(make_edition())
        self.assertContains(response, "The main edition must be one of the editions of this issue.")
        self.assertIsNone(self.issue.main_edition_id)
        self.assertEqual(self.post(self.variant).status_code, 302)
        self.assertEqual(self.issue.main_edition, self.variant)
