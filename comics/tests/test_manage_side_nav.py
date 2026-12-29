"""The submenus of the Gestión side nav: "Editions" (the editions and the import batches, a tool to
create editions in bulk) and "Publishings" (the publishings, their titles and their editorials); and
the "Artists" item that follows them."""

from __future__ import annotations

from django.urls import reverse

from comics.models import Artist
from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_dealer, make_edition, make_editorial, make_publishing, make_title, make_user
from .test_import_batches import make_batch


class ManageSideNavTestCase(ComiTestCase):
    """An administrator signed in, and helpers that read the side nav of a Gestión page."""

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

    def assert_only_active_group(self, nav: str, group_id: str) -> None:
        """The submenu titled `group_id` is the only one marked as holding the current page."""
        self.assertEqual(nav.count("has-active"), 1)
        opening = nav[: nav.index(f'id="{group_id}"')].rsplit('<li class="md-side-nav__group', 1)[1]
        self.assertTrue(opening.startswith(" has-active"), opening)


class ManageSideNavEditionsTests(ManageSideNavTestCase):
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


class ManageSideNavPublishingsTests(ManageSideNavTestCase):
    def test_submenu_holds_publishings_then_titles_then_editorials(self) -> None:
        nav = self.nav(reverse("manage_home"))
        imports = nav.index(f'href="{reverse("manage_import_batches")}"')
        group = nav.index('id="manage-nav-publishings"')
        publishings = nav.index(f'href="{reverse("manage_publishings")}"')
        titles = nav.index(f'href="{reverse("manage_titles")}"')
        editorials = nav.index(f'href="{reverse("manage_editorials")}"')
        arcs = nav.index(f'href="{reverse("manage_arcs")}"')
        self.assertLess(imports, group)
        self.assertLess(group, publishings)
        self.assertLess(publishings, titles)
        self.assertLess(titles, editorials)
        self.assertLess(editorials, arcs)
        # Inside the submenu: its list closes after the editorials.
        self.assertNotIn("</ul>", nav[group:editorials])
        self.assertIn(">domain</span>", nav[editorials : nav.index("</ul>", editorials)])
        self.assertIn('aria-labelledby="manage-nav-publishings"', nav)
        self.assertNotIn("has-active", nav)

    def test_children_are_active_on_their_pages(self) -> None:
        publishing = make_publishing()
        title = make_title()
        editorial = make_editorial()
        publishings, titles = reverse("manage_publishings"), reverse("manage_titles")
        editorials = reverse("manage_editorials")
        cases = {
            publishings: publishings,
            reverse("manage_publishing_new"): publishings,
            reverse("manage_publishing_edit", args=[publishing.pk]): publishings,
            titles: titles,
            reverse("manage_title_new"): titles,
            reverse("manage_title_edit", args=[title.pk]): titles,
            # "editorial" holds "edit" but not "edition": the editions item stays inactive.
            editorials: editorials,
            reverse("manage_editorial_new"): editorials,
            reverse("manage_editorial_edit", args=[editorial.pk]): editorials,
        }
        for url, active in cases.items():
            with self.subTest(url=url):
                self.assertEqual(self.active_links(url), [active])
                nav = self.nav(url)
                self.assert_only_active_group(nav, "manage-nav-publishings")
                self.assertEqual(nav.count('aria-current="page"'), 1)


class ManageSideNavArtistsTests(ManageSideNavTestCase):
    def test_artists_follow_the_publishings_submenu(self) -> None:
        nav = self.nav(reverse("manage_home"))
        titles = nav.index(f'href="{reverse("manage_titles")}"')
        artists = nav.index(f'href="{reverse("manage_artists")}"')
        arcs = nav.index(f'href="{reverse("manage_arcs")}"')
        self.assertLess(titles, artists)
        self.assertLess(artists, arcs)
        # A top-level item, after the submenu's list has closed.
        self.assertIn("</ul>", nav[titles:artists])
        self.assertIn(">brush</span>", nav[artists:arcs])

    def test_active_on_its_pages_with_no_group_marked(self) -> None:
        artist = Artist.objects.create(name="Jim Lee")
        artists = reverse("manage_artists")
        for url in [artists, reverse("manage_artist_new"), reverse("manage_artist_edit", args=[artist.pk])]:
            with self.subTest(url=url):
                self.assertEqual(self.active_links(url), [artists])
                nav = self.nav(url)
                self.assertEqual(nav.count('aria-current="page"'), 1)
                self.assertNotIn("has-active", nav)


class ManageSideNavParticipantsTests(ManageSideNavTestCase):
    def test_participants_follow_collections(self) -> None:
        nav = self.nav(reverse("manage_home"))
        collections = nav.index(f'href="{reverse("manage_collections")}"')
        participants = nav.index(f'href="{reverse("manage_dealers")}"')
        editions = nav.index('id="manage-nav-editions"')
        self.assertLess(collections, participants)
        self.assertLess(participants, editions)

    def test_active_on_its_pages_with_no_group_marked(self) -> None:
        dealer = make_dealer()
        dealers = reverse("manage_dealers")
        for url in [dealers, reverse("manage_dealer_new"), reverse("manage_dealer_edit", args=[dealer.pk])]:
            with self.subTest(url=url):
                self.assertEqual(self.active_links(url), [dealers])
                nav = self.nav(url)
                self.assertEqual(nav.count('aria-current="page"'), 1)
                self.assertNotIn("has-active", nav)


class SideNavScrollScriptTests(ManageSideNavTestCase):
    """side_nav_scroll.js keeps the side menu's scroll between the pages its links open."""

    def test_pages_with_a_side_menu_load_the_script(self) -> None:
        for url in [reverse("manage_home"), reverse("manage_dealers"), reverse("comics_hunt")]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "js/custom/side_nav_scroll.js")
                # The markup the script reads: the scrolling column, the menu's top list (the bar of
                # narrow screens) and the current link.
                content = response.content.decode()
                self.assertRegex(
                    content,
                    r'class="md-side-column"[^>]*>\s*<nav class="md-side-nav"[^>]*>\s*<div[^>]*>[^<]*</div>\s*<ul>',
                )
                self.assertRegex(content, r'class="md-side-nav__link is-active"\s+aria-current="page"')
