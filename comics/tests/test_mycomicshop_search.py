"""Importing from a MyComicShop listing: a text search or a results page saved from the browser. The
parser (one partial series per TID), the search download, and the three endpoints that take a `q` or a
`page`: the variants modal, the edition proposal and the new import batch. HTTP is mocked: a listing
must never download a series page."""

import re
from datetime import date
from typing import Any
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.http import HttpResponse
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from comics.catalog_sources import mycomicshop
from comics.catalog_sources.errors import Blocked, InvalidLookup, NotFound, RateLimited
from comics.catalog_sources.http import decode_html
from comics.catalog_sources.mycomicshop import McsSeries, fetch_series, parse_series
from comics.catalog_sources.mycomicshop_listing import ListingLookup, parse_listing, read_listing, search
from comics.catalog_sources.service import load_proposal, mycomicshop_listing
from comics.forms.catalog_lookup import MAX_QUERY_LENGTH, SavedPageField
from comics.models import ImportBatch
from comics.roles import ADMINISTRATORS

from .factories import make_edition, make_editorial, make_publishing, make_user
from .test_catalog_sources import METRON_ISSUE, OPEN_URL, CatalogTestCase, FakeResponse, http_error, json_response
from .test_mycomicshop import BATMAN_SPAWN, CHALLENGE, FIXTURES, NO_RESULTS, TMNT, VAMPIRELLA
from .test_mycomicshop_import import BATMAN_TID, TMNT_TID, VAMPI_TID, page_answer, series_of
from .test_mycomicshop_link import IVID_1A

SPAWN_265 = (FIXTURES / "mycomicshop_search_spawn_265.html").read_bytes()
SPAWN_TID = 153071
IVID_265A, IVID_265B, IVID_SCORPION_A, IVID_SCORPION_B = 37388750, 39415325, 55063167, 45019170
SPAWN_IVIDS = [IVID_265A, IVID_265B, IVID_SCORPION_A, IVID_SCORPION_B]
SEARCH_265 = "https://www.mycomicshop.com/search?q=Spawn+265"
ITEMS = re.compile(rb'<ul class="results-detailed">(.*)</ul>\s*</div>', re.DOTALL)
ONE_LOOKUP = "Give one of these, and only one: the series ID, a search or a saved results page."


def results_page(*items: bytes) -> bytes:
    page = b'<html><body><div id="resultstab"><ul class="results-detailed">%s</ul></div></body></html>'
    return page % b"".join(items)


def items_of(page: bytes) -> bytes:
    """The <li> items of a fixture page."""
    match = ITEMS.search(page)
    assert match is not None
    return match.group(1)


def saved(body: bytes = SPAWN_265) -> SimpleUploadedFile:
    return SimpleUploadedFile("Spawn comic books issue 265.html", body, content_type="text/html")


def simple_item(ivid: int, label: str = "1A", title: str = "Spawn (1992 Image)", tid: int | None = SPAWN_TID) -> bytes:
    name = f'<a href="/search?TID={tid}">{title}</a>' if tid else title
    return (
        f'<li class="issue"><a name="{ivid}"></a><div class="othercol"><div class="othercolleft"><div class="title">'
        f'{name} <span class="issuenum"><strong>#{label}</strong></span></div></div></div></li>'
    ).encode()


def ivids_of(series: McsSeries) -> list[int]:
    return [variant.ivid for variant in series.variants]


class ParseListingTests(CatalogTestCase):
    def test_the_saved_search_is_one_partial_series(self) -> None:
        [series] = parse_listing(SPAWN_265.decode())
        self.assertEqual(
            (series.tid, series.title, series.year, series.publisher_short, series.publisher, series.partial),
            (SPAWN_TID, "Spawn", 1992, "Image", "Image", True),
        )
        self.assertEqual(
            [(variant.ivid, variant.label, variant.number, variant.cover_date) for variant in series.variants],
            [
                (IVID_265A, "265A", "265", date(2016, 8, 1)),
                (IVID_265B, "265B", "265", date(2016, 8, 1)),
                (IVID_SCORPION_A, "265SCORPION.A", "265", date(2016, 8, 1)),
                (IVID_SCORPION_B, "265SCORPION.B", "265", date(2016, 8, 1)),
            ],
        )
        # The browser rewrites the <img> to a local file: the cover comes from the link around it.
        self.assertEqual(series.variants[0].cover_url, "https://media.mycomicshop.com/n_iv/600/3635084.jpg")
        self.assertEqual(series.variants[3].cover_url, "")

    def test_one_series_per_tid_in_page_order_read_on_its_own(self) -> None:
        # The items are interleaved: Batman first and last. Every series has a number 1.
        batman = re.findall(rb'<li class="issue">.*?</li>(?=\s*(?:<li class="issue">|$))', items_of(BATMAN_SPAWN), re.S)
        self.assertEqual(len(batman), 6)
        page = results_page(*batman[:2], items_of(VAMPIRELLA), items_of(TMNT), *batman[2:])
        listing = parse_listing(decode_html(page))
        self.assertEqual([series.tid for series in listing], [BATMAN_TID, VAMPI_TID, TMNT_TID])
        for series in listing:
            with self.subTest(tid=series.tid):
                alone = series_of(series.tid or 0)
                # Also the names read with the help of the siblings: those of the other series do not count.
                self.assertEqual(series.variants, alone.variants)
                self.assertEqual(
                    (series.title, series.year, series.publisher), (alone.title, alone.year, alone.publisher)
                )
                self.assertTrue(series.partial)
                self.assertFalse(alone.partial)

    def test_items_without_a_series_link_are_grouped_by_title(self) -> None:
        page = results_page(
            simple_item(1), simple_item(2, title="Spawn (2020 Other)", tid=None), simple_item(3), simple_item(2)
        )
        listing = parse_listing(page.decode())
        self.assertEqual(
            [(series.tid, series.title, series.year, ivids_of(series)) for series in listing],
            [(SPAWN_TID, "Spawn", 1992, [1, 3]), (None, "Spawn", 2020, [2])],  # the repeated IVID counts once
        )

    def test_ids_comi_cannot_store_are_ignored(self) -> None:
        page = results_page(simple_item(2**31), simple_item(5, tid=2**31))
        [series] = parse_listing(page.decode())
        self.assertEqual((series.tid, ivids_of(series)), (None, [5]))

    def test_a_series_page_is_not_partial(self) -> None:
        self.assertFalse(parse_series(decode_html(BATMAN_SPAWN)).partial)


class SearchTests(CatalogTestCase):
    def test_posts_the_query_in_the_url_then_caches_ignoring_case(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url:
            listing = search("Spawn 265")
            again = search("spawn 265")
        self.assertEqual(again, listing)
        self.assertEqual(open_url.call_count, 1)
        request = open_url.call_args.args[1]
        self.assertEqual((request.full_url, request.get_method()), (SEARCH_265, "POST"))
        self.assertTrue(request.get_header("User-agent").startswith("Comi/"))

    def test_the_query_is_encoded(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url:
            search("Niño & TID=5 #1")
        self.assertEqual(
            open_url.call_args.args[1].full_url,
            "https://www.mycomicshop.com/search?q=Ni%C3%B1o+%26+TID%3D5+%231",
        )

    def test_no_results_and_blocked_are_not_cached(self) -> None:
        answers: list[tuple[Any, type[Exception]]] = [
            (FakeResponse(NO_RESULTS), NotFound),
            (FakeResponse(CHALLENGE), Blocked),
            (http_error(SEARCH_265, 401), Blocked),
            (http_error(SEARCH_265, 403), Blocked),
            (http_error(SEARCH_265, 404), NotFound),
        ]
        for answer, error in answers:
            with (
                self.subTest(error=error.__name__),
                mock.patch(OPEN_URL, side_effect=[answer]) as open_url,
                self.assertRaises(error) as raised,
            ):
                search("Spawn 265")
            self.assertEqual(open_url.call_count, 1)
            if error is NotFound:
                self.assertEqual(str(raised.exception), "MyComicShop has no results for “Spawn 265”.")

    def test_shares_the_throttle_of_the_series(self) -> None:
        with (
            mock.patch.object(mycomicshop, "REQUESTS_PER_MINUTE", 1),
            mock.patch(OPEN_URL, side_effect=page_answer) as open_url,
        ):
            fetch_series(TMNT_TID)
            with self.assertRaises(RateLimited):
                search("Spawn 265")
        self.assertEqual(open_url.call_count, 1)

    def test_a_listing_is_a_search_or_a_page(self) -> None:
        for values in ({}, {"query": "Spawn", "page": "<html>"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                ListingLookup(**values)

    def test_a_page_is_neither_requested_nor_cached(self) -> None:
        with (
            mock.patch(OPEN_URL) as open_url,
            mock.patch("comics.catalog_sources.mycomicshop_listing.cache") as cache,
        ):
            read_listing(ListingLookup(page=SPAWN_265.decode()))
            for page in ("not html", CHALLENGE.decode(), NO_RESULTS.decode()):
                with self.subTest(page=page), self.assertRaises(InvalidLookup):
                    read_listing(ListingLookup(page=page))
        open_url.assert_not_called()
        self.assertEqual(cache.mock_calls, [])


class ProposalTests(CatalogTestCase):
    def test_the_start_of_the_series_stays_unknown(self) -> None:
        lookups = {"search": ListingLookup(query="Spawn 265"), "page": ListingLookup(page=SPAWN_265.decode())}
        for name, lookup in lookups.items():
            with (
                self.subTest(lookup=name),
                mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url,
            ):
                proposal = load_proposal("mycomicshop", IVID_265A, SPAWN_TID, lookup)
                self.assertLessEqual(open_url.call_count, 1 if lookup.query else 0)
                for call in open_url.call_args_list:
                    self.assertEqual(call.args[1].full_url, SEARCH_265)
                assert proposal.new_publishing is not None
                # January 1 of the series' year with its warning, not the month of issue 265.
                self.assertEqual(proposal.new_publishing.date, "1992-01-01")
                self.assertIn("The first issue's date is unknown", " ".join(proposal.new_publishing.warnings))
                self.assertEqual(proposal.new_publishing.mycomicshop_series_id, SPAWN_TID)
                self.assertEqual((proposal.edition["number"], proposal.edition["variant"]), ("265", "A"))
                self.assertEqual(proposal.source_url, f"https://www.mycomicshop.com/search?TID=153071#{IVID_265A}")

    def test_the_series_is_optional_but_must_match(self) -> None:
        lookup = ListingLookup(page=SPAWN_265.decode())
        self.assertEqual(load_proposal("mycomicshop", IVID_265B, None, lookup).source_id, IVID_265B)
        with self.assertRaisesMessage(NotFound, "The MyComicShop results do not list the series 5."):
            load_proposal("mycomicshop", IVID_265B, 5, lookup)
        with self.assertRaisesMessage(NotFound, "MyComicShop has no issue with the id 9."):
            load_proposal("mycomicshop", 9, None, lookup)


class ListingEndpointTestCase(CatalogTestCase):
    url_name = ""

    def setUp(self) -> None:
        super().setUp()
        self.url = reverse(self.url_name)
        self.user = make_user(role=ADMINISTRATORS)
        self.client.force_login(self.user)

    def assert_error(self, response: HttpResponse, status: int, message: str) -> None:
        self.assertEqual((response.status_code, response.json()), (status, {"error": message}))

    def assert_blocked(self, response: HttpResponse, url: str) -> None:
        self.assertEqual(response.status_code, 504)
        body = response.json()
        self.assertEqual((body["blocked"], body["url"]), (True, url))
        self.assertIn("save it as HTML and upload it", body["error"])


class SeriesEndpointTests(ListingEndpointTestCase):
    url_name = "manage_catalog_mycomicshop_series"

    def test_permissions_and_csrf(self) -> None:
        self.client.logout()
        self.assertEqual(self.client.post(self.url, {"page": saved()}).status_code, 302)
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url, {"page": saved()}).status_code, 403)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url, {"page": saved()}).status_code, 403)

    def test_a_search(self) -> None:
        publishing = make_publishing(
            publishing_title="Spawn", year=1992, language="en", editorials=[make_editorial(name="Image")]
        )
        owner = make_edition(publishing=publishing, number="265", variant="A", mycomicshop_id=IVID_265A)
        probable = make_edition(publishing=publishing, number="265", variant="B")
        with mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url:
            response = self.client.get(self.url, {"q": "  Spawn \t 265 "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([call.args[1].full_url for call in open_url.call_args_list], [SEARCH_265])
        data = response.json()
        self.assertEqual((data["query"], data["url"], len(data["groups"])), ("Spawn 265", SEARCH_265, 1))
        [group] = data["groups"]
        self.assertEqual(
            group["series"],
            {
                "tid": SPAWN_TID,
                "title": "Spawn",
                "year": 1992,
                "publisher": "Image",
                "url": "https://www.mycomicshop.com/search?TID=153071",
                "publishing": {"id": publishing.pk, "label": publishing.select_label},
            },
        )
        self.assertEqual([issue["number"] for issue in group["issues"]], ["265"])
        variants = group["issues"][0]["variants"]
        self.assertEqual([variant["ivid"] for variant in variants], SPAWN_IVIDS)
        self.assertEqual(variants[0]["existing"]["id"], owner.pk)
        self.assertEqual([item["id"] for item in variants[1]["probable"]], [probable.pk])

    def test_a_saved_page_with_several_series(self) -> None:
        body = results_page(items_of(TMNT), items_of(SPAWN_265), simple_item(7, title="Unlinked (2001)", tid=None))
        with mock.patch(OPEN_URL) as open_url:
            response = self.client.post(self.url, {"page": saved(body)})
        open_url.assert_not_called()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual((data["query"], data["url"]), ("", ""))
        self.assertEqual(
            [(group["series"]["tid"], group["series"]["title"], group["series"]["url"]) for group in data["groups"]],
            [
                (
                    TMNT_TID,
                    "Teenage Mutant Ninja Turtles vs. Street Fighter",
                    f"https://www.mycomicshop.com/search?TID={TMNT_TID}",
                ),
                (SPAWN_TID, "Spawn", "https://www.mycomicshop.com/search?TID=153071"),
                (None, "Unlinked", ""),
            ],
        )
        self.assertEqual([issue["number"] for issue in data["groups"][0]["issues"]], ["1", "3", "4"])

    def test_exactly_one_lookup(self) -> None:
        requests: list[tuple[str, dict[str, Any], str]] = [
            ("get", {}, ONE_LOOKUP),
            ("get", {"id": "5", "q": "Spawn"}, ONE_LOOKUP),
            ("post", {}, ONE_LOOKUP),
            ("post", {"id": "5", "page": saved()}, ONE_LOOKUP),
            ("post", {"q": "Spawn", "page": saved()}, ONE_LOOKUP),
            ("get", {"q": "   "}, "Enter the text to search for."),
            ("get", {"id": "5", "q": ""}, "Enter the text to search for."),
        ]
        with mock.patch(OPEN_URL) as open_url:
            for method, data, message in requests:
                with self.subTest(method=method, data=data):
                    self.assert_error(getattr(self.client, method)(self.url, data), 400, message)
            too_long = self.client.get(self.url, {"q": "x" * (MAX_QUERY_LENGTH + 1)})
            self.assertEqual(too_long.status_code, 400)
            # Only a page is asked for by POST.
            self.assertEqual(self.client.post(self.url, {"q": "Spawn"}).status_code, 405)
        open_url.assert_not_called()

    def test_unusable_files(self) -> None:
        no_results = (
            "The file has no MyComicShop results. Save the results page from your browser as HTML and upload it."
        )
        for body in (b"\x89PNG\r\n\x1a\n\x00\xff", CHALLENGE, NO_RESULTS):
            with self.subTest(body=body[:10]):
                self.assert_error(self.client.post(self.url, {"page": saved(body)}), 400, no_results)
        self.assertEqual(self.client.post(self.url, {"page": saved(b"")}).status_code, 400)
        with mock.patch.object(SavedPageField, "MAX_BYTES", 1024):
            response = self.client.post(self.url, {"page": saved()})
        self.assertEqual(response.status_code, 400)
        self.assertIn("The saved page is too large", response.json()["error"])

    def test_blocked_says_which_page_to_save(self) -> None:
        cases: list[tuple[dict[str, str], str]] = [
            ({"q": "Spawn 265"}, SEARCH_265),
            ({"id": "153071"}, "https://www.mycomicshop.com/search?TID=153071"),
        ]
        for params, url in cases:
            for answer in (FakeResponse(CHALLENGE), http_error(url, 403)):
                with self.subTest(params=params), mock.patch(OPEN_URL, side_effect=[answer]):
                    self.assert_blocked(self.client.get(self.url, params), url)

    def test_other_errors_are_not_blocked(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(NO_RESULTS)):
            response = self.client.get(self.url, {"q": "Spawn 265"})
        self.assert_error(response, 404, "MyComicShop has no results for “Spawn 265”.")

    def test_queries_do_not_grow_with_the_variants(self) -> None:
        counts = []
        for size in (1, 12):
            page = results_page(*(simple_item(number, label=f"{number}A") for number in range(1, size + 1)))
            with CaptureQueriesContext(connection) as queries:
                mycomicshop_listing(ListingLookup(page=page.decode()))
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])


class LookupEndpointTests(ListingEndpointTestCase):
    url_name = "manage_catalog_lookup"

    def params(self, **changes: Any) -> dict[str, Any]:
        return {"source": "mycomicshop", "id": str(IVID_265A), **changes}

    def test_permissions_and_csrf(self) -> None:
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url, self.params(page=saved())).status_code, 403)
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url, self.params(page=saved())).status_code, 403)

    def test_from_a_search_and_from_a_page(self) -> None:
        for series in ({}, {"series": str(SPAWN_TID)}):
            with self.subTest(series=series):
                with mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url:
                    searched = self.client.get(self.url, self.params(q="Spawn 265", **series))
                for call in open_url.call_args_list:
                    self.assertEqual(call.args[1].full_url, SEARCH_265)
                with mock.patch(OPEN_URL) as open_url:
                    uploaded = self.client.post(self.url, self.params(page=saved(), **series))
                open_url.assert_not_called()
                self.assertEqual((searched.status_code, uploaded.status_code), (200, 200))
                self.assertEqual(searched.json(), uploaded.json())
                self.assertEqual(searched.json()["proposal"]["source_id"], IVID_265A)

    def test_invalid_requests(self) -> None:
        with mock.patch(OPEN_URL) as open_url:
            both = self.client.post(self.url, self.params(q="Spawn", page=saved()))
            self.assert_error(both, 400, ONE_LOOKUP)
            self.assert_error(self.client.get(self.url, self.params()), 400, "MyComicShop also needs the series id.")
            self.assertEqual(self.client.get(self.url, self.params(q="Spawn", series="abc")).status_code, 400)
            self.assertEqual(self.client.post(self.url, self.params(series=str(SPAWN_TID))).status_code, 405)
        open_url.assert_not_called()

    def test_blocked(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(CHALLENGE)):
            self.assert_blocked(self.client.get(self.url, self.params(q="Spawn 265")), SEARCH_265)

    def test_metron_ignores_the_listing(self) -> None:
        for query in ("", "Spawn 265", "x" * 300):
            with self.subTest(query=query), mock.patch(OPEN_URL, return_value=json_response(METRON_ISSUE)):
                response = self.client.get(self.url, {"source": "metron", "id": "15439", "q": query})
                self.assertEqual(response.status_code, 200)


class BatchEndpointTests(ListingEndpointTestCase):
    url_name = "manage_import_batch_new"

    def params(self, **changes: Any) -> dict[str, Any]:
        return {"tid": str(SPAWN_TID), "ivids": [str(IVID_SCORPION_B), str(IVID_265A)], **changes}

    def assert_spawn_batch(self, response: HttpResponse) -> None:
        self.assertEqual(response.status_code, 200)
        batch = ImportBatch.objects.get()
        self.assertEqual(response.json(), {"url": reverse("manage_import_batch", args=[batch.pk])})
        self.assertEqual((batch.series_id, batch.series_title, batch.series_year), (SPAWN_TID, "Spawn", 1992))
        self.assertEqual([number.number for number in batch.numbers.all()], ["265"])
        self.assertEqual([row.ivid for row in batch.rows.all()], [IVID_265A, IVID_SCORPION_B])  # page order

    def test_permissions_and_csrf(self) -> None:
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url, self.params(page=saved())).status_code, 403)
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(self.url, self.params(page=saved())).status_code, 403)
        self.assertFalse(ImportBatch.objects.exists())

    def test_from_a_search(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(SPAWN_265)) as open_url:
            response = self.client.post(self.url, self.params(q="Spawn 265"))
        self.assertEqual([call.args[1].full_url for call in open_url.call_args_list], [SEARCH_265])
        self.assert_spawn_batch(response)

    def test_from_a_page_of_several_series(self) -> None:
        body = results_page(items_of(BATMAN_SPAWN), items_of(SPAWN_265))
        with mock.patch(OPEN_URL) as open_url:
            response = self.client.post(self.url, self.params(page=saved(body)))
            self.assert_spawn_batch(response)
            # One series per batch: Batman Spawn's 1A is on the page, but in another group.
            mixed = self.client.post(self.url, self.params(ivids=[str(IVID_265B), str(IVID_1A)], page=saved(body)))
        open_url.assert_not_called()
        self.assert_error(mixed, 404, f"MyComicShop has no issue with the id {IVID_1A} in the series {SPAWN_TID}.")
        self.assertEqual(ImportBatch.objects.count(), 1)

    def test_rejected(self) -> None:
        cases: list[tuple[dict[str, Any], int, str]] = [
            (self.params(q="Spawn", page=saved()), 400, ONE_LOOKUP),
            (self.params(q=" "), 400, "Enter the text to search for."),
            (self.params(tid="5", page=saved()), 404, "The MyComicShop results do not list the series 5."),
            (self.params(tid="", page=saved()), 400, "The MyComicShop series is missing."),
        ]
        with mock.patch(OPEN_URL) as open_url:
            for data, status, message in cases:
                with self.subTest(message=message):
                    self.assert_error(self.client.post(self.url, data), status, message)
        open_url.assert_not_called()
        self.assertFalse(ImportBatch.objects.exists())

    def test_blocked(self) -> None:
        with mock.patch(OPEN_URL, return_value=FakeResponse(CHALLENGE)):
            self.assert_blocked(self.client.post(self.url, self.params(q="Spawn 265")), SEARCH_265)
