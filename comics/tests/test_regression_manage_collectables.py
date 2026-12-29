"""Regression pins for the Gestión CRUDs of the Collectables module.

Articles, brands, product lines and pieces, before they move onto the shared helpers of
comics.views.manage_crud. They complement test_manage_collectables and test_manage_product_lines,
which already pin most of the behaviour, and only add what a refactor of the list, save and delete
steps could break."""

import datetime
import os
from unittest import mock

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.urls import reverse, reverse_lazy

from comics.models import Article, Brand, Collectable, ProductLine

from .factories import (
    image_upload,
    make_article,
    make_brand,
    make_collectable,
    make_dealer,
    make_product_line,
    make_user,
)
from .manage_regression import PAGE_SIZE, RECENT_COUNT, UNSAFE_NEXT, RegressionCase

# ---------- Articles ----------


class ArticleListPins(RegressionCase):
    """Template, context keys, A-Z order with pk tie-break, stripped search and pagination."""

    url = reverse_lazy("manage_articles")

    def names(self, response: HttpResponse) -> list[str]:
        """Names of the articles on the listed page."""
        return [article.name for article in response.context["page_obj"]]

    def test_template_and_context_keys(self) -> None:
        keys = {"recent", "page_obj", "elided_page_range", "query", "category_filter", "category_choices"}
        self.assert_list_contract(self.url, "manage/article_list.html", keys | {"line_filter", "line_options"})

    def test_order_is_by_name_then_pk(self) -> None:
        older = make_article(name="Venom")
        newer = make_article(name="Venom")
        make_article(name="Aquaman")
        ids = [article.pk for article in self.get(self.url).context["page_obj"]]
        self.assertEqual(ids[1:], [older.pk, newer.pk])
        self.assertEqual(self.names(self.get(self.url))[0], "Aquaman")

    def test_search_is_stripped_and_hides_the_recent_block(self) -> None:
        make_article(name="Spawn figure")
        make_article(name="Venom pin")
        response = self.get(self.url, q="  spawn  ")
        self.assertEqual((self.names(response), response.context["query"]), (["Spawn figure"], "spawn"))
        self.assertEqual(response.context["recent"], [])
        empty = self.get(self.url, q="nothing-like-this")
        self.assertEqual((self.names(empty), empty.context["query"]), ([], "nothing-like-this"))

    def test_category_and_line_filters_hide_the_recent_block(self) -> None:
        line = make_product_line()
        make_article(name="Spawn figure", category="figure", line=line)
        self.assertEqual(len(self.get(self.url).context["recent"]), 1)
        self.assertEqual(self.get(self.url, category="figure").context["recent"], [])
        self.assertEqual(self.get(self.url, line=str(line.pk)).context["recent"], [])

    def test_malformed_filters_are_blanked_in_the_context(self) -> None:
        context = self.get(self.url, category="nope", line="x").context
        self.assertEqual((context["category_filter"], context["line_filter"]), ("", ""))

    def test_pagination_and_no_recent_block_past_the_first_page(self) -> None:
        for index in range(PAGE_SIZE + 1):
            make_article(name=f"Article {index:03d}")
        self.assert_pages(self.url)
        self.assertEqual(len(self.get(self.url).context["recent"]), RECENT_COUNT)
        self.assertEqual(self.get(self.url, page="2").context["recent"], [])


class ArticleFormPins(RegressionCase):
    """Rendered context, one history entry per save, `next` handling, rejected posts and duplicates."""

    new_url = reverse_lazy("manage_article_new")

    def data(self, **fields: object) -> dict[str, object]:
        """A valid article post, with `fields` replacing or adding values."""
        values: dict[str, object] = {"name": "Spawn figure", "category": "figure", "limited_to": "", "description": ""}
        values.update(fields)
        return values

    def test_new_and_edit_pages(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/article_form.html")
        context = response.context
        self.assertEqual(
            (context["article"], context["back_url"], context["piece_count"]), (None, reverse("manage_articles"), 0)
        )
        article = make_article(name="Spawn figure")
        make_collectable(collector=self.manager, article=article)
        back = reverse("manage_articles") + "?q=spawn"
        context = self.get(reverse("manage_article_edit", args=[article.pk]), next=back).context
        self.assertEqual((context["article"], context["back_url"], context["piece_count"]), (article, back, 1))

    def test_create_writes_exactly_one_history_entry(self) -> None:
        self.client.post(self.new_url, self.data())
        article = Article.objects.get()
        self.assertEqual(self.entries(article), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_edit_follows_a_safe_next_and_logs_one_change(self) -> None:
        article = make_article(name="Old")
        back = reverse("manage_articles") + "?category=figure"
        response = self.client.post(reverse("manage_article_edit", args=[article.pk]), self.data(next=back))
        self.assert_redirect(response, back)
        self.assertEqual(self.entries(article), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])
        self.assertEqual(self.messages(response), ["Article saved: Spawn figure"])

    def test_save_continue_keeps_the_given_next(self) -> None:
        back = reverse("manage_articles") + "?q=spawn"
        response = self.client.post(self.new_url, self.data(save_continue="1", next=back))
        self.assert_redirect(response, self.continue_url("manage_article_edit", Article.objects.get().pk, back))

    def test_unsafe_next_on_edit_goes_to_the_list(self) -> None:
        article = make_article()
        response = self.client.post(reverse("manage_article_edit", args=[article.pk]), self.data(next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_articles"))

    def test_invalid_edit_saves_logs_and_announces_nothing(self) -> None:
        article = make_article(name="Spawn figure")
        response = self.client.post(reverse("manage_article_edit", args=[article.pk]), self.data(name=""))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name"})
        article.refresh_from_db()
        self.assertEqual(article.name, "Spawn figure")
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_rejected_edit_header_shows_the_stored_name(self) -> None:
        # The form validates into a copy: the header reads the stored article, not the submitted name.
        article = make_article(name="Spawn figure")
        url = reverse("manage_article_edit", args=[article.pk])
        response = self.client.post(url, self.data(name="Renamed", limited_to="0"))
        self.assertEqual(set(response.context["form"].errors), {"limited_to"})
        self.assertContains(response, '<span class="is-current">Spawn figure</span>', html=True)
        article.refresh_from_db()
        self.assertEqual(article.name, "Spawn figure")

    def test_repeated_names_are_allowed(self) -> None:
        make_article(name="Spawn figure")
        response = self.client.post(self.new_url, self.data())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Article.objects.filter(name="Spawn figure").count(), 2)


class ArticleDeletePins(RegressionCase):
    """Singular "in use" message, unsafe `next`, a single history entry and the image removed on commit."""

    def test_singular_in_use_message(self) -> None:
        article = make_article(name="Spawn figure")
        make_collectable(collector=self.manager, article=article)
        response = self.client.post(reverse("manage_article_delete", args=[article.pk]))
        self.assertEqual(self.messages(response), ["“Spawn figure” cannot be deleted: 1 piece of it is registered."])
        self.assertEqual(self.entries(article), [])

    def test_unsafe_next_goes_to_the_list_with_one_entry(self) -> None:
        article = make_article(name="Spawn pin")
        response = self.client.post(reverse("manage_article_delete", args=[article.pk]), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_articles"))
        self.assertEqual(self.entries(article), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_the_image_file_is_deleted_after_the_commit(self) -> None:
        # Changed on purpose: deleting an article used to leave its image on disk.
        article = make_article(image=image_upload())
        path = article.image.path
        with self.committed():
            self.client.post(reverse("manage_article_delete", args=[article.pk]))
        self.assertFalse(Article.objects.exists())
        self.assertFalse(os.path.exists(path))


# ---------- Brands ----------


class BrandListPins(RegressionCase):
    """Template, context keys, stripped search and pagination."""

    url = reverse_lazy("manage_brands")

    def test_template_and_context_keys(self) -> None:
        self.assert_list_contract(self.url, "manage/brand_list.html", {"page_obj", "elided_page_range", "query"})

    def test_search_is_stripped(self) -> None:
        make_brand(name="Bandai")
        make_brand(name="Funko")
        response = self.get(self.url, q="  ban ")
        self.assertEqual([brand.name for brand in response.context["page_obj"]], ["Bandai"])
        self.assertEqual(response.context["query"], "ban")
        self.assertEqual(list(self.get(self.url, q="nothing").context["page_obj"]), [])

    def test_pagination(self) -> None:
        for index in range(PAGE_SIZE + 1):
            make_brand(name=f"Brand {index:03d}")
        self.assert_pages(self.url)


class BrandFormPins(RegressionCase):
    """Rendered context, one history entry per save, `next` handling and rejected posts."""

    new_url = reverse_lazy("manage_brand_new")

    def test_new_and_edit_pages(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/brand_form.html")
        context = response.context
        self.assertEqual(
            (context["brand"], context["title"], context["line_count"], context["back_url"]),
            (None, "", 0, reverse("manage_brands")),
        )
        brand = make_brand(name="Bandai")
        make_product_line(brand=brand)
        back = reverse("manage_brands") + "?q=ban"
        context = self.get(reverse("manage_brand_edit", args=[brand.pk]), next=back).context
        self.assertEqual(
            (context["brand"], context["title"], context["line_count"], context["back_url"]), (brand, "Bandai", 1, back)
        )

    def test_create_writes_exactly_one_history_entry(self) -> None:
        self.client.post(self.new_url, {"name": "Bandai"})
        self.assertEqual(self.entries(Brand.objects.get()), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_edit_follows_a_safe_next(self) -> None:
        brand = make_brand(name="Bandia")
        back = reverse("manage_brands") + "?q=ban"
        response = self.client.post(reverse("manage_brand_edit", args=[brand.pk]), {"name": "Bandai", "next": back})
        self.assert_redirect(response, back)
        self.assertEqual(self.entries(brand), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])

    def test_save_continue_keeps_the_given_next_and_unsafe_next_is_ignored(self) -> None:
        back = reverse("manage_brands") + "?q=ban"
        response = self.client.post(self.new_url, {"name": "Bandai", "save_continue": "1", "next": back})
        self.assert_redirect(response, self.continue_url("manage_brand_edit", Brand.objects.get().pk, back))
        response = self.client.post(self.new_url, {"name": "Funko", "next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_brands"))

    def test_invalid_post_saves_logs_and_announces_nothing(self) -> None:
        response = self.client.post(self.new_url, {"name": ""})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Brand.objects.exists())
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_renaming_onto_a_taken_name_keeps_the_stored_title(self) -> None:
        make_brand(name="Bandai")
        funko = make_brand(name="Funko")
        response = self.client.post(reverse("manage_brand_edit", args=[funko.pk]), {"name": "BANDAI"})
        self.assertEqual(response.context["form"].errors, {"name": ["A brand with that name already exists."]})
        self.assertEqual(response.context["title"], "Funko")
        self.assertContains(response, '<span class="is-current">Funko</span>', html=True)
        funko.refresh_from_db()
        self.assertEqual(funko.name, "Funko")
        self.assertFalse(LogEntry.objects.exists())


class BrandDeletePins(RegressionCase):
    """Singular "in use" message, unsafe `next` and a single history entry."""

    def test_singular_in_use_message(self) -> None:
        brand = make_brand(name="Bandai")
        make_product_line(brand=brand)
        response = self.client.post(reverse("manage_brand_delete", args=[brand.pk]))
        self.assertEqual(self.messages(response), ["“Bandai” cannot be deleted: it has 1 line."])
        self.assertEqual(self.entries(brand), [])

    def test_unsafe_next_goes_to_the_list_with_one_entry(self) -> None:
        brand = make_brand(name="Funko")
        response = self.client.post(reverse("manage_brand_delete", args=[brand.pk]), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_brands"))
        self.assertEqual(self.entries(brand), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)


# ---------- Product lines ----------


class ProductLineListPins(RegressionCase):
    """Template, context keys (with the brands of the filter), stripped search and pagination."""

    url = reverse_lazy("manage_product_lines")

    def test_template_and_context_keys(self) -> None:
        keys = {"page_obj", "elided_page_range", "query", "brand_filter", "brands"}
        self.assert_list_contract(self.url, "manage/product_line_list.html", keys)

    def test_brands_are_sorted_and_the_brand_filter_is_kept(self) -> None:
        hot_toys = make_brand(name="Hot Toys")
        bandai = make_brand(name="Bandai")
        context = self.get(self.url, brand=str(hot_toys.pk)).context
        self.assertEqual(list(context["brands"]), [bandai, hot_toys])
        self.assertEqual(context["brand_filter"], str(hot_toys.pk))
        self.assertEqual(self.get(self.url, brand="x").context["brand_filter"], "")

    def test_search_is_stripped(self) -> None:
        make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        make_product_line(brand=make_brand(name="Hot Toys"), name="Cosbaby")
        response = self.get(self.url, q=" cosbaby  ")
        self.assertEqual([str(line) for line in response.context["page_obj"]], ["Hot Toys · Cosbaby"])
        self.assertEqual(response.context["query"], "cosbaby")

    def test_pagination(self) -> None:
        brand = make_brand()
        for index in range(PAGE_SIZE + 1):
            make_product_line(brand=brand, name=f"Line {index:03d}")
        self.assert_pages(self.url)


class ProductLineFormPins(RegressionCase):
    """Rendered context, one history entry per save, `next` handling and rejected posts."""

    new_url = reverse_lazy("manage_product_line_new")

    def setUp(self) -> None:
        super().setUp()
        self.bandai = make_brand(name="Bandai")

    def test_new_and_edit_pages(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/product_line_form.html")
        context = response.context
        self.assertEqual(
            (context["line"], context["title"], context["article_count"], context["back_url"]),
            (None, "", 0, reverse("manage_product_lines")),
        )
        line = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        back = reverse("manage_product_lines") + f"?brand={self.bandai.pk}"
        context = self.get(reverse("manage_product_line_edit", args=[line.pk]), next=back).context
        self.assertEqual(
            (context["line"], context["title"], context["back_url"]), (line, "Bandai · Soul of Chogokin", back)
        )

    def test_create_writes_exactly_one_history_entry(self) -> None:
        self.client.post(self.new_url, {"brand": self.bandai.pk, "name": "Soul of Chogokin"})
        line = ProductLine.objects.get()
        self.assertEqual(self.entries(line), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_save_continue_keeps_the_given_next_and_unsafe_next_is_ignored(self) -> None:
        back = reverse("manage_product_lines") + f"?brand={self.bandai.pk}"
        data = {"brand": self.bandai.pk, "name": "Soul of Chogokin", "save_continue": "1", "next": back}
        response = self.client.post(self.new_url, data)
        line = ProductLine.objects.get()
        self.assert_redirect(response, self.continue_url("manage_product_line_edit", line.pk, back))
        url = reverse("manage_product_line_edit", args=[line.pk])
        response = self.client.post(url, {"brand": self.bandai.pk, "name": "Masterpiece", "next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_product_lines"))

    def test_invalid_post_saves_logs_and_announces_nothing(self) -> None:
        line = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        url = reverse("manage_product_line_edit", args=[line.pk])
        response = self.client.post(url, {"brand": self.bandai.pk, "name": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="is-current">Bandai · Soul of Chogokin</span>', html=True)
        line.refresh_from_db()
        self.assertEqual(line.name, "Soul of Chogokin")
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])


class ProductLineDeletePins(RegressionCase):
    """Plural "in use" message, unsafe `next` and a single history entry."""

    def test_plural_in_use_message(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        make_article(line=line)
        make_article(line=line)
        response = self.client.post(reverse("manage_product_line_delete", args=[line.pk]))
        self.assertEqual(
            self.messages(response), ["“Bandai · Soul of Chogokin” cannot be deleted: 2 articles belong to it."]
        )
        self.assertEqual(self.entries(line), [])

    def test_unsafe_next_goes_to_the_list_with_one_entry(self) -> None:
        line = make_product_line()
        response = self.client.post(reverse("manage_product_line_delete", args=[line.pk]), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_product_lines"))
        self.assertEqual(self.entries(line), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)


# ---------- Pieces ----------


class CollectableListPins(RegressionCase):
    """Template, context keys, order, stripped search, an unknown type and pagination."""

    url = reverse_lazy("manage_collectables")

    def setUp(self) -> None:
        super().setUp()
        self.collector = make_user()
        self.figure = make_article(name="Spawn figure")
        self.pin = make_article(name="Venom pin")

    def ids(self, response: HttpResponse) -> list[int]:
        """Ids of the pieces on the listed page."""
        return [piece.pk for piece in response.context["page_obj"]]

    def test_template_and_context_keys(self) -> None:
        keys = {"recent", "page_obj", "elided_page_range", "tabs", "query", "type_filter", "collector_filter"}
        keys |= {"collectors", "article_filter", "article_options"}
        self.assert_list_contract(self.url, "manage/collectable_list.html", keys)

    def test_order_is_article_name_then_trade_date_then_pk(self) -> None:
        may = make_collectable(collector=self.collector, article=self.figure, trade_date=datetime.date(2024, 5, 1))
        january = [
            make_collectable(collector=self.collector, article=self.figure, trade_date=datetime.date(2024, 1, 1))
            for _ in range(2)
        ]
        pin = make_collectable(collector=self.collector, article=self.pin, trade_date=datetime.date(2020, 1, 1))
        expected = [january[0].pk, january[1].pk, may.pk, pin.pk]
        self.assertEqual(self.ids(self.get(self.url)), expected)

    def test_search_is_stripped_and_an_unknown_type_empties_the_list(self) -> None:
        pin = make_collectable(collector=self.collector, article=self.pin)
        make_collectable(collector=self.collector, article=self.figure)
        response = self.get(self.url, q="  venom ")
        self.assertEqual((self.ids(response), response.context["query"]), ([pin.pk], "venom"))
        self.assertEqual(response.context["recent"], [])
        # Current behaviour: the type is not validated, an unknown one matches nothing.
        response = self.get(self.url, tipo="nope")
        self.assertEqual((self.ids(response), response.context["type_filter"]), ([], "nope"))

    def test_collector_filter_hides_the_recent_block(self) -> None:
        make_collectable(collector=self.collector, article=self.pin)
        self.assertEqual(len(self.get(self.url).context["recent"]), 1)
        self.assertEqual(self.get(self.url, collector=str(self.collector.pk)).context["recent"], [])

    def test_pagination_and_no_recent_block_past_the_first_page(self) -> None:
        for _ in range(PAGE_SIZE + 1):
            make_collectable(collector=self.collector, article=self.pin)
        self.assert_pages(self.url)
        self.assertEqual(len(self.get(self.url).context["recent"]), RECENT_COUNT)
        self.assertEqual(self.get(self.url, page="2").context["recent"], [])


class CollectableFormPins(RegressionCase):
    """Rendered context, one history entry per save, `next` handling, rejected posts and duplicates."""

    new_url = reverse_lazy("manage_collectable_new")

    def setUp(self) -> None:
        super().setUp()
        self.collector = make_user()
        self.article = make_article(name="Spawn figure")

    def data(self, **fields: object) -> dict[str, object]:
        """A valid piece post (a purchase of the article by the collector), with `fields` applied."""
        values: dict[str, object] = {
            "collector": self.collector.pk,
            "article": self.article.pk,
            "trade_type": Collectable.TradeChoices.BUYING,
            "trade_date": "2024-05-10",
            "amount": "100.00",
            "valuation": "0",
            "notes": "",
        }
        values.update(fields)
        return values

    def test_new_and_edit_pages(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/collectable_form.html")
        context = response.context
        self.assertEqual((context["piece"], context["back_url"]), (None, reverse("manage_collectables")))
        piece = make_collectable(collector=self.collector, article=self.article)
        back = reverse("manage_collectables") + f"?collector={self.collector.pk}"
        context = self.get(reverse("manage_collectable_edit", args=[piece.pk]), next=back).context
        self.assertEqual((context["piece"], context["back_url"]), (piece, back))

    def test_create_writes_exactly_one_history_entry(self) -> None:
        self.client.post(self.new_url, self.data())
        piece = Collectable.objects.get()
        self.assertEqual(self.entries(piece), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_save_continue_keeps_the_given_next_and_unsafe_next_is_ignored(self) -> None:
        back = reverse("manage_collectables") + "?tipo=buying"
        response = self.client.post(self.new_url, self.data(save_continue="1", next=back))
        piece = Collectable.objects.get()
        self.assert_redirect(response, self.continue_url("manage_collectable_edit", piece.pk, back))
        url = reverse("manage_collectable_edit", args=[piece.pk])
        response = self.client.post(url, self.data(amount="120.00", next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_collectables"))

    def test_invalid_post_saves_logs_and_announces_nothing(self) -> None:
        response = self.client.post(self.new_url, self.data(amount="", article=""))
        self.assertEqual(response.status_code, 200)
        self.assertTrue({"amount", "article"} <= set(response.context["form"].errors))
        self.assertFalse(Collectable.objects.exists())
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_duplicate_piece_message(self) -> None:
        # The participant is set: a NULL one is not covered by the unique constraint.
        shop = make_dealer(owner=self.collector)
        make_collectable(
            collector=self.collector,
            article=self.article,
            participant=shop,
            trade_date=datetime.date(2024, 5, 10),
            amount="100.00",
        )
        response = self.client.post(self.new_url, self.data(participant=shop.pk))
        self.assertEqual(
            response.context["form"].non_field_errors(),
            ["That piece is already registered (same article, date, amount, type and participant)."],
        )

    def test_a_refusal_on_save_is_a_form_error_and_logs_nothing(self) -> None:
        with mock.patch.object(Collectable, "save", side_effect=ValidationError("Refused meanwhile")):
            response = self.client.post(self.new_url, self.data())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].non_field_errors(), ["Refused meanwhile"])
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_rejected_edit_header_shows_the_stored_article(self) -> None:
        # The form validates into a copy: the header reads the stored piece, not the submitted article.
        piece = make_collectable(collector=self.collector, article=self.article)
        other = make_article(name="Venom pin")
        url = reverse("manage_collectable_edit", args=[piece.pk])
        response = self.client.post(url, self.data(article=other.pk, amount="not a number"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="is-current">Spawn figure</span>', html=True)
        piece.refresh_from_db()
        self.assertEqual(piece.article, self.article)


class CollectableDeletePins(RegressionCase):
    """Unsafe `next` and a single history entry."""

    def test_unsafe_next_goes_to_the_list_with_one_entry(self) -> None:
        piece = make_collectable(collector=make_user(), article=make_article(name="Spawn figure"))
        response = self.client.post(reverse("manage_collectable_delete", args=[piece.pk]), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_collectables"))
        self.assertFalse(Collectable.objects.exists())
        self.assertEqual(self.entries(piece), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)
