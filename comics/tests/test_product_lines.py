"""Product lines of a brand (Brand, ProductLine) that collectable articles can belong to, with their
code inside the line, and their admin."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from comics.models import Article, Brand, ProductLine

from .base import ComiTestCase
from .factories import make_article, make_brand, make_collectable, make_product_line, make_superuser, make_user


class BrandTests(ComiTestCase):
    def test_name_is_unique(self) -> None:
        make_brand(name="Bandai")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Brand.objects.create(name="Bandai")

    def test_ordered_by_name(self) -> None:
        make_brand(name="Hot Toys")
        make_brand(name="Bandai")
        make_brand(name="Funko")
        self.assertEqual(list(Brand.objects.values_list("name", flat=True)), ["Bandai", "Funko", "Hot Toys"])

    def test_str_is_the_name(self) -> None:
        self.assertEqual(str(make_brand(name="Bandai")), "Bandai")

    def test_a_brand_with_lines_cannot_be_deleted(self) -> None:
        line = make_product_line()
        with self.assertRaises(ProtectedError):
            line.brand.delete()
        self.assertTrue(Brand.objects.filter(pk=line.brand_id).exists())

    def test_a_brand_without_lines_can_be_deleted(self) -> None:
        brand = make_brand()
        brand.delete()
        self.assertFalse(Brand.objects.filter(pk=brand.pk).exists())


class ProductLineTests(ComiTestCase):
    def setUp(self) -> None:
        self.bandai = make_brand(name="Bandai")

    def test_name_is_unique_within_a_brand(self) -> None:
        make_product_line(brand=self.bandai, name="Soul of Chogokin")
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductLine.objects.create(brand=self.bandai, name="Soul of Chogokin")

    def test_the_same_name_is_allowed_under_another_brand(self) -> None:
        make_product_line(brand=self.bandai, name="Movie Masterpiece")
        other = make_product_line(brand=make_brand(name="Hot Toys"), name="Movie Masterpiece")
        self.assertEqual(ProductLine.objects.filter(name="Movie Masterpiece").count(), 2)
        other.full_clean()

    def test_full_clean_reports_a_duplicate_name(self) -> None:
        make_product_line(brand=self.bandai, name="Soul of Chogokin")
        with self.assertRaises(ValidationError):
            ProductLine(brand=self.bandai, name="Soul of Chogokin").full_clean()

    def test_ordered_by_brand_then_name(self) -> None:
        hot_toys = make_brand(name="Hot Toys")
        make_product_line(brand=hot_toys, name="Cosbaby")
        make_product_line(brand=self.bandai, name="Soul of Chogokin")
        make_product_line(brand=self.bandai, name="S.H. Figuarts")
        self.assertEqual(
            [str(line) for line in ProductLine.objects.select_related("brand")],
            ["Bandai · S.H. Figuarts", "Bandai · Soul of Chogokin", "Hot Toys · Cosbaby"],
        )

    def test_str_shows_brand_and_name(self) -> None:
        line = make_product_line(brand=self.bandai, name="Soul of Chogokin")
        self.assertEqual(str(line), "Bandai · Soul of Chogokin")

    def test_a_line_with_articles_cannot_be_deleted(self) -> None:
        line = make_product_line(brand=self.bandai)
        make_article(line=line, code="GX-01")
        with self.assertRaises(ProtectedError):
            line.delete()
        self.assertTrue(ProductLine.objects.filter(pk=line.pk).exists())

    def test_a_line_without_articles_can_be_deleted(self) -> None:
        line = make_product_line(brand=self.bandai)
        line.delete()
        self.assertFalse(ProductLine.objects.filter(pk=line.pk).exists())

    def test_articles_of_a_line(self) -> None:
        line = make_product_line(brand=self.bandai)
        first = make_article(line=line, code="GX-01")
        second = make_article(line=line, code="GX-02")
        make_article()
        self.assertCountEqual(line.articles.all(), [first, second])


class ArticleLineTests(ComiTestCase):
    def test_line_and_code_are_optional(self) -> None:
        article = make_article()
        article.full_clean()
        article.refresh_from_db()
        self.assertIsNone(article.line)
        self.assertEqual(article.code, "")

    def test_an_article_keeps_its_line_and_code(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        article = make_article(name="Mazinger Z", line=line, code="GX-01")
        article.full_clean()
        article.refresh_from_db()
        self.assertEqual(article.line, line)
        self.assertEqual(article.code, "GX-01")


class ProductLineAdminTests(ComiTestCase):
    """The Brand, ProductLine and Article admin pages load, and their changelists run the same
    number of queries however many rows they list."""

    def setUp(self) -> None:
        self.client.force_login(make_superuser())
        self.collector = make_user()

    def add_rows(self, count: int) -> None:
        """`count` brands, each with a line holding an article with a piece, plus an article without line."""
        for _ in range(count):
            line = make_product_line()
            make_collectable(collector=self.collector, article=make_article(line=line, code="01"))
            make_article()

    def get(self, url: str, **params: str) -> HttpResponse:
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def queries(self, url: str, **params: str) -> int:
        with CaptureQueriesContext(connection) as captured:
            self.get(url, **params)
        return len(captured)

    def test_changelists_run_a_constant_number_of_queries(self) -> None:
        urls = [
            reverse("admin:comics_brand_changelist"),
            reverse("admin:comics_productline_changelist"),
            reverse("admin:comics_article_changelist"),
        ]
        self.add_rows(2)
        before = {url: self.queries(url) for url in urls}
        self.add_rows(4)
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.queries(url), before[url])

    def test_line_autocomplete_runs_a_constant_number_of_queries(self) -> None:
        url = reverse("admin:autocomplete")
        params = {"app_label": "comics", "model_name": "article", "field_name": "line", "term": ""}
        self.add_rows(2)
        before = self.queries(url, **params)
        self.add_rows(4)
        self.assertEqual(self.queries(url, **params), before)

    def test_line_autocomplete_searches_line_and_brand_names(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        make_product_line(brand=make_brand(name="Hot Toys"), name="Cosbaby")
        url = reverse("admin:autocomplete")
        for term in ["chogokin", "bandai"]:
            with self.subTest(term=term):
                params = {"app_label": "comics", "model_name": "article", "field_name": "line", "term": term}
                results = self.get(url, **params).json()["results"]
                self.assertEqual(results, [{"id": str(line.pk), "text": "Bandai · Soul of Chogokin"}])

    def test_autocompletes_are_ordered(self) -> None:
        hot_toys = make_brand(name="Hot Toys")
        bandai = make_brand(name="Bandai")
        make_product_line(brand=hot_toys, name="Cosbaby")
        make_product_line(brand=bandai, name="Soul of Chogokin")
        make_product_line(brand=bandai, name="S.H. Figuarts")
        url = reverse("admin:autocomplete")
        lines = self.get(url, app_label="comics", model_name="article", field_name="line", term="").json()
        self.assertEqual(
            [row["text"] for row in lines["results"]],
            ["Bandai · S.H. Figuarts", "Bandai · Soul of Chogokin", "Hot Toys · Cosbaby"],
        )
        brands = self.get(url, app_label="comics", model_name="productline", field_name="brand", term="").json()
        self.assertEqual([row["text"] for row in brands["results"]], ["Bandai", "Hot Toys"])

    def test_changelists_show_counts_and_lines(self) -> None:
        line = make_product_line(brand=make_brand(name="Bandai"), name="Soul of Chogokin")
        make_article(name="Mazinger Z", line=line, code="GX-01")
        make_article(name="Great Mazinger", line=line, code="GX-02")
        brands = self.get(reverse("admin:comics_brand_changelist"))
        self.assertEqual(brands.context["cl"].result_list.get(pk=line.brand_id).line_count, 1)
        lines = self.get(reverse("admin:comics_productline_changelist"))
        self.assertEqual(lines.context["cl"].result_list.get(pk=line.pk).article_count, 2)
        articles = self.get(reverse("admin:comics_article_changelist"), line__brand__id__exact=str(line.brand_id))
        self.assertContains(articles, "Bandai · Soul of Chogokin")
        self.assertContains(articles, "GX-01")
        self.assertEqual(articles.context["cl"].result_count, 2)

    def test_add_and_change_pages_load(self) -> None:
        line = make_product_line()
        article = make_article(line=line, code="GX-01")
        for url in [
            reverse("admin:comics_brand_add"),
            reverse("admin:comics_brand_change", args=[line.brand_id]),
            reverse("admin:comics_productline_add"),
            reverse("admin:comics_productline_change", args=[line.pk]),
            reverse("admin:comics_article_add"),
            reverse("admin:comics_article_change", args=[article.pk]),
        ]:
            with self.subTest(url=url):
                self.get(url)

    def test_article_form_saves_line_and_code(self) -> None:
        line = make_product_line()
        response = self.client.post(
            reverse("admin:comics_article_add"),
            {"name": "Mazinger Z", "category": Article.CategoryChoices.FIGURE, "line": line.pk, "code": "GX-01"},
        )
        self.assertEqual(response.status_code, 302)
        article = Article.objects.get(name="Mazinger Z")
        self.assertEqual((article.line, article.code), (line, "GX-01"))
