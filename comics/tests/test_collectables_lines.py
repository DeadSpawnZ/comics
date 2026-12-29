"""Product lines in the signed-in user's Collectables module: the line and brand filters of the
Collection and Articles pages, the Lines page (progress per line, grouped by brand), the line detail,
the line and code on the article pages and the "Lines" entry of the side nav."""

import re

from django.contrib.auth.models import User
from django.db import connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy

from comics.models import Article, Collectable, ProductLine

from .base import ComiTestCase
from .factories import make_article, make_brand, make_collectable, make_product_line, make_user

BUYING = Collectable.TradeChoices.BUYING
SELLING = Collectable.TradeChoices.SELLING
FIGURE = Article.CategoryChoices.FIGURE
PRINT = Article.CategoryChoices.PRINT


class CollectablesLinesTestCase(ComiTestCase):
    """A signed-in collector, another collector, two brands with three lines (one Bandai line without
    articles) and helpers to buy, sell and count queries."""

    def setUp(self) -> None:
        self.collector = make_user()
        self.other = make_user()
        self.client.force_login(self.collector)
        self.bandai = make_brand(name="Bandai")
        self.hot_toys = make_brand(name="Hot Toys")
        self.chogokin = make_product_line(brand=self.bandai, name="Soul of Chogokin", description="Die-cast robots")
        self.figuarts = make_product_line(brand=self.bandai, name="S.H. Figuarts")
        self.cosbaby = make_product_line(brand=self.hot_toys, name="Cosbaby")
        self.empty = make_product_line(brand=self.bandai, name="Empty line")

    def get(self, url: str, **params: str) -> HttpResponse:
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def queries(self, url: str, **params: str) -> int:
        with CaptureQueriesContext(connection) as captured:
            self.get(url, **params)
        return len(captured)

    def buy(self, article: Article, collector: User | None = None) -> Collectable:
        return make_collectable(collector=collector or self.collector, article=article, trade_type=BUYING)

    def sell(self, purchase: Collectable) -> Collectable:
        return make_collectable(
            collector=purchase.collector, article=purchase.article, trade_type=SELLING, previous_trade=purchase
        )

    def active_nav_links(self, response: HttpResponse) -> list[str]:
        """The hrefs of the side nav links marked as the current page."""
        return re.findall(r'md-side-nav__link is-active"[^>]*?href="([^"]+)"', response.content.decode(), re.S)


class LineFilterMixin:
    """The line and brand filters, shared by the Collection page (pieces) and the Articles page
    (catalogue). Subclasses set `url` and say how to read the names of the listed articles."""

    url: str

    def names(self, **params: str) -> list[str]:
        raise NotImplementedError

    def setUp(self) -> None:
        super().setUp()
        self.mazinger = make_article(name="Mazinger Z", line=self.chogokin, code="GX-01", category=FIGURE)
        self.getter = make_article(name="Getter Robo", line=self.chogokin, code="GX-02", category=PRINT)
        self.goku = make_article(name="Goku", line=self.figuarts, category=FIGURE)
        self.iron_man = make_article(name="Iron Man", line=self.cosbaby, category=FIGURE)
        self.loose = make_article(name="Loose print", category=PRINT)
        self.stock()

    def stock(self) -> None:
        """What the page lists without filters (the Articles page lists the whole catalogue)."""

    def test_line_filter(self) -> None:
        self.assertEqual(self.names(line=str(self.chogokin.pk)), ["Getter Robo", "Mazinger Z"])
        self.assertEqual(self.names(line=str(self.cosbaby.pk)), ["Iron Man"])
        self.assertEqual(self.names(line=str(self.empty.pk)), [])

    def test_brand_filter(self) -> None:
        self.assertEqual(self.names(brand=str(self.bandai.pk)), ["Getter Robo", "Goku", "Mazinger Z"])
        self.assertEqual(self.names(brand=str(self.hot_toys.pk)), ["Iron Man"])
        self.assertEqual(self.names(brand=str(make_brand(name="Funko").pk)), [])

    def test_line_and_brand_combine_with_letter_search_and_category(self) -> None:
        chogokin = str(self.chogokin.pk)
        self.assertEqual(self.names(line=chogokin, letter="M"), ["Mazinger Z"])
        self.assertEqual(self.names(line=chogokin, q="getter"), ["Getter Robo"])
        self.assertEqual(self.names(line=chogokin, category=FIGURE), ["Mazinger Z"])
        self.assertEqual(self.names(brand=str(self.bandai.pk), category=FIGURE), ["Goku", "Mazinger Z"])
        self.assertEqual(self.names(brand=str(self.hot_toys.pk), line=chogokin), [])

    def test_unknown_or_invalid_ids_are_ignored(self) -> None:
        everything = self.names()
        self.assertEqual(len(everything), 5)
        for value in ["abc", "99999", "-1", ""]:
            with self.subTest(value=value):
                response = self.get(self.url, line=value, brand=value)
                self.assertEqual(self.names(line=value, brand=value), everything)
                self.assertIsNone(response.context["selected_line"])
                self.assertIsNone(response.context["selected_brand"])
                self.assertNotContains(response, ">Clear<")

    def test_line_select_is_grouped_by_brand_and_keeps_the_selection(self) -> None:
        response = self.get(self.url, line=str(self.cosbaby.pk))
        html = response.content.decode()
        self.assertEqual(
            response.context["line_options"],
            [
                (
                    "Bandai",
                    [
                        (self.empty.pk, "Empty line"),
                        (self.figuarts.pk, "S.H. Figuarts"),
                        (self.chogokin.pk, "Soul of Chogokin"),
                    ],
                ),
                ("Hot Toys", [(self.cosbaby.pk, "Cosbaby")]),
            ],
        )
        self.assertIn('<optgroup label="Bandai">', html)
        self.assertIn(f'<option value="{self.cosbaby.pk}" selected>Cosbaby</option>', html)
        self.assertIn(f'<option value="{self.chogokin.pk}" >Soul of Chogokin</option>', html)

    def test_brand_filter_is_kept_as_a_hidden_field_and_named(self) -> None:
        response = self.get(self.url, brand=str(self.hot_toys.pk))
        self.assertContains(response, f'<input type="hidden" name="brand" value="{self.hot_toys.pk}">', html=True)
        self.assertContains(response, "Hot Toys")
        self.assertNotContains(self.get(self.url), 'name="brand"')

    def test_clear_resets_search_category_line_and_brand_but_keeps_the_letter(self) -> None:
        self.assertNotContains(self.get(self.url, letter="M"), ">Clear<")
        for params in [{"line": str(self.chogokin.pk)}, {"brand": str(self.bandai.pk)}]:
            with self.subTest(params=params):
                response = self.get(self.url, letter="M", q="z", category=FIGURE, **params)
                self.assertContains(response, '<a class="md-btn md-btn--text" href="?letter=M">Clear</a>', html=True)

    def test_constant_queries_as_lines_and_articles_grow(self) -> None:
        params = {"brand": str(self.bandai.pk), "line": str(self.chogokin.pk)}
        few = self.queries(self.url, **params)
        for number in range(3):
            line = make_product_line(brand=self.bandai, name=f"Extra {number}")
            for _ in range(2):
                article = make_article(line=line, code=f"X-{number}")
                self.buy(article)
            self.buy(make_article(line=self.chogokin, name=f"Mazinger {number}"))
        self.assertEqual(self.queries(self.url, **params), few)


class CollectionLineFilterTests(LineFilterMixin, CollectablesLinesTestCase):
    url = reverse_lazy("collectables")

    def names(self, **params: str) -> list[str]:
        return [piece.article.name for piece in self.get(self.url, **params).context["page_obj"]]

    def stock(self) -> None:
        for article in [self.mazinger, self.getter, self.goku, self.iron_man, self.loose]:
            self.buy(article)

    def test_cards_show_the_code_next_to_the_name(self) -> None:
        response = self.get(self.url)
        self.assertContains(response, 'Mazinger Z <span class="fw-normal">· GX-01</span>', html=True)
        self.assertNotContains(response, 'Goku <span class="fw-normal">')


class ArticleListLineFilterTests(LineFilterMixin, CollectablesLinesTestCase):
    url = reverse_lazy("collectables_articles")

    def names(self, **params: str) -> list[str]:
        return [article.name for article in self.get(self.url, **params).context["page_obj"]]

    def test_rows_show_the_code_next_to_the_name(self) -> None:
        response = self.get(self.url)
        self.assertContains(response, '<span class="md-body-medium">· GX-01</span>', html=True)
        self.assertContains(response, "· GX-", count=2)


class LineListTests(CollectablesLinesTestCase):
    url = reverse_lazy("collectables_lines")

    def groups(self, **params: str) -> list[tuple[str, list[str]]]:
        groups = self.get(self.url, **params).context["groups"]
        return [(brand.name, [line.name for line in lines]) for brand, lines in groups]

    def test_requires_login(self) -> None:
        self.client.logout()
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_only_lines_with_articles_grouped_by_brand(self) -> None:
        make_article(line=self.chogokin)
        make_article(line=self.figuarts)
        make_article(line=self.cosbaby)
        make_article()  # without a line
        self.assertEqual(self.groups(), [("Bandai", ["S.H. Figuarts", "Soul of Chogokin"]), ("Hot Toys", ["Cosbaby"])])
        response = self.get(self.url)
        self.assertContains(response, "3 lines")
        self.assertContains(response, f'href="{self.url}?brand={self.bandai.pk}"')
        self.assertContains(response, f'href="{reverse("collectables_articles")}?brand={self.hot_toys.pk}"')
        self.assertContains(response, reverse("collectables_line_detail", args=[self.chogokin.pk]))
        self.assertNotContains(response, reverse("collectables_line_detail", args=[self.empty.pk]))

    def test_empty_state(self) -> None:
        self.assertContains(self.get(self.url), "There are no lines with articles yet.")

    def test_counts_only_the_articles_the_user_currently_owns(self) -> None:
        twice = make_article(line=self.chogokin)
        self.buy(twice)
        self.buy(twice)  # a duplicate of the same article counts once
        self.sell(self.buy(make_article(line=self.chogokin)))  # sold: no longer owned
        self.buy(make_article(line=self.chogokin), collector=self.other)  # someone else's piece
        make_article(line=self.chogokin)  # never bought
        self.buy(make_article(line=self.cosbaby))
        response = self.get(self.url)
        lines = {line.name: line for _, group in response.context["groups"] for line in group}
        self.assertEqual((lines["Soul of Chogokin"].owned_count, lines["Soul of Chogokin"].article_count), (1, 4))
        self.assertEqual((lines["Cosbaby"].owned_count, lines["Cosbaby"].article_count), (1, 1))
        self.assertContains(response, "You have 1 of 4")
        self.assertContains(response, "You have 1 of 1")
        self.assertContains(response, 'aria-valuenow="25"')
        self.assertContains(response, 'style="width: 100%"')

    def test_brand_narrows_to_one_brand(self) -> None:
        make_article(line=self.chogokin)
        make_article(line=self.cosbaby)
        self.assertEqual(self.groups(brand=str(self.hot_toys.pk)), [("Hot Toys", ["Cosbaby"])])
        self.assertContains(self.get(self.url, brand=str(self.hot_toys.pk)), "All brands")
        self.assertEqual(self.groups(brand="99999"), [])
        # Not a number: ignored, every brand is listed.
        self.assertEqual(len(self.groups(brand="abc")), 2)
        self.assertNotContains(self.get(self.url, brand="abc"), "All brands")

    def test_constant_queries_as_lines_and_articles_grow(self) -> None:
        make_article(line=self.chogokin)
        few = self.queries(self.url)
        for number in range(4):
            line = make_product_line(brand=make_brand(name=f"Brand {number}"), name=f"Line {number}")
            for _ in range(3):
                self.buy(make_article(line=line))
        self.assertEqual(self.queries(self.url), few)


class LineDetailTests(CollectablesLinesTestCase):
    def url(self, line: ProductLine) -> str:
        return reverse("collectables_line_detail", args=[line.pk])

    def test_requires_login(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.get(self.url(self.chogokin)).status_code, 302)

    def test_unknown_line_is_404(self) -> None:
        self.assertEqual(self.client.get(reverse("collectables_line_detail", args=[99999])).status_code, 404)

    def test_shows_brand_name_description_and_articles_by_code_then_name(self) -> None:
        for name, code in [("Getter", "GX-02"), ("Mazinger", "GX-01"), ("Great", "GX-01"), ("Zeta", ""), ("Alpha", "")]:
            make_article(name=name, code=code, line=self.chogokin)
        make_article(name="Goku", line=self.figuarts)
        response = self.get(self.url(self.chogokin))
        self.assertEqual(
            [article.name for article in response.context["articles"]], ["Alpha", "Zeta", "Great", "Mazinger", "Getter"]
        )
        self.assertContains(response, "Soul of Chogokin")
        self.assertContains(response, "Die-cast robots")
        self.assertContains(response, f'href="{reverse("collectables_lines")}?brand={self.bandai.pk}"')
        self.assertContains(response, "<small>GX-02</small>", html=True)
        self.assertNotContains(response, "Goku")

    def test_flags_what_the_user_currently_owns(self) -> None:
        owned = make_article(name="Owned", line=self.chogokin)
        self.buy(owned)
        self.buy(owned)
        sold = make_article(name="Sold", line=self.chogokin)
        self.sell(self.buy(sold))
        others = make_article(name="Others", line=self.chogokin)
        self.buy(others, collector=self.other)
        response = self.get(self.url(self.chogokin))
        flags = {article.name: article.is_owned for article in response.context["articles"]}
        self.assertEqual(flags, {"Owned": True, "Sold": False, "Others": False})
        self.assertEqual((response.context["owned"], response.context["total"]), (1, 3))
        self.assertContains(response, "You have 1 of 3")
        self.assertContains(response, "hunt-card text-decoration-none is-owned", count=1)
        self.assertContains(response, "You own it", count=1)
        detail = reverse("collectables_article_detail", args=[sold.pk])
        self.assertContains(response, f'href="{detail}?next=')

    def test_line_without_articles(self) -> None:
        response = self.get(self.url(self.empty))
        self.assertContains(response, "This line has no articles yet.")
        self.assertContains(response, "You have 0 of 0")

    def test_constant_queries_as_articles_grow(self) -> None:
        self.buy(make_article(line=self.chogokin, code="GX-01"))
        few = self.queries(self.url(self.chogokin))
        for number in range(5):
            article = make_article(line=self.chogokin, code=f"GX-{number + 10}")
            self.buy(article)
            self.sell(self.buy(article))
        self.assertEqual(self.queries(self.url(self.chogokin)), few)


class ArticleDetailLineTests(CollectablesLinesTestCase):
    def test_shows_the_line_and_code(self) -> None:
        article = make_article(name="Mazinger Z", line=self.chogokin, code="GX-01")
        response = self.get(reverse("collectables_article_detail", args=[article.pk]))
        line_url = reverse("collectables_line_detail", args=[self.chogokin.pk])
        self.assertContains(response, "<dt>Line</dt>", html=True)
        self.assertContains(response, f'<dd><a href="{line_url}">Bandai · Soul of Chogokin</a></dd>', html=True)
        self.assertContains(response, "<dt>Code</dt>", html=True)
        self.assertContains(response, "<dd>GX-01</dd>", html=True)

    def test_article_without_line_shows_neither(self) -> None:
        article = make_article(name="Loose print")
        response = self.get(reverse("collectables_article_detail", args=[article.pk]))
        self.assertNotContains(response, "<dt>Line</dt>", html=True)
        self.assertNotContains(response, "<dt>Code</dt>", html=True)


class SideNavTests(CollectablesLinesTestCase):
    def test_lines_entry_is_active_on_the_lines_pages_only(self) -> None:
        article = make_article(line=self.chogokin)
        lines_url = reverse("collectables_lines")
        articles_url = reverse("collectables_articles")
        cases = [
            (lines_url, [lines_url]),
            (reverse("collectables_line_detail", args=[self.chogokin.pk]), [lines_url]),
            (articles_url, [articles_url]),
            (reverse("collectables_article_detail", args=[article.pk]), [articles_url]),
            (reverse("collectables"), [reverse("collectables")]),
        ]
        for url, active in cases:
            with self.subTest(url=url):
                response = self.get(url)
                self.assertEqual(self.active_nav_links(response), active)
                self.assertContains(response, f'href="{lines_url}"')
