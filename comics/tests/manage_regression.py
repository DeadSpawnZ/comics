"""Shared setup of the Gestión CRUD regression tests.

Not a test module (its name does not match test*.py), so the runner does not collect it. Page size
and recent count are literal values on purpose: the refactor moves their constants to another
module, and these tests must pin the values, not follow the constants."""

from urllib.parse import urlencode

from django.contrib.admin.models import LogEntry
from django.contrib.messages import get_messages
from django.db.models import Model
from django.http import HttpResponse
from django.urls import reverse

from comics.roles import ADMINISTRATORS

from .base import ComiTestCase
from .factories import make_user

PAGE_SIZE = 25
RECENT_COUNT = 10
UNSAFE_NEXT = "https://evil.example/"


class RegressionCase(ComiTestCase):
    """A signed-in Gestión user and helpers to read responses, messages, history and list pages."""

    def setUp(self) -> None:
        self.manager = make_user(role=ADMINISTRATORS)
        self.client.force_login(self.manager)

    def get(self, url: str, **params: str) -> HttpResponse:
        """GET `url` with `params` as its query string, asserting a 200."""
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        return response

    def messages(self, response: HttpResponse) -> list[str]:
        """The flash messages queued by the request of `response`, as text."""
        return [str(message) for message in get_messages(response.wsgi_request)]

    def entries(self, obj: Model) -> list[tuple[int, str, int]]:
        """(action flag, change message, user id) of every history entry of `obj`."""
        rows = LogEntry.objects.filter(object_id=str(obj.pk), content_type__model=obj._meta.model_name)
        return list(rows.order_by("pk").values_list("action_flag", "change_message", "user_id"))

    def assert_list_contract(self, url: str, template: str, keys: set[str]) -> None:
        """The list renders `template` with every context key its templates read."""
        response = self.get(url)
        self.assertTemplateUsed(response, template)
        self.assertTrue(keys <= set(response.context.keys()), keys - set(response.context.keys()))

    def assert_pages(self, url: str) -> None:
        """With PAGE_SIZE + 1 rows: two pages, a page past the end shows the last one and a malformed
        page the first one."""
        response = self.get(url)
        first = response.context
        self.assertEqual(first["page_obj"].paginator.per_page, PAGE_SIZE)
        self.assertEqual(len(first["page_obj"]), PAGE_SIZE)
        # elided_page_range is a generator the template consumed: pin what it rendered.
        current = '<span class="md-paginator__page is-current" aria-current="page">1</span>'
        self.assertContains(response, current, html=True)
        self.assertContains(response, '<a class="md-paginator__page" href="?page=2">2</a>', html=True)
        self.assertEqual(len(self.get(url, page="2").context["page_obj"]), 1)
        for page, number in (("99", 2), ("0", 2), ("abc", 1), ("", 1)):
            with self.subTest(page=page):
                self.assertEqual(self.get(url, page=page).context["page_obj"].number, number)

    def assert_redirect(self, response: HttpResponse, url: str) -> None:
        """`response` redirects to `url` (the target is not fetched)."""
        self.assertRedirects(response, url, fetch_redirect_response=False)

    def continue_url(self, url_name: str, pk: int, back: str) -> str:
        """The edit page `url_name` of `pk` with `back` as its `next`, as "Save and continue" opens it."""
        return f"{reverse(url_name, args=[pk])}?{urlencode({'next': back})}"
