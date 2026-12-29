"""Markup of the MyComicShop lookup box (series ID, URL, search or saved page) on the two pages that
have it, the Gestión edition form and Gestión → Imports, and of the series dialog they open. The
endpoints are tested in their own modules; the scripts have no test setup."""

import re

from django.urls import reverse

from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_user

LABEL = "Series ID (TID), URL or search"
HELP = "For long series, a search such as “Spawn 265” is better than the TID: only its results are loaded."


class CatalogSearchUiTests(ComiTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.client.force_login(make_user(role=ADMINISTRATORS))

    def html(self, url_name: str) -> str:
        response = self.client.get(reverse(url_name))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def tag(self, html: str, element_id: str) -> str:
        """The opening tag of the only element with that id."""
        tags = re.findall(rf'<[^>]*\sid="{element_id}"[^>]*>', html)
        self.assertEqual(len(tags), 1, element_id)
        return tags[0]

    def assert_saved_page_input(self, html: str, element_id: str) -> None:
        tag = self.tag(html, element_id)
        self.assertIn('type="file"', tag)
        self.assertIn('accept=".html,.htm"', tag)
        self.assertNotIn(" name=", tag)  # never submitted with the form around it
        label = re.search(rf'<label[^>]*\sfor="{element_id}"[^>]*>(.*?)</label>', html, re.S)
        self.assertIsNotNone(label)
        self.assertIn("Use a saved page", label[1])

    def test_the_edition_form_takes_a_search_or_a_saved_page(self) -> None:
        html = self.html("manage_edition_new")
        self.assertIn(f'data-series-label="{LABEL}"', self.tag(html, "catalog-id"))
        self.assert_saved_page_input(html, "catalog-page")
        self.assertIn(HELP, html)
        # Hidden until a source loaded by series is chosen (catalog_import.js).
        for element_id in ("catalog-page-box", "catalog-series-help"):
            with self.subTest(element_id=element_id):
                self.assertIn(" hidden", self.tag(html, element_id))

    def test_the_imports_page_takes_a_search_or_a_saved_page(self) -> None:
        html = self.html("manage_import_batches")
        self.assertIn(f'placeholder="{LABEL}"', self.tag(html, "import-new-series"))
        self.assertIn('aria-describedby="import-new-help"', self.tag(html, "import-new-series"))
        self.assertIn(f'<label for="import-new-series">{LABEL}</label>', html)
        self.assert_saved_page_input(html, "import-new-page")
        self.assertIn(HELP, html)

    def test_the_dialog_says_what_to_do_when_the_site_blocks_comi(self) -> None:
        for url_name in ("manage_edition_new", "manage_import_batches"):
            with self.subTest(page=url_name):
                html = self.html(url_name)
                self.assertIn(" hidden", self.tag(html, "catalog-series-blocked"))
                link = self.tag(html, "catalog-series-blocked-link")
                self.assertIn('target="_blank"', link)
                self.assertIn('rel="noopener noreferrer"', link)
                self.assertNotIn("href=", link)  # set by the script, only to a page of the site
                self.assert_saved_page_input(html, "catalog-series-blocked-page")

    def test_the_scripts_are_included_in_the_order_they_need(self) -> None:
        shared = ["catalog_lookup.js", "catalog_link_dialog.js", "catalog_series_dialog.js"]
        for url_name, scripts in (
            ("manage_edition_new", [*shared, "catalog_import.js"]),
            ("manage_import_batches", shared),
        ):
            with self.subTest(page=url_name):
                included = re.findall(r'<script src="[^"]*/js/custom/(catalog_\w+\.js)', self.html(url_name))
                self.assertEqual(included, scripts)
