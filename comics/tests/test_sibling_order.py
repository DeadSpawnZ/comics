"""The other editions of an issue are listed by the name of their cover, not by release date, wherever
they are shown: the Gestión edition form, the edition page and the collection."""

from datetime import date

from django.urls import reverse

from comics.models import Edition
from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_collection, make_edition, make_publishing, make_user


class SiblingOrderTests(ComiTestCase):
    def setUp(self) -> None:
        self.user = make_user(role=ADMINISTRATORS)
        self.client.force_login(self.user)
        self.publishing = make_publishing()
        # Added and released in an order that is not the alphabetical one.
        self.current = self.edition("J", day=1)
        self.edition("B", day=1)
        self.edition("A", day=8, printing=Edition.PrintingChoices.SECOND)
        self.edition("D", day=1)
        self.edition("A", day=8)
        self.edition("C", day=8)
        self.edition("B", day=9, retailer_exclusive="Midtown")
        self.edition("A", day=10, retailer_exclusive="Midtown")
        self.edition("Z", day=2, retailer_exclusive="Frankie's")

    def edition(self, variant: str, day: int, **values: str) -> Edition:
        return make_edition(
            publishing=self.publishing, number="1", variant=variant, release_date=date(2009, 11, day), **values
        )

    def assert_order(self, groups: list) -> None:
        covers = {kind: [(e.variant_label, e.printing) for e in editions] for kind, _label, editions in groups}
        self.assertEqual(
            covers,
            {
                "regular": [("A", "1st"), ("A", "2nd"), ("B", "1st"), ("C", "1st"), ("D", "1st")],
                "retailer_exclusive": [("Frankie's Z", "1st"), ("Midtown A", "1st"), ("Midtown B", "1st")],
            },
        )

    def test_edition_pages(self) -> None:
        for url_name in ["manage_edition_edit", "comics_edition_detail"]:
            with self.subTest(url_name=url_name):
                response = self.client.get(reverse(url_name, args=[self.current.pk]))
                self.assert_order(response.context["sibling_groups"])

    def test_collection(self) -> None:
        make_collection(collector=self.user, edition=self.current)
        response = self.client.get(reverse("comics"), {"letter": ""})
        [piece] = response.context["page_obj"]
        self.assert_order(piece.sibling_groups)
