"""Gestión of brands and product lines (manage_brand*, manage_product_line*), the line and code of an
article in the Gestión article form and list, the "code needs a line" rule of Article.clean, and the
"Brands" and "Lines" entries of the Collectables submenu."""

from unittest import mock
from urllib.parse import urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.forms import ArticleManageForm, BrandForm, ProductLineForm
from comics.models import Article, Brand, ProductLine
from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_article, make_brand, make_collectable, make_product_line, make_superuser, make_user


class ManageProductLinesTestCase(ComiTestCase):
    """A Gestión user (signed in), a plain collector and helpers for responses, messages and queries."""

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

    def queries(self, url: str, **params: str) -> int:
        with CaptureQueriesContext(connection) as captured:
            self.get(url, **params)
        return len(captured)

    def log(self, obj: Brand | ProductLine, flag: int) -> LogEntry:
        return LogEntry.objects.get(object_id=str(obj.pk), content_type__model=obj._meta.model_name, action_flag=flag)


class PermissionTests(ManageProductLinesTestCase):
    """Every view follows management_required, like the other Gestión pages: anonymous users go to
    the login, collectors get 403."""

    def setUp(self) -> None:
        super().setUp()
        self.line = make_product_line()
        self.brand = self.line.brand

    def pages(self) -> list[str]:
        return [
            reverse("manage_brands"),
            reverse("manage_brand_new"),
            reverse("manage_brand_edit", args=[self.brand.pk]),
            reverse("manage_product_lines"),
            reverse("manage_product_line_new"),
            reverse("manage_product_line_edit", args=[self.line.pk]),
        ]

    def deletions(self) -> list[str]:
        return [
            reverse("manage_product_line_delete", args=[self.line.pk]),
            reverse("manage_brand_delete", args=[self.brand.pk]),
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
                data = {"name": "Changed", "brand": self.brand.pk}
                self.assertEqual(self.client.post(url, data).status_code, 403)
        for url in self.deletions():
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertTrue(ProductLine.objects.filter(pk=self.line.pk).exists())
        self.assertFalse(Brand.objects.filter(name="Changed").exists())
        self.assertFalse(ProductLine.objects.filter(name="Changed").exists())

    def test_anonymous_users_go_to_the_login(self) -> None:
        self.client.logout()
        for url in self.pages() + self.deletions():
            with self.subTest(url=url):
                response = self.client.post(url) if "eliminar" in url else self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response["Location"])
        self.assertTrue(ProductLine.objects.filter(pk=self.line.pk).exists())

    def test_deletions_only_accept_post(self) -> None:
        for url in self.deletions():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)
        self.assertTrue(ProductLine.objects.filter(pk=self.line.pk).exists())

    def test_missing_objects_are_404(self) -> None:
        for name in ["manage_brand_edit", "manage_product_line_edit"]:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name, args=[999999])).status_code, 404)
        for name in ["manage_brand_delete", "manage_product_line_delete"]:
            with self.subTest(name=name):
                self.assertEqual(self.client.post(reverse(name, args=[999999])).status_code, 404)


# ---------- Brands ----------


class BrandListTests(ManageProductLinesTestCase):
    url = reverse_lazy("manage_brands")

    def names(self, **params: str) -> list[str]:
        return [brand.name for brand in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_the_line_count_and_link_to_the_lines(self) -> None:
        bandai = make_brand(name="Bandai")
        make_product_line(brand=bandai)
        make_product_line(brand=bandai)
        funko = make_brand(name="Funko")
        response = self.get(self.url)
        rows = {brand.name: brand for brand in response.context["page_obj"]}
        self.assertEqual((rows["Bandai"].line_count, rows["Funko"].line_count), (2, 0))
        self.assertContains(response, "2 lines")
        self.assertContains(response, "0 lines")
        self.assertContains(response, f"{reverse('manage_product_lines')}?brand={bandai.pk}")
        self.assertContains(response, reverse("manage_brand_delete", args=[funko.pk]))
        self.assertContains(response, "2 brands")

    def test_the_delete_button_of_a_brand_with_lines_is_blocked(self) -> None:
        bandai = make_brand(name="Bandai")
        make_product_line(brand=bandai)
        make_product_line(brand=bandai)
        make_brand(name="Funko")
        response = self.get(self.url)
        # Only Bandai's button: Funko has no lines and can be deleted.
        self.assertContains(response, "data-delete-blocked=", count=1)
        self.assertContains(
            response, 'data-delete-blocked="It has 2 lines: delete them or move them to another brand first."'
        )

    def test_search_by_name(self) -> None:
        make_brand(name="Hot Toys")
        make_brand(name="Bandai")
        make_brand(name="Bandai Spirits")
        self.assertEqual(self.names(), ["Bandai", "Bandai Spirits", "Hot Toys"])
        self.assertEqual(self.names(q="bandai"), ["Bandai", "Bandai Spirits"])
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No brands match these filters.")
        self.assertContains(response, "Clear")

    def test_query_count_does_not_grow_with_the_brands(self) -> None:
        make_product_line()
        few = self.queries(self.url)
        for _ in range(6):
            line = make_product_line()
            make_product_line(brand=line.brand)
        self.assertEqual(self.queries(self.url), few)


class BrandFormTests(ManageProductLinesTestCase):
    new_url = reverse_lazy("manage_brand_new")

    def test_creates_a_brand(self) -> None:
        back = reverse("manage_brands") + "?q=ban"
        response = self.client.post(self.new_url, {"name": "Bandai", "next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        brand = Brand.objects.get()
        self.assertEqual(brand.name, "Bandai")
        entry = self.log(brand, ADDITION)
        self.assertEqual((entry.user, entry.change_message), (self.manager, "Creado desde Gestión."))
        self.assertEqual(self.messages(response), ["Brand created: Bandai"])

    def test_save_and_continue_opens_the_new_brand(self) -> None:
        response = self.client.post(self.new_url, {"name": "Bandai", "save_continue": "1"})
        brand = Brand.objects.get()
        expected = f"{reverse('manage_brand_edit', args=[brand.pk])}?{urlencode({'next': reverse('manage_brands')})}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_edits_a_brand(self) -> None:
        brand = make_brand(name="Bandia")
        response = self.client.post(reverse("manage_brand_edit", args=[brand.pk]), {"name": "Bandai"})
        self.assertRedirects(response, reverse("manage_brands"), fetch_redirect_response=False)
        brand.refresh_from_db()
        self.assertEqual(brand.name, "Bandai")
        self.assertEqual(self.log(brand, CHANGE).change_message, "Modificado desde Gestión.")
        self.assertEqual(self.messages(response), ["Brand saved: Bandai"])

    def test_a_duplicate_name_is_a_form_error_ignoring_case(self) -> None:
        make_brand(name="Bandai")
        response = self.client.post(self.new_url, {"name": "bandai"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].errors["name"], ["A brand with that name already exists."])
        self.assertEqual(Brand.objects.count(), 1)

    def test_a_name_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same name: both pass the form's check, the database refuses the
        # second one (unique name). Here the "other request" inserts the name just before the save.
        real_save = BrandForm.save

        def racing_save(form: BrandForm, *args: object, **kwargs: object) -> Brand:
            Brand.objects.create(name="Bandai")
            return real_save(form, *args, **kwargs)

        funko = make_brand(name="Funko")
        for url in [self.new_url, reverse("manage_brand_edit", args=[funko.pk])]:
            with self.subTest(url=url):
                with mock.patch.object(BrandForm, "save", racing_save):
                    response = self.client.post(url, {"name": "Bandai"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["form"].errors["name"], ["A brand with that name already exists."])
                self.assertEqual(self.messages(response), [])
        # The edit page keeps the stored name as its title.
        self.assertContains(response, '<span class="is-current">Funko</span>', html=True)
        # The other request's row is rolled back with the refused save in this test.
        self.assertEqual(list(Brand.objects.values_list("name", flat=True)), ["Funko"])
        self.assertFalse(LogEntry.objects.exists())

    def test_a_rejected_post_keeps_the_title(self) -> None:
        brand = make_brand(name="Bandai")
        response = self.client.post(reverse("manage_brand_edit", args=[brand.pk]), {"name": ""})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name"})
        self.assertContains(response, '<span class="is-current">Bandai</span>', html=True)
        self.assertContains(response, "Check the highlighted fields.")

    def test_edit_page_links_to_its_lines_and_to_a_new_line(self) -> None:
        brand = make_brand(name="Bandai")
        make_product_line(brand=brand)
        url = reverse("manage_brand_edit", args=[brand.pk])
        response = self.get(url)
        self.assertEqual(response.context["line_count"], 1)
        self.assertContains(response, f"{reverse('manage_product_lines')}?brand={brand.pk}")
        self.assertContains(response, "1 line")
        # The URL has no characters the `urlencode` filter would escape.
        self.assertContains(response, f"{reverse('manage_product_line_new')}?brand={brand.pk}&amp;next={url}")


class BrandDeleteTests(ManageProductLinesTestCase):
    def test_deletes_a_brand_without_lines(self) -> None:
        brand = make_brand(name="Funko")
        back = reverse("manage_brands") + "?q=fun"
        response = self.client.post(reverse("manage_brand_delete", args=[brand.pk]), {"next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertFalse(Brand.objects.exists())
        self.assertEqual(self.log(brand, DELETION).change_message, "Eliminado desde Gestión.")
        self.assertEqual(self.messages(response), ["Brand deleted: Funko"])

    def test_a_brand_with_lines_is_kept_with_a_clear_message(self) -> None:
        brand = make_brand(name="Bandai")
        make_product_line(brand=brand)
        make_product_line(brand=brand)
        response = self.client.post(reverse("manage_brand_delete", args=[brand.pk]))
        self.assertRedirects(response, reverse("manage_brands"), fetch_redirect_response=False)
        self.assertTrue(Brand.objects.filter(pk=brand.pk).exists())
        self.assertEqual(self.messages(response), ["“Bandai” cannot be deleted: it has 2 lines."])
        # The history entry is rolled back with the failed deletion.
        self.assertFalse(LogEntry.objects.filter(object_id=str(brand.pk), action_flag=DELETION).exists())


# ---------- Product lines ----------


class ProductLineListTests(ManageProductLinesTestCase):
    url = reverse_lazy("manage_product_lines")

    def setUp(self) -> None:
        super().setUp()
        self.bandai = make_brand(name="Bandai")
        self.hot_toys = make_brand(name="Hot Toys")
        self.chogokin = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        self.figuarts = make_product_line(brand=self.bandai, name="S.H. Figuarts")
        self.cosbaby = make_product_line(brand=self.hot_toys, name="Cosbaby")

    def names(self, **params: str) -> list[str]:
        return [str(line) for line in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_brand_line_and_article_count(self) -> None:
        make_article(line=self.chogokin, code="GX-01")
        make_article(line=self.chogokin, code="GX-02")
        response = self.get(self.url)
        self.assertEqual(self.names(), ["Bandai · S.H. Figuarts", "Bandai · Soul of Chogokin", "Hot Toys · Cosbaby"])
        rows = {line.pk: line for line in response.context["page_obj"]}
        self.assertEqual((rows[self.chogokin.pk].article_count, rows[self.cosbaby.pk].article_count), (2, 0))
        self.assertContains(response, "2 articles")
        self.assertContains(response, f"{reverse('manage_articles')}?line={self.chogokin.pk}")
        self.assertContains(response, reverse("manage_brand_edit", args=[self.bandai.pk]))
        self.assertContains(response, reverse("manage_product_line_delete", args=[self.cosbaby.pk]))

    def test_the_delete_button_of_a_line_with_articles_is_blocked(self) -> None:
        make_article(line=self.chogokin)
        make_article(line=self.figuarts)
        make_article(line=self.figuarts)
        response = self.get(self.url)
        # Cosbaby has no articles: its button is the only one not blocked.
        self.assertContains(response, "data-delete-blocked=", count=2)
        self.assertContains(response, 'data-delete-blocked="1 article belongs to it: move it to another line first."')
        self.assertContains(response, 'data-delete-blocked="2 articles belong to it: move them to another line first."')

    def test_search_by_line_or_brand_name_and_brand_filter(self) -> None:
        self.assertEqual(self.names(q="chogokin"), ["Bandai · Soul of Chogokin"])
        self.assertEqual(self.names(q="hot toys"), ["Hot Toys · Cosbaby"])
        self.assertEqual(self.names(brand=str(self.bandai.pk)), ["Bandai · S.H. Figuarts", "Bandai · Soul of Chogokin"])
        self.assertEqual(self.names(brand=str(self.bandai.pk), q="soul"), ["Bandai · Soul of Chogokin"])
        self.assertEqual(self.names(brand=str(self.hot_toys.pk), q="soul"), [])
        # A malformed brand id is ignored instead of failing.
        self.assertEqual(len(self.names(brand="x")), 3)
        response = self.get(self.url, q="nothing-like-this")
        self.assertContains(response, "No lines match these filters.")

    def test_brand_filter_select_and_new_line_link(self) -> None:
        response = self.get(self.url, brand=str(self.hot_toys.pk))
        self.assertContains(response, f'<option value="{self.hot_toys.pk}" selected>Hot Toys</option>', html=True)
        self.assertContains(response, f"{reverse('manage_product_line_new')}?brand={self.hot_toys.pk}&amp;next=")
        self.assertContains(response, ">Clear</a>")
        unfiltered = self.get(self.url)
        self.assertContains(unfiltered, f"{reverse('manage_product_line_new')}?next=")
        self.assertNotContains(unfiltered, ">Clear</a>")

    def test_query_count_does_not_grow_with_the_lines(self) -> None:
        make_article(line=self.chogokin)
        few = self.queries(self.url)
        for _ in range(6):
            line = make_product_line()
            make_article(line=line)
        self.assertEqual(self.queries(self.url), few)


class ProductLineFormTests(ManageProductLinesTestCase):
    new_url = reverse_lazy("manage_product_line_new")

    def setUp(self) -> None:
        super().setUp()
        self.bandai = make_brand(name="Bandai")

    def test_creates_a_line(self) -> None:
        back = reverse("manage_product_lines") + f"?brand={self.bandai.pk}"
        data = {"brand": self.bandai.pk, "name": "Soul of Chogokin", "description": "Die-cast", "next": back}
        response = self.client.post(self.new_url, data)
        self.assertRedirects(response, back, fetch_redirect_response=False)
        line = ProductLine.objects.get()
        self.assertEqual((line.brand, line.name, line.description), (self.bandai, "Soul of Chogokin", "Die-cast"))
        self.assertEqual(self.log(line, ADDITION).change_message, "Creado desde Gestión.")
        self.assertEqual(self.messages(response), ["Line created: Bandai · Soul of Chogokin"])

    def test_save_and_continue_opens_the_new_line(self) -> None:
        data = {"brand": self.bandai.pk, "name": "Soul of Chogokin", "save_continue": "1"}
        response = self.client.post(self.new_url, data)
        line = ProductLine.objects.get()
        next_query = urlencode({"next": reverse("manage_product_lines")})
        expected = f"{reverse('manage_product_line_edit', args=[line.pk])}?{next_query}"
        self.assertRedirects(response, expected, fetch_redirect_response=False)

    def test_brand_query_preselects_the_brand(self) -> None:
        make_brand(name="Hot Toys")
        response = self.get(self.new_url, brand=str(self.bandai.pk))
        self.assertEqual(str(response.context["form"]["brand"].value()), str(self.bandai.pk))
        self.assertContains(response, f'<option value="{self.bandai.pk}" selected>Bandai</option>', html=True)
        # An unknown brand just leaves the select empty.
        response = self.get(self.new_url, brand="999999")
        self.assertNotContains(response, "selected>Bandai")

    def test_edits_a_line(self) -> None:
        line = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        make_article(line=line)
        hot_toys = make_brand(name="Hot Toys")
        url = reverse("manage_product_line_edit", args=[line.pk])
        response = self.get(url)
        self.assertEqual(response.context["article_count"], 1)
        self.assertContains(response, f"{reverse('manage_articles')}?line={line.pk}")
        response = self.client.post(url, {"brand": hot_toys.pk, "name": "Masterpiece", "description": ""})
        self.assertRedirects(response, reverse("manage_product_lines"), fetch_redirect_response=False)
        line.refresh_from_db()
        self.assertEqual((line.brand, line.name), (hot_toys, "Masterpiece"))
        self.assertEqual(self.log(line, CHANGE).change_message, "Modificado desde Gestión.")
        self.assertEqual(self.messages(response), ["Line saved: Hot Toys · Masterpiece"])

    def test_a_duplicate_brand_and_name_is_a_form_error(self) -> None:
        make_product_line(brand=self.bandai, name="Soul of Chogokin")
        for name in ["Soul of Chogokin", "soul of chogokin"]:
            with self.subTest(name=name):
                response = self.client.post(self.new_url, {"brand": self.bandai.pk, "name": name})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.context["form"].errors, {"name": ["This brand already has a line with that name."]}
                )
                self.assertContains(response, "This brand already has a line with that name.")
        self.assertEqual(ProductLine.objects.count(), 1)

    def test_a_line_saved_by_another_request_meanwhile_is_a_form_error(self) -> None:
        # Two simultaneous saves of the same brand and name: both pass the form's check, the database
        # refuses the second one (unique brand and name). Here the "other request" inserts the line
        # just before the save.
        real_save = ProductLineForm.save

        def racing_save(form: ProductLineForm, *args: object, **kwargs: object) -> ProductLine:
            ProductLine.objects.create(brand=self.bandai, name="Soul of Chogokin")
            return real_save(form, *args, **kwargs)

        line = make_product_line(brand=self.bandai, name="Masterpiece")
        for url in [self.new_url, reverse("manage_product_line_edit", args=[line.pk])]:
            with self.subTest(url=url):
                with mock.patch.object(ProductLineForm, "save", racing_save):
                    response = self.client.post(url, {"brand": self.bandai.pk, "name": "Soul of Chogokin"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    response.context["form"].errors, {"name": ["This brand already has a line with that name."]}
                )
                self.assertEqual(self.messages(response), [])
        # The edit page keeps the stored line as its title.
        self.assertContains(response, '<span class="is-current">Bandai · Masterpiece</span>', html=True)
        # The other request's row is rolled back with the refused save in this test.
        self.assertEqual(list(ProductLine.objects.values_list("name", flat=True)), ["Masterpiece"])
        self.assertFalse(LogEntry.objects.exists())

    def test_a_refusal_that_is_not_a_duplicate_is_raised(self) -> None:
        # E.g. the brand deleted by another request after the form checked it: the database refuses the
        # foreign key, which must not be reported as a repeated name. Both engines' refusals, as
        # Django raises them (the driver's arguments), since SQLite only checks foreign keys on commit.
        refusals = [
            IntegrityError(1452, "Cannot add or update a child row: a foreign key constraint fails"),
            IntegrityError("FOREIGN KEY constraint failed"),
        ]
        line = make_product_line(brand=self.bandai, name="Masterpiece")
        for url in [self.new_url, reverse("manage_product_line_edit", args=[line.pk])]:
            for refusal in refusals:
                with (
                    self.subTest(url=url, refusal=refusal),
                    mock.patch.object(ProductLineForm, "save", side_effect=refusal),
                    self.assertRaises(IntegrityError),
                ):
                    self.client.post(url, {"brand": self.bandai.pk, "name": "Soul of Chogokin"})
        self.assertEqual(list(ProductLine.objects.values_list("name", flat=True)), ["Masterpiece"])
        self.assertFalse(LogEntry.objects.exists())

    def test_moving_a_line_onto_a_duplicate_is_a_form_error(self) -> None:
        make_product_line(brand=self.bandai, name="Masterpiece")
        line = make_product_line(brand=make_brand(name="Hot Toys"), name="Masterpiece")
        url = reverse("manage_product_line_edit", args=[line.pk])
        response = self.client.post(url, {"brand": self.bandai.pk, "name": "Masterpiece"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("name", response.context["form"].errors)
        # The title still shows the saved line, not the rejected values.
        self.assertContains(response, '<span class="is-current">Hot Toys · Masterpiece</span>', html=True)

    def test_same_name_under_another_brand_and_resaving_itself_are_valid(self) -> None:
        line = make_product_line(brand=self.bandai, name="Masterpiece")
        hot_toys = make_brand(name="Hot Toys")
        response = self.client.post(self.new_url, {"brand": hot_toys.pk, "name": "Masterpiece"})
        self.assertEqual(response.status_code, 302)
        url = reverse("manage_product_line_edit", args=[line.pk])
        response = self.client.post(url, {"brand": self.bandai.pk, "name": "Masterpiece", "description": "New"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(ProductLine.objects.count(), 2)

    def test_brand_and_name_are_required(self) -> None:
        response = self.client.post(self.new_url, {"brand": "", "name": ""})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"brand", "name"})
        self.assertFalse(ProductLine.objects.exists())


class ProductLineDeleteTests(ManageProductLinesTestCase):
    def test_deletes_a_line_without_articles(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        back = reverse("manage_product_lines") + "?q=soul"
        response = self.client.post(reverse("manage_product_line_delete", args=[line.pk]), {"next": back})
        self.assertRedirects(response, back, fetch_redirect_response=False)
        self.assertFalse(ProductLine.objects.exists())
        self.assertEqual(self.log(line, DELETION).change_message, "Eliminado desde Gestión.")
        self.assertEqual(self.messages(response), ["Line deleted: Bandai · Soul of Chogokin"])

    def test_a_line_with_articles_is_kept_with_a_clear_message(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        make_article(line=line, code="GX-01")
        response = self.client.post(reverse("manage_product_line_delete", args=[line.pk]))
        self.assertRedirects(response, reverse("manage_product_lines"), fetch_redirect_response=False)
        self.assertTrue(ProductLine.objects.filter(pk=line.pk).exists())
        self.assertEqual(
            self.messages(response), ["“Bandai · Soul of Chogokin” cannot be deleted: 1 article belongs to it."]
        )
        self.assertFalse(LogEntry.objects.filter(object_id=str(line.pk), action_flag=DELETION).exists())


class GestionHistoryTests(ManageProductLinesTestCase):
    def test_brand_and_line_entries_link_to_their_gestion_pages(self) -> None:
        self.client.post(reverse("manage_brand_new"), {"name": "Bandai"})
        brand = Brand.objects.get()
        self.client.post(reverse("manage_product_line_new"), {"brand": brand.pk, "name": "Soul of Chogokin"})
        line = ProductLine.objects.get()
        response = self.get(reverse("manage_home"))
        self.assertContains(response, f"{reverse('manage_brand_edit', args=[brand.pk])}?next=")
        self.assertContains(response, f"{reverse('manage_product_line_edit', args=[line.pk])}?next=")
        self.assertEqual(len(self.get(reverse("manage_home"), tipo="productline").context["days"]), 1)


# ---------- Articles: line and code ----------


class ArticleCodeRuleTests(ComiTestCase):
    """Article.clean: a code only makes sense inside a line. The admin and Gestión share the rule."""

    def test_a_code_without_line_is_rejected_on_the_code(self) -> None:
        with self.assertRaises(ValidationError) as raised:
            Article(name="Mazinger Z", code="GX-01").full_clean()
        self.assertEqual(
            raised.exception.message_dict, {"code": ["A code needs a line: choose the line or leave the code empty."]}
        )

    def test_a_line_without_code_and_neither_are_valid(self) -> None:
        line = make_product_line()
        Article(name="Mazinger Z", line=line).full_clean()
        Article(name="Mazinger Z", line=line, code="GX-01").full_clean()
        Article(name="Mazinger Z").full_clean()

    def test_the_admin_applies_the_rule(self) -> None:
        self.client.force_login(make_superuser())
        response = self.client.post(
            reverse("admin:comics_article_add"),
            {"name": "Mazinger Z", "category": Article.CategoryChoices.FIGURE, "line": "", "code": "GX-01"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("code", response.context["adminform"].form.errors)
        self.assertFalse(Article.objects.exists())


class ArticleFormLineTests(ManageProductLinesTestCase):
    new_url = reverse_lazy("manage_article_new")

    def setUp(self) -> None:
        super().setUp()
        self.bandai = make_brand(name="Bandai")
        self.chogokin = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        self.figuarts = make_product_line(brand=self.bandai, name="S.H. Figuarts")
        self.cosbaby = make_product_line(brand=make_brand(name="Hot Toys"), name="Cosbaby")

    def data(self, **fields: object) -> dict[str, object]:
        values: dict[str, object] = {"name": "Mazinger Z", "category": "figure", "limited_to": "", "description": ""}
        values.update(fields)
        return values

    def test_line_select_is_grouped_by_brand_with_a_no_line_option(self) -> None:
        form = ArticleManageForm()
        self.assertEqual(
            list(form.fields["line"].widget.choices),
            [
                ("", "No line"),
                ("Bandai", [(self.figuarts.pk, "S.H. Figuarts"), (self.chogokin.pk, "Soul of Chogokin")]),
                ("Hot Toys", [(self.cosbaby.pk, "Cosbaby")]),
            ],
        )
        response = self.get(self.new_url)
        self.assertContains(response, '<optgroup label="Bandai">')
        self.assertContains(response, '<option value="" selected>No line</option>', html=True)
        self.assertContains(response, 'name="code"')
        self.assertContains(response, "Number or code inside its line, e.g. GX-01.")

    def test_form_query_count_does_not_grow_with_the_lines(self) -> None:
        few = self.queries(self.new_url)
        for _ in range(6):
            make_product_line()
        self.assertEqual(self.queries(self.new_url), few)

    def test_saves_line_and_code(self) -> None:
        response = self.client.post(self.new_url, self.data(line=self.chogokin.pk, code="GX-01"))
        self.assertRedirects(response, reverse("manage_articles"), fetch_redirect_response=False)
        article = Article.objects.get()
        self.assertEqual((article.line, article.code), (self.chogokin, "GX-01"))

        url = reverse("manage_article_edit", args=[article.pk])
        response = self.get(url)
        self.assertContains(
            response, f'<option value="{self.chogokin.pk}" selected>Soul of Chogokin</option>', html=True
        )
        self.client.post(url, self.data(line="", code=""))
        article.refresh_from_db()
        self.assertEqual((article.line, article.code), (None, ""))

    def test_a_code_without_line_is_a_form_error(self) -> None:
        response = self.client.post(self.new_url, self.data(line="", code="GX-01"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["form"].errors, {"code": ["A code needs a line: choose the line or leave the code empty."]}
        )
        self.assertContains(response, "A code needs a line")
        self.assertFalse(Article.objects.exists())

    def test_an_unknown_line_is_rejected(self) -> None:
        response = self.client.post(self.new_url, self.data(line="999999"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("line", response.context["form"].errors)


class ArticleListLineTests(ManageProductLinesTestCase):
    url = reverse_lazy("manage_articles")

    def setUp(self) -> None:
        super().setUp()
        bandai = make_brand(name="Bandai")
        self.chogokin = make_product_line(brand=bandai, name="Soul of Chogokin")
        self.figuarts = make_product_line(brand=bandai, name="S.H. Figuarts")
        self.mazinger = make_article(name="Mazinger Z", category="figure", line=self.chogokin, code="GX-01")
        self.goku = make_article(name="Goku", category="figure", line=self.figuarts)
        self.poster = make_article(name="Mazinger poster", category="poster")

    def names(self, **params: str) -> list[str]:
        return [article.name for article in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_line_and_code(self) -> None:
        response = self.get(self.url)
        self.assertContains(response, "Bandai · Soul of Chogokin · GX-01")
        self.assertContains(response, "Bandai · S.H. Figuarts")

    def test_line_filter_works_with_the_other_filters(self) -> None:
        self.assertEqual(self.names(line=str(self.chogokin.pk)), ["Mazinger Z"])
        self.assertEqual(self.names(line=str(self.chogokin.pk), q="mazinger"), ["Mazinger Z"])
        self.assertEqual(self.names(line=str(self.chogokin.pk), category="poster"), [])
        self.assertEqual(self.names(q="mazinger"), ["Mazinger poster", "Mazinger Z"])
        # A malformed line id is ignored.
        self.assertEqual(len(self.names(line="x")), 3)
        # A filtered list has no "Recently added" block.
        self.assertEqual(self.get(self.url, line=str(self.figuarts.pk)).context["recent"], [])

    def test_line_select_and_clear_link(self) -> None:
        response = self.get(self.url, line=str(self.chogokin.pk), category="figure")
        self.assertContains(response, '<optgroup label="Bandai">')
        self.assertContains(
            response, f'<option value="{self.chogokin.pk}" selected>Soul of Chogokin</option>', html=True
        )
        self.assertContains(response, '<a class="md-btn md-btn--text" href="?">Clear</a>', html=True)
        self.assertNotContains(self.get(self.url), ">Clear</a>")

    def test_query_count_does_not_grow_with_the_lines(self) -> None:
        few = self.queries(self.url)
        for _ in range(6):
            line = make_product_line()
            make_collectable(collector=self.collector, article=make_article(line=line, code="01"))
        self.assertEqual(self.queries(self.url), few)


# ---------- Side nav ----------


class SideNavTests(ManageProductLinesTestCase):
    """ "Brands" and "Lines" sit in the Collectables submenu, between "Articles" and "Pieces"."""

    def nav(self, url: str) -> str:
        content = self.get(url).content.decode()
        start = content.index('class="md-side-nav"')
        return content[start : content.index("</nav>", start)]

    def active_links(self, url: str) -> list[str]:
        chunks = self.nav(url).split('class="md-side-nav__link is-active"')[1:]
        return [chunk.split('href="', 1)[1].split('"', 1)[0] for chunk in chunks]

    def test_entries_follow_articles(self) -> None:
        nav = self.nav(reverse("manage_home"))
        positions = [
            nav.index(f'href="{reverse(name)}"')
            for name in ["manage_articles", "manage_brands", "manage_product_lines", "manage_collectables"]
        ]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn("has-active", nav)

    def test_entries_are_active_on_their_pages(self) -> None:
        line = make_product_line()
        brands, lines = reverse("manage_brands"), reverse("manage_product_lines")
        cases = {
            reverse("manage_brands"): brands,
            reverse("manage_brand_new"): brands,
            reverse("manage_brand_edit", args=[line.brand_id]): brands,
            reverse("manage_product_lines"): lines,
            reverse("manage_product_line_new"): lines,
            reverse("manage_product_line_edit", args=[line.pk]): lines,
        }
        for url, active in cases.items():
            with self.subTest(url=url):
                self.assertEqual(self.active_links(url), [active])
                nav = self.nav(url)
                self.assertIn("md-side-nav__group has-active", nav)
                self.assertEqual(nav.count('aria-current="page"'), 1)

    def test_articles_and_pieces_keep_their_own_active_link(self) -> None:
        self.assertEqual(self.active_links(reverse("manage_articles")), [reverse("manage_articles")])
        self.assertEqual(self.active_links(reverse("manage_collectables")), [reverse("manage_collectables")])
