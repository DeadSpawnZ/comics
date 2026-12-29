"""Gestión of the artists (Artist): list with search, photo and credit counts, create, edit (rename,
photo) and delete, which IssueCreator, EditionCoverArtist and Signature (PROTECT) block while they
credit the artist. Also what happens to the photo files, and how a renamed or deleted artist shows in
the edition history."""

from __future__ import annotations

import io
import re
from unittest import mock
from urllib.parse import quote, urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.messages import get_messages
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy
from PIL import Image

from comics.forms import ArtistForm
from comics.models import Artist, Edition, Signature
from comics.roles import ADMINISTRATORS
from comics.versions import apply_changes
from comics.views.listing import PAGE_SIZE

from .base import ComiTestCase
from .factories import image_upload, make_collection, make_edition, make_superuser, make_user

# A photo as Artist.normalize_picture stores it: a random name, always a JPEG.
STORED_PHOTO = re.compile(r"artists/photos/artist_[0-9a-f]{16}(_\w+)?\.jpg")


def make_artist(name: str, **fields: object) -> Artist:
    return Artist.objects.create(name=name, **fields)


def jpeg_with_exif(name: str = "IMG_0042.jpg") -> SimpleUploadedFile:
    """A camera-like JPEG upload whose EXIF names the camera and has GPS coordinates."""
    exif = Image.Exif()
    exif[0x010F] = "Camera maker"  # Make
    exif[0x8825] = {1: "N", 2: (19.0, 25.0, 0.0)}  # GPSInfo: GPSLatitudeRef, GPSLatitude
    buffer = io.BytesIO()
    Image.new("RGB", (40, 60), (0, 128, 255)).save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


def stored_photos() -> set[str]:
    """The files in the artists' photo folder of the test storage."""
    if not default_storage.exists("artists/photos"):
        return set()
    return {f"artists/photos/{name}" for name in default_storage.listdir("artists/photos")[1]}


class ManageArtistsTestCase(ComiTestCase):
    """A Gestión user (signed in, not a superuser), a plain collector and helpers to credit artists and
    read the messages."""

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

    def log(self, artist: Artist) -> LogEntry:
        return LogEntry.objects.get(object_id=str(artist.pk), content_type__model="artist")

    def credit_stories(self, artist: Artist, count: int) -> None:
        for _ in range(count):
            make_edition().issue.creators.add(artist)

    def credit_covers(self, artist: Artist, count: int) -> None:
        for _ in range(count):
            make_edition().cover_artists.add(artist)

    def add_signatures(self, artist: Artist, count: int) -> None:
        piece = make_collection(collector=self.collector, edition=make_edition())
        for _ in range(count):
            Signature.objects.create(artist=artist, collectable=piece)


class ManageArtistPermissionTests(ManageArtistsTestCase):
    """Every view follows management_required: anonymous users go to the login, collectors get 403."""

    def setUp(self) -> None:
        super().setUp()
        self.artist = make_artist("Todd McFarlane")

    def pages(self) -> list[str]:
        return [
            reverse("manage_artists"),
            reverse("manage_artist_new"),
            reverse("manage_artist_edit", args=[self.artist.pk]),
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
        delete_url = reverse("manage_artist_delete", args=[self.artist.pk])
        self.assertEqual(self.client.post(delete_url).status_code, 403)
        self.assertEqual(list(Artist.objects.values_list("name", flat=True)), ["Todd McFarlane"])

    def test_anonymous_users_go_to_the_login(self) -> None:
        self.client.logout()
        delete_url = reverse("manage_artist_delete", args=[self.artist.pk])
        responses = [self.client.get(url) for url in self.pages()] + [self.client.post(delete_url)]
        for response in responses:
            with self.subTest(url=response.wsgi_request.path):
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(Artist.objects.filter(pk=self.artist.pk).exists())

    def test_delete_only_accepts_post(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_artist_delete", args=[self.artist.pk])).status_code, 405)
        self.assertTrue(Artist.objects.filter(pk=self.artist.pk).exists())

    def test_missing_artists_are_404(self) -> None:
        self.assertEqual(self.client.get(reverse("manage_artist_edit", args=[999999])).status_code, 404)
        self.assertEqual(self.client.post(reverse("manage_artist_delete", args=[999999])).status_code, 404)


class ArtistCreditCountTests(ManageArtistsTestCase):
    def test_counts_each_kind_without_multiplying_the_others(self) -> None:
        artist = make_artist("Jim Lee")
        self.credit_stories(artist, 3)
        self.credit_covers(artist, 2)
        self.add_signatures(artist, 4)
        make_artist("Unused")
        counts = {
            row.name: (row.story_credit_count, row.cover_credit_count, row.signature_count)
            for row in Artist.objects.with_credit_counts()
        }
        self.assertEqual(counts, {"Jim Lee": (3, 2, 4), "Unused": (0, 0, 0)})


class ManageArtistListTests(ManageArtistsTestCase):
    url = reverse_lazy("manage_artists")

    def names(self, **params: str) -> list[str]:
        return [artist.name for artist in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_the_three_counts(self) -> None:
        lee = make_artist("Jim Lee")
        self.credit_stories(lee, 3)
        self.credit_covers(lee, 2)
        self.add_signatures(lee, 1)
        make_artist("Unused")

        response = self.get(self.url)
        content = response.content.decode()
        self.assertContains(response, "3 story credits")
        self.assertContains(response, "2 cover credits")
        self.assertRegex(content, r"1 signature\s*</span>")
        self.assertContains(response, "0 story credits")
        self.assertContains(response, "0 cover credits")
        self.assertContains(response, "0 signatures")
        self.assertContains(response, "2 artists")
        self.assertContains(response, reverse("manage_artist_delete", args=[lee.pk]))

    def test_the_counts_are_plain_text_and_only_used_ones_are_highlighted(self) -> None:
        # No Gestión list filters by artist, so no chip links anywhere.
        self.credit_covers(make_artist("Jim Lee"), 1)
        content = self.get(self.url).content.decode()
        self.assertNotIn('<a class="md-assist-chip', content)
        self.assertRegex(content, r'<span class="md-assist-chip md-assist-chip--primary">\s*<span[^>]*>image</span>')
        self.assertRegex(content, r'<span class="md-assist-chip">\s*<span[^>]*>auto_stories</span>')

    def test_rows_show_the_photo_or_a_placeholder(self) -> None:
        with_photo = make_artist("Jim Lee", photo=image_upload("lee.png"))
        make_artist("No Photo")
        content = self.get(self.url).content.decode()
        self.assertIn(f'<img src="{with_photo.photo.url}"', content)
        self.assertIn('<span class="material-symbols-outlined" aria-hidden="true">person</span>', content)

    def test_rows_link_to_the_edit_page_back_to_the_list(self) -> None:
        lee = make_artist("Jim Lee")
        response = self.get(self.url, q="lee")
        back = f"next={quote(f'{self.url}?q=lee')}"  # the urlencode template filter keeps the slashes
        self.assertContains(response, f"{reverse('manage_artist_edit', args=[lee.pk])}?{back}")

    def test_search_covers_the_name(self) -> None:
        make_artist("Jim Lee")
        make_artist("Stan Lee")
        make_artist("Frank Miller")
        self.assertEqual(self.names(q="LEE"), ["Jim Lee", "Stan Lee"])
        self.assertEqual(self.names(q="  miller "), ["Frank Miller"])
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No artists match this search.")
        self.assertContains(response, "0 artists")

    def test_sorted_by_name_and_paginated(self) -> None:
        for index in reversed(range(PAGE_SIZE + 1)):
            make_artist(f"Artist {index:03d}")
        self.assertEqual(self.names()[:2], ["Artist 000", "Artist 001"])
        self.assertEqual(len(self.names()), PAGE_SIZE)
        self.assertEqual(self.names(page="2"), [f"Artist {PAGE_SIZE:03d}"])

    def test_query_count_does_not_grow_with_the_artists(self) -> None:
        self.credit_stories(make_artist("First"), 1)
        with CaptureQueriesContext(connection) as few:
            self.get(self.url)
        for index in range(5):
            artist = make_artist(f"Artist {index}", photo=image_upload(f"artist{index}.png"))
            self.credit_stories(artist, 2)
            self.credit_covers(artist, 1)
            self.add_signatures(artist, 1)
        with CaptureQueriesContext(connection) as many:
            self.get(self.url)
        self.assertEqual(len(many), len(few))


class ManageArtistFormTests(ManageArtistsTestCase):
    new_url = reverse_lazy("manage_artist_new")

    def edit_url(self, artist: Artist) -> str:
        return reverse("manage_artist_edit", args=[artist.pk])

    def test_new_form(self) -> None:
        response = self.get(self.new_url)
        self.assertIsNone(response.context["artist"])
        self.assertContains(response, "New artist")
        self.assertContains(response, 'enctype="multipart/form-data"')
        self.assertNotContains(response, "0 story credits")

    def test_creates_an_artist_with_a_photo_and_logs_it(self) -> None:
        back = f"{reverse('manage_artists')}?q=lee"
        response = self.client.post(
            self.new_url, {"name": "  Jim   Lee  ", "photo": image_upload("lee.png"), "next": back}
        )
        self.assertRedirects(response, back, fetch_redirect_response=False)

        artist = Artist.objects.get()
        self.assertEqual(artist.name, "Jim Lee")
        self.assertRegex(artist.photo.name, STORED_PHOTO)
        entry = self.log(artist)
        self.assertEqual(
            (entry.user, entry.action_flag, entry.change_message), (self.manager, ADDITION, "Creado desde Gestión.")
        )
        self.assertEqual(self.messages(response), ["Artist created: Jim Lee"])

    def test_a_photo_is_optional(self) -> None:
        self.client.post(self.new_url, {"name": "Jim Lee"})
        self.assertFalse(Artist.objects.get().photo)

    def test_save_and_continue_opens_the_new_artist(self) -> None:
        response = self.client.post(self.new_url, {"name": "Jim Lee", "save_continue": "1"})
        artist = Artist.objects.get()
        next_query = urlencode({"next": reverse("manage_artists")})
        self.assertRedirects(response, f"{self.edit_url(artist)}?{next_query}", fetch_redirect_response=False)

    def test_edit_page_shows_the_counts_and_the_photo(self) -> None:
        artist = make_artist("Jim Lee", photo=image_upload("lee.png"))
        self.credit_stories(artist, 2)
        self.credit_covers(artist, 1)
        response = self.get(self.edit_url(artist))
        self.assertContains(response, "Edit artist")
        self.assertContains(response, "2 story credits")
        self.assertRegex(response.content.decode(), r"1 cover credit\s*</span>")
        self.assertContains(response, "0 signatures")
        self.assertContains(response, f'<img src="{artist.photo.url}" alt="Current photo">')
        self.assertContains(response, 'name="photo-clear"')
        self.assertContains(response, reverse("manage_artist_delete", args=[artist.pk]))

    def test_renames_an_artist_and_logs_it(self) -> None:
        artist = make_artist("Jim Le")
        self.credit_covers(artist, 1)
        response = self.client.post(self.edit_url(artist), {"name": "Jim Lee"})
        self.assertRedirects(response, reverse("manage_artists"), fetch_redirect_response=False)
        artist.refresh_from_db()
        self.assertEqual(artist.name, "Jim Lee")
        self.assertEqual(list(Edition.objects.get().cover_artists.all()), [artist])
        entry = self.log(artist)
        self.assertEqual((entry.action_flag, entry.change_message), (CHANGE, "Modificado desde Gestión."))
        self.assertEqual(self.messages(response), ["Artist saved: Jim Lee"])

    def test_the_photo_is_reencoded_with_a_random_name_and_no_exif(self) -> None:
        upload = jpeg_with_exif()
        with Image.open(upload) as original:
            self.assertEqual(original.getexif()[0x010F], "Camera maker")
            self.assertIn(2, original.getexif().get_ifd(0x8825))
        upload.seek(0)
        self.client.post(self.new_url, {"name": "Jim Lee", "photo": upload})
        photo = Artist.objects.get().photo
        self.assertRegex(photo.name, STORED_PHOTO)
        self.assertNotIn("IMG_0042", photo.name)
        with photo.open("rb"), Image.open(photo) as image:
            self.assertEqual((image.format, image.size), ("JPEG", (Artist.PHOTO_SIZE, Artist.PHOTO_SIZE)))
            self.assertEqual(dict(image.getexif()), {})

    def test_replacing_the_photo_deletes_the_old_file(self) -> None:
        artist = make_artist("Jim Lee", photo=image_upload("old.png"))
        old = artist.photo.name
        with self.committed():
            self.client.post(self.edit_url(artist), {"name": "Jim Lee", "photo": image_upload("new.png")})
        artist.refresh_from_db()
        self.assertRegex(artist.photo.name, STORED_PHOTO)
        self.assertNotEqual(artist.photo.name, old)
        self.assertTrue(default_storage.exists(artist.photo.name))
        self.assertFalse(default_storage.exists(old))

    def test_clearing_the_photo_deletes_its_file(self) -> None:
        artist = make_artist("Jim Lee", photo=image_upload("old.png"))
        old = artist.photo.name
        with self.committed():
            self.client.post(self.edit_url(artist), {"name": "Jim Lee", "photo-clear": "on"})
        artist.refresh_from_db()
        self.assertFalse(artist.photo)
        self.assertFalse(default_storage.exists(old))

    def test_a_photo_stored_before_keeps_its_name(self) -> None:
        # Photos saved before Artist re-encoded them (the admin stored them as uploaded) stay as they are.
        default_storage.save("artists/photos/legacy.png", image_upload("legacy.png"))
        artist = make_artist("Jim Le")
        Artist.objects.filter(pk=artist.pk).update(photo="artists/photos/legacy.png")
        artist.refresh_from_db()
        with self.committed():
            self.client.post(self.edit_url(artist), {"name": "Jim Lee"})
        artist.refresh_from_db()
        self.assertEqual(artist.photo.name, "artists/photos/legacy.png")
        self.assertTrue(default_storage.exists("artists/photos/legacy.png"))
        self.assertContains(self.get(reverse("manage_artists")), artist.photo.url)

    def test_keeps_the_photo_when_none_is_sent(self) -> None:
        artist = make_artist("Jim Le", photo=image_upload("lee.png"))
        stored = artist.photo.name
        self.client.post(self.edit_url(artist), {"name": "Jim Lee"})
        artist.refresh_from_db()
        self.assertEqual(artist.photo.name, stored)

    def test_a_file_that_is_not_a_picture_is_a_form_error(self) -> None:
        upload = image_upload("lee.gif", mode="RGB", fmt="GIF")
        response = self.client.post(self.new_url, {"name": "Jim Lee", "photo": upload})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].errors["photo"], ["Upload a JPEG, PNG or WebP picture."])
        self.assertFalse(Artist.objects.exists())

    def test_changing_only_the_case_or_accents_of_its_own_name_is_allowed(self) -> None:
        artist = make_artist("jose garcia")
        response = self.client.post(self.edit_url(artist), {"name": "José García"})
        self.assertEqual(response.status_code, 302)
        artist.refresh_from_db()
        self.assertEqual(artist.name, "José García")

    def test_a_name_matching_another_artist_is_a_form_error(self) -> None:
        make_artist("José García")
        other = make_artist("Jim Lee")
        message = "“José García” already exists: artist names are compared ignoring case, accents and spaces."
        for url in [self.new_url, self.edit_url(other)]:
            for name in ["José García", "jose garcia", "  JOSÉ   garcía "]:
                with self.subTest(url=url, name=name):
                    response = self.client.post(url, {"name": name})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.context["form"].errors["name"], [message])
                    self.assertContains(response, message)
        self.assertEqual(sorted(Artist.objects.values_list("name", flat=True)), ["Jim Lee", "José García"])
        self.assertFalse(LogEntry.objects.filter(content_type__model="artist").exists())

    def test_a_rejected_post_keeps_showing_the_stored_name_and_photo(self) -> None:
        make_artist("Frank Miller")
        artist = make_artist("Jim Lee", photo=image_upload("lee.png"))
        response = self.client.post(self.edit_url(artist), {"name": "frank miller", "photo": image_upload("new.png")})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="is-current">Jim Lee</span>')
        self.assertContains(response, f'<img src="{artist.photo.url}" alt="Current photo">')
        stored = artist.photo.name
        artist.refresh_from_db()
        self.assertEqual((artist.name, artist.photo.name), ("Jim Lee", stored))

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the name just before the save.
        real_save = ArtistForm.save

        def racing_save(form: ArtistForm, *args: object, **kwargs: object) -> Artist:
            Artist.objects.create(name="Jim Lee")
            return real_save(form, *args, **kwargs)

        before = stored_photos()
        with mock.patch.object(ArtistForm, "save", racing_save):
            response = self.client.post(self.new_url, {"name": "Jim Lee", "photo": image_upload("lee.png")})
        self.assertEqual(response.status_code, 200)
        # The photo written before the refused INSERT is removed again.
        self.assertEqual(stored_photos(), before)
        self.assertEqual(response.context["form"].errors["name"], ["An artist with that name already exists."])
        self.assertContains(response, "An artist with that name already exists.")
        self.assertFalse(LogEntry.objects.filter(content_type__model="artist").exists())
        self.assertEqual(self.messages(response), [])

    def test_another_refused_save_is_raised_and_its_written_photo_removed(self) -> None:
        # A refusal that is not a duplicate name (here MySQL's ER_NO_REFERENCED_ROW_2, a foreign key
        # to a row deleted meanwhile) propagates, but the photo the save wrote is still removed.
        real_save = ArtistForm.save

        def refused_save(form: ArtistForm, *args: object, **kwargs: object) -> Artist:
            real_save(form, *args, **kwargs)
            self.assertRegex(form.instance.photo.name, STORED_PHOTO)  # the photo is on disk by now
            raise IntegrityError(1452, "Cannot add or update a child row: a foreign key constraint fails")

        before = stored_photos()
        with mock.patch.object(ArtistForm, "save", refused_save), self.assertRaises(IntegrityError):
            self.client.post(self.new_url, {"name": "Jim Lee", "photo": image_upload("lee.png")})
        self.assertEqual(stored_photos(), before)
        self.assertFalse(Artist.objects.exists())
        self.assertFalse(LogEntry.objects.filter(content_type__model="artist").exists())

    def test_a_missing_name_redisplays_the_form(self) -> None:
        response = self.client.post(self.new_url, {"name": "  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name"})
        self.assertContains(response, "Check the highlighted fields.")
        self.assertFalse(Artist.objects.exists())

    def test_back_url_only_follows_local_urls(self) -> None:
        response = self.client.post(self.new_url, {"name": "Jim Lee", "next": "https://evil.example/"})
        self.assertRedirects(response, reverse("manage_artists"), fetch_redirect_response=False)

    def test_ensure_named_still_finds_a_renamed_artist(self) -> None:
        artist = make_artist("Todd Mcfarlane")
        self.client.post(self.edit_url(artist), {"name": "Todd McFarlane"})
        [(found, created)] = Artist.objects.ensure_named(["todd  MCFARLANE"])
        self.assertEqual((found, created), (artist, False))
        self.assertEqual(found.name, "Todd McFarlane")
        self.assertEqual(Artist.objects.count(), 1)


class ManageArtistDeleteTests(ManageArtistsTestCase):
    def delete(self, artist: Artist, **data: str) -> HttpResponse:
        return self.client.post(reverse("manage_artist_delete", args=[artist.pk]), data)

    def assert_kept(self, artist: Artist, response: HttpResponse, message: str) -> None:
        self.assertRedirects(response, reverse("manage_artists"), fetch_redirect_response=False)
        self.assertTrue(Artist.objects.filter(pk=artist.pk).exists())
        self.assertEqual(self.messages(response), [message])
        # The history entry is rolled back with the failed deletion.
        self.assertFalse(LogEntry.objects.filter(object_id=str(artist.pk), action_flag=DELETION).exists())

    def test_deletes_an_unused_artist_and_its_photo(self) -> None:
        artist = make_artist("Jim Lee", photo=image_upload("lee.png"))
        photo = artist.photo.name
        back = f"{reverse('manage_artists')}?q=lee"
        with self.committed():
            response = self.delete(artist, next=back)
        self.assertFalse(default_storage.exists(photo))
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertFalse(Artist.objects.exists())
        entry = self.log(artist)
        self.assertEqual((entry.action_flag, entry.change_message), (DELETION, "Eliminado desde Gestión."))
        self.assertEqual(self.messages(response), ["Artist deleted: Jim Lee"])

    def test_an_artist_with_a_story_credit_is_kept_with_its_photo(self) -> None:
        artist = make_artist("Jim Lee", photo=image_upload("lee.png"))
        self.credit_stories(artist, 1)
        with self.committed():
            response = self.delete(artist)
        self.assert_kept(artist, response, "“Jim Lee” cannot be deleted: it has 1 story credit.")
        self.assertTrue(default_storage.exists(artist.photo.name))

    def test_an_artist_with_cover_credits_is_kept(self) -> None:
        artist = make_artist("Jim Lee")
        self.credit_covers(artist, 2)
        response = self.delete(artist)
        self.assert_kept(artist, response, "“Jim Lee” cannot be deleted: it has 2 cover credits.")

    def test_an_artist_with_a_signature_is_kept(self) -> None:
        artist = make_artist("Jim Lee")
        self.add_signatures(artist, 1)
        response = self.delete(artist)
        self.assert_kept(artist, response, "“Jim Lee” cannot be deleted: it has 1 signature.")
        self.assertEqual(Signature.objects.filter(artist=artist).count(), 1)

    def test_two_kinds_are_both_named(self) -> None:
        artist = make_artist("Jim Lee")
        self.credit_stories(artist, 2)
        self.add_signatures(artist, 3)
        response = self.delete(artist)
        self.assert_kept(artist, response, "“Jim Lee” cannot be deleted: it has 2 story credits and 3 signatures.")

    def test_three_kinds_are_all_named(self) -> None:
        artist = make_artist("Jim Lee")
        self.credit_stories(artist, 1)
        self.credit_covers(artist, 1)
        self.add_signatures(artist, 2)
        response = self.delete(artist)
        self.assert_kept(
            artist, response, "“Jim Lee” cannot be deleted: it has 1 story credit, 1 cover credit and 2 signatures."
        )


class ArtistHistoryTests(ManageArtistsTestCase):
    """The edition history points to artists by id: a renamed artist shows its current name, and a
    version that credited an artist deleted since shows it as deleted and cannot be restored."""

    def setUp(self) -> None:
        super().setUp()
        self.edition = make_edition()
        self.artist = make_artist("Jim Le")
        self.credited = apply_changes(self.edition, {"cover_artists": [self.artist]}, user=self.manager)

    def history(self) -> HttpResponse:
        return self.get(reverse("manage_edition_history", args=[self.edition.pk]))

    def test_a_renamed_artist_shows_its_new_name(self) -> None:
        self.client.post(reverse("manage_artist_edit", args=[self.artist.pk]), {"name": "Jim Lee"})
        self.assertContains(self.history(), "Jim Lee")

    def test_a_version_crediting_a_deleted_artist(self) -> None:
        apply_changes(self.edition, {"cover_artists": []}, user=self.manager)
        response = self.client.post(reverse("manage_artist_delete", args=[self.artist.pk]))
        self.assertEqual(self.messages(response), ["Artist deleted: Jim Le"])

        self.assertContains(self.history(), f"#{self.artist.pk} (deleted)")
        revert_url = reverse("manage_edition_revert", args=[self.edition.pk, self.credited.history_id])
        response = self.client.post(revert_url, {"reason": ""})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.messages(response),
            [f"This version cannot be restored: its Cover artists (#{self.artist.pk}) no longer exists."],
        )
        self.assertFalse(Edition.objects.get(pk=self.edition.pk).cover_artists.exists())


class ArtistAdminPhotoTests(ManageArtistsTestCase):
    """The Django admin (superusers' fallback) saves photos through the same Artist.save."""

    def test_the_admin_change_page_reencodes_a_new_photo(self) -> None:
        self.client.force_login(make_superuser())
        artist = make_artist("Jim Lee", photo=image_upload("old.png"))
        url = reverse("admin:comics_artist_change", args=[artist.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        old = artist.photo.name
        with self.committed():
            response = self.client.post(url, {"name": "Jim Lee", "photo": jpeg_with_exif()})
        self.assertRedirects(response, reverse("admin:comics_artist_changelist"), fetch_redirect_response=False)
        artist.refresh_from_db()
        self.assertRegex(artist.photo.name, STORED_PHOTO)
        self.assertFalse(default_storage.exists(old))
