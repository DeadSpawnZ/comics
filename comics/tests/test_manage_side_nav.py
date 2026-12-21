"""The "Editions" submenu of the Gestión side nav: the editions and the import batches, a tool to
create editions in bulk."""

from __future__ import annotations

from django.urls import reverse

from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_edition, make_user
from .test_import_batches import make_batch


class ManageSideNavEditionsTests(ComiTestCase):
    def setUp(self) -> None:
        self.client.force_login(make_user(role=ADMINISTRATORS))

    def nav(self, url: str) -> str:
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        start = content.index('class="md-side-nav"')
        return content[start : content.index("</nav>", start)]

    def active_links(self, url: str) -> list[str]:
        chunks = self.nav(url).split('class="md-side-nav__link is-active"')[1:]
        return [chunk.split('href="', 1)[1].split('"', 1)[0] for chunk in chunks]

    def test_submenu_holds_editions_then_imports(self) -> None:
        nav = self.nav(reverse("manage_home"))
        group = nav.index('id="manage-nav-editions"')
        editions = nav.index(f'href="{reverse("manage_editions")}"')
        imports = nav.index(f'href="{reverse("manage_import_batches")}"')
        publishings = nav.index(f'href="{reverse("manage_publishings")}"')
        self.assertLess(group, editions)
        self.assertLess(editions, imports)
        self.assertLess(imports, publishings)
        self.assertIn('aria-labelledby="manage-nav-editions"', nav)
        self.assertNotIn("has-active", nav)

    def test_children_are_active_on_their_pages(self) -> None:
        edition = make_edition()
        batch = make_batch()
        editions, imports = reverse("manage_editions"), reverse("manage_import_batches")
        cases = {
            editions: editions,
            reverse("manage_edition_new"): editions,
            reverse("manage_edition_edit", args=[edition.pk]): editions,
            imports: imports,
            reverse("manage_import_batch", args=[batch.pk]): imports,
        }
        for url, active in cases.items():
            with self.subTest(url=url):
                self.assertEqual(self.active_links(url), [active])
                nav = self.nav(url)
                group = nav.index('id="manage-nav-editions"')
                self.assertIn("md-side-nav__group has-active", nav[:group])
                self.assertEqual(nav.count('aria-current="page"'), 1)
