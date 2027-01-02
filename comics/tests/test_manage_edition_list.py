"""The search field of the Gestión edition list suggests the titles of the publishings with editions."""

from django.urls import reverse

from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_edition, make_publishing, make_user


class TitleSuggestionsTests(ComiTestCase):
    def setUp(self) -> None:
        self.client.force_login(make_user(role=ADMINISTRATORS))

    def test_suggests_each_title_with_editions_once_and_sorted(self) -> None:
        spawn = make_publishing(publishing_title="Spawn", year=1992)
        make_edition(publishing=spawn)
        make_edition(publishing=spawn)
        make_edition(publishing=make_publishing(publishing_title="Spawn", year=2020))
        make_edition(publishing=make_publishing(publishing_title="Batman & Robin"))
        make_publishing(publishing_title="Without editions")

        response = self.client.get(reverse("manage_editions"))

        self.assertEqual(list(response.context["title_options"]), ["Batman & Robin", "Spawn"])
        self.assertContains(response, 'list="title-options"')
        self.assertContains(
            response,
            '<datalist id="title-options"><option value="Batman &amp; Robin"><option value="Spawn"></datalist>',
        )

    def test_a_search_keeps_every_suggestion_and_finds_the_suggested_title(self) -> None:
        spawn = make_edition(publishing=make_publishing(publishing_title="Spawn"))
        make_edition(publishing=make_publishing(publishing_title="Batman"))

        response = self.client.get(reverse("manage_editions"), {"q": "Spawn"})

        self.assertEqual([edition.pk for edition in response.context["page_obj"]], [spawn.pk])
        self.assertEqual(list(response.context["title_options"]), ["Batman", "Spawn"])
