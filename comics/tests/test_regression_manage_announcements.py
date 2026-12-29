"""Regression pins for the Gestión announcement CRUD before it moves onto the shared helpers of
comics.views.manage_crud. They complement AnnouncementGestionTests in test_notifications (audience
fan-out, edits reaching sent notifications, deletion of notifications, permissions), and only add
what a refactor of the list, save and delete steps could break."""

import datetime

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from comics.models import Announcement, Notification
from comics.roles import ADMINISTRATORS, REVIEWERS

from .factories import make_user
from .manage_regression import PAGE_SIZE, UNSAFE_NEXT, RegressionCase


def make_announcement(title: str = "Maintenance", **fields: object) -> Announcement:
    """An announcement titled `title` (in English), created without notifying anyone."""
    values: dict[str, object] = {"title_en": title, "title_es": f"{title} (es)", "body_en": "Body", "body_es": ""}
    values.update(fields)
    return Announcement.objects.create(**values)


def role_ids(*names: str) -> list[str]:
    """The posted ids of the role groups called `names`."""
    return [str(pk) for pk in Group.objects.filter(name__in=names).values_list("pk", flat=True)]


class AnnouncementCase(RegressionCase):
    """RegressionCase with the post of a valid announcement."""

    def data(self, **fields: object) -> dict[str, object]:
        """A valid post for everyone, with `fields` overriding it."""
        values: dict[str, object] = {
            "title_en": "Maintenance",
            "title_es": "Mantenimiento",
            "body_en": "Tonight.",
            "body_es": "Esta noche.",
            "link": "",
            "audience": "everyone",
        }
        values.update(fields)
        return values


class AnnouncementListPins(AnnouncementCase):
    """Template, context keys, newest first with id tie-break, audience labels, no search, pagination
    and a query count that does not grow with the rows."""

    url = reverse_lazy("manage_announcements")

    def test_template_and_context_keys(self) -> None:
        self.assert_list_contract(self.url, "manage/announcement_list.html", {"page_obj", "elided_page_range"})

    def test_newest_first_then_highest_id(self) -> None:
        now = timezone.now()
        old = make_announcement("Old", created_at=now - datetime.timedelta(days=1))
        first = make_announcement("First", created_at=now)
        second = make_announcement("Second", created_at=now)
        ids = [item.pk for item in self.get(self.url).context["page_obj"]]
        self.assertEqual(ids, [second.pk, first.pk, old.pk])

    def test_rows_carry_their_audience_label_and_stats(self) -> None:
        reader = make_user()
        everyone = make_announcement("For everyone")
        Notification.objects.create(recipient=reader, kind=Notification.Kind.ANNOUNCEMENT, announcement=everyone)
        Notification.objects.create(
            recipient=self.manager, kind=Notification.Kind.ANNOUNCEMENT, announcement=everyone, read_at=timezone.now()
        )
        roles = make_announcement("For roles", audience=Announcement.Audience.ROLES)
        roles.roles.set(Group.objects.filter(name__in=[REVIEWERS, ADMINISTRATORS]))
        rows = {item.title: item for item in self.get(self.url).context["page_obj"]}
        self.assertEqual(rows["For everyone"].audience_label, "Everyone")
        self.assertEqual(rows["For roles"].audience_label, "Administrators, Reviewers")
        self.assertEqual((rows["For everyone"].recipient_count, rows["For everyone"].read_count), (2, 1))
        self.assertEqual((rows["For roles"].recipient_count, rows["For roles"].read_count), (0, 0))

    def test_the_query_string_does_not_search(self) -> None:
        make_announcement("Maintenance")
        make_announcement("Party")
        self.assertEqual(len(self.get(self.url, q="party").context["page_obj"]), 2)

    def test_pagination(self) -> None:
        for index in range(PAGE_SIZE + 1):
            make_announcement(f"News {index:03d}")
        self.assert_pages(self.url)

    def test_queries_do_not_grow_with_the_rows(self) -> None:
        def count() -> int:
            """Queries of one list page."""
            with CaptureQueriesContext(connection) as queries:
                self.get(self.url)
            return len(queries)

        def add(title: str) -> None:
            """A row with roles and an author of its own, the two relations the page reads."""
            row = make_announcement(title, audience=Announcement.Audience.ROLES, created_by=make_user())
            row.roles.set(Group.objects.all())

        add("One")
        few = count()
        for index in range(3):
            add(f"More {index}")
        self.assertEqual(count(), few)


class AnnouncementCreatePins(AnnouncementCase):
    """Rendered context, the count message, one history entry, `next` handling and rejected posts."""

    url = reverse_lazy("manage_announcement_new")

    def test_new_page_context(self) -> None:
        response = self.get(self.url)
        self.assertTemplateUsed(response, "manage/announcement_form.html")
        context = response.context
        self.assertEqual((context["announcement"], context["back_url"]), (None, reverse("manage_announcements")))
        self.assertContains(response, '<span class="is-current">New announcement</span>', html=True)
        self.assertEqual(self.get(self.url, next="/gestion/?x=1").context["back_url"], "/gestion/?x=1")

    def test_create_writes_one_entry_and_the_singular_message(self) -> None:
        response = self.client.post(self.url, self.data())
        self.assert_redirect(response, reverse("manage_announcements"))
        news = Announcement.objects.get()
        self.assertEqual(self.messages(response), ["Announcement sent to 1 user."])
        self.assertEqual(self.entries(news), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)
        self.assertEqual(list(news.notifications.values_list("recipient_id", flat=True)), [self.manager.pk])

    def test_an_audience_without_members_is_sent_to_nobody(self) -> None:
        response = self.client.post(self.url, self.data(audience="roles", roles=role_ids(REVIEWERS)))
        self.assertEqual(self.messages(response), ["Announcement sent to 0 users."])
        self.assertFalse(Notification.objects.exists())

    def test_follows_a_safe_next_and_ignores_save_continue(self) -> None:
        # Current behaviour: creating has no "save and continue", the post goes back to `next`.
        back = reverse("manage_announcements") + "?page=2"
        response = self.client.post(self.url, self.data(next=back, save_continue="1"))
        self.assert_redirect(response, back)
        response = self.client.post(self.url, self.data(next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_announcements"))

    def test_invalid_post_saves_sends_logs_and_announces_nothing(self) -> None:
        response = self.client.post(self.url, self.data(title_en=""))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"title_en"})
        self.assertFalse(Announcement.objects.exists())
        self.assertFalse(Notification.objects.exists())
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])


class AnnouncementEditPins(AnnouncementCase):
    """Rendered context, message, one history entry, `next` handling and the header after a
    rejected post."""

    def setUp(self) -> None:
        super().setUp()
        self.news = make_announcement("Maintenance", audience=Announcement.Audience.ROLES, created_by=self.manager)
        self.news.roles.set(Group.objects.filter(name=REVIEWERS))
        self.url = reverse("manage_announcement_edit", args=[self.news.pk])

    def test_edit_page_context(self) -> None:
        response = self.get(self.url, next="/gestion/?x=1")
        self.assertTemplateUsed(response, "manage/announcement_form.html")
        context = response.context
        self.assertEqual((context["announcement"], context["back_url"]), (self.news, "/gestion/?x=1"))
        self.assertEqual(context["audience_label"], "Reviewers")
        self.assertEqual((context["announcement"].recipient_count, context["announcement"].read_count), (0, 0))
        self.assertContains(response, "Read by 0 of 0 recipients")

    def test_save_writes_one_entry_and_a_message(self) -> None:
        response = self.client.post(self.url, self.data(title_en="Maintenance moved"))
        self.assert_redirect(response, reverse("manage_announcements"))
        self.news.refresh_from_db()
        self.assertEqual(self.news.title_en, "Maintenance moved")
        self.assertEqual(self.messages(response), ["Announcement saved: Maintenance moved"])
        self.assertEqual(self.entries(self.news), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_save_continue_keeps_the_given_next_and_unsafe_next_is_ignored(self) -> None:
        back = reverse("manage_announcements") + "?page=2"
        response = self.client.post(self.url, self.data(save_continue="1", next=back))
        self.assert_redirect(response, self.continue_url("manage_announcement_edit", self.news.pk, back))
        response = self.client.post(self.url, self.data(save_continue="1"))
        default = reverse("manage_announcements")
        self.assert_redirect(response, self.continue_url("manage_announcement_edit", self.news.pk, default))
        response = self.client.post(self.url, self.data(next=UNSAFE_NEXT))
        self.assert_redirect(response, default)

    def test_rejected_post_keeps_the_stored_title_in_the_header(self) -> None:
        response = self.client.post(self.url, self.data(title_en="Renamed", link="https://evil.example/"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"link"})
        self.assertContains(response, '<span class="is-current">Maintenance</span>', html=True)
        self.assertEqual(response.context["announcement"].title, "Maintenance")
        self.news.refresh_from_db()
        self.assertEqual(self.news.title_en, "Maintenance")
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])


class AnnouncementDeletePins(AnnouncementCase):
    """Message, one DELETION entry, `next` handling and missing announcements not found."""

    def test_delete_with_a_safe_next(self) -> None:
        news = make_announcement("Maintenance")
        back = reverse("manage_announcements") + "?page=2"
        response = self.client.post(reverse("manage_announcement_delete", args=[news.pk]), {"next": back})
        self.assert_redirect(response, back)
        self.assertFalse(Announcement.objects.exists())
        self.assertEqual(self.messages(response), ["Announcement deleted: Maintenance"])
        self.assertEqual(self.entries(news), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_or_missing_next_goes_to_the_list(self) -> None:
        for data in ({"next": UNSAFE_NEXT}, {}):
            with self.subTest(data=data):
                news = make_announcement()
                response = self.client.post(reverse("manage_announcement_delete", args=[news.pk]), data)
                self.assert_redirect(response, reverse("manage_announcements"))

    def test_missing_announcements_are_not_found(self) -> None:
        missing = make_announcement().pk + 1000
        edit = reverse("manage_announcement_edit", args=[missing])
        delete = reverse("manage_announcement_delete", args=[missing])
        for method, url in (("get", edit), ("post", edit), ("post", delete)):
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url, self.data()).status_code, 404)
        self.assertFalse(LogEntry.objects.exists())
