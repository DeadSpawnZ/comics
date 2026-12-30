"""Gestión of the reading arcs: what a save the database refuses does. A name another request saved
after the form checked it is the form's error, as for the other Gestión CRUDs (manage_crud.save_logged),
and leaves nothing behind: no arc, history entry, issue list or owners' evaluation. Any other refusal is
raised. The rest of the arc pages is pinned by test_regression_manage_arcs."""

import json
from unittest import mock

from django.contrib.admin.models import LogEntry
from django.db import IntegrityError
from django.urls import reverse, reverse_lazy

from comics.forms import ReadingArcForm
from comics.models import ReadingArc, ReadingArcEntry

from .factories import make_collection, make_edition, make_user
from .manage_regression import RegressionCase
from .test_achievements import held
from .test_regression_manage_arcs import make_arc

DUPLICATE = "A reading arc with that name already exists."


class ArcSaveRefusedTests(RegressionCase):
    """An arc "Origins" with one issue, and a reader who owns an edition of another issue: saving an
    arc with that issue would complete chronicler for the reader after the commit."""

    new_url = reverse_lazy("manage_arc_new")

    def setUp(self) -> None:
        # Fixtures inside committed(): a pending evaluation would absorb the one under test.
        with self.committed():
            super().setUp()
            self.reader = make_user()
            owned = make_edition()
            make_collection(collector=self.reader, edition=owned)
            self.owned = owned.issue
            self.first = make_edition().issue
            self.arc = make_arc(name="Origins", issues=[self.first])
        self.edit_url = reverse("manage_arc_edit", args=[self.arc.pk])

    def data(self) -> dict[str, str]:
        """A valid post that names the arc "Taken" and reads the reader's issue."""
        return {"name": "Taken", "notes": "", "issues": json.dumps([self.owned.pk])}

    def assert_nothing_saved(self) -> None:
        """The stored arc keeps its name and issue, and nothing else was written, logged or awarded."""
        self.arc.refresh_from_db()
        self.assertEqual(self.arc.name, "Origins")
        entries = ReadingArcEntry.objects.values_list("arc_id", "issue_id")
        self.assertEqual(list(entries), [(self.arc.pk, self.first.pk)])
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(held(self.reader, "chronicler"), 0)

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the arc just before the save.
        real_save = ReadingArcForm.save

        def racing_save(form: ReadingArcForm, *args: object, **kwargs: object) -> ReadingArc:
            ReadingArc.objects.create(name="Taken")
            return real_save(form, *args, **kwargs)

        for url, header in [(self.new_url, "New"), (self.edit_url, "Origins")]:
            with self.subTest(url=url):
                with mock.patch.object(ReadingArcForm, "save", racing_save), self.committed() as callbacks:
                    response = self.client.post(url, self.data())
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, "manage/arc_form.html")
                self.assertEqual(response.context["form"].errors, {"name": [DUPLICATE]})
                self.assertContains(response, DUPLICATE)
                self.assertEqual(self.messages(response), [])
                # The header shows the stored arc, and the submitted issues are offered again.
                self.assertContains(response, f'<span class="is-current">{header}</span>', html=True)
                offered = [(item["id"], item["label"]) for item in response.context["form_data"]["issues"]]
                self.assertEqual(offered, [(self.owned.pk, str(self.owned))])
                # The refusal rolled back the issues and the owners' evaluation with the save.
                self.assertEqual(callbacks, [])
                # The other request's row is rolled back with the refused save in this test.
                self.assertEqual(list(ReadingArc.objects.values_list("name", flat=True)), ["Origins"])
                self.assert_nothing_saved()

    def test_a_refusal_that_is_not_a_duplicate_is_raised(self) -> None:
        # E.g. a foreign key the database refuses: it must not be reported as a repeated name. Both
        # engines' refusals, as Django raises them (the driver's arguments).
        refusals = [
            IntegrityError(1452, "Cannot add or update a child row: a foreign key constraint fails"),
            IntegrityError("FOREIGN KEY constraint failed"),
        ]
        for url in [self.new_url, self.edit_url]:
            for refusal in refusals:
                with (
                    self.subTest(url=url, refusal=refusal),
                    mock.patch.object(ReadingArcForm, "save", side_effect=refusal),
                    self.committed(),
                    self.assertRaises(IntegrityError),
                ):
                    self.client.post(url, self.data())
        self.assertEqual(ReadingArc.objects.count(), 1)
        self.assert_nothing_saved()
