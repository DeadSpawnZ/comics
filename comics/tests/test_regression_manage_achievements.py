"""Regression pins for the Gestión CRUDs of achievements and achievement categories before they move
onto the shared helpers of comics.views.manage_crud. They complement test_achievements,
test_achievement_categories, test_generic_achievements and test_medals, which already pin the rules,
levels, windows, re-evaluations, code generation, medallions and permissions for signed-in users, and
only add what a refactor of the list, save and delete steps could break."""

from urllib.parse import urlencode

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.core.files.storage import default_storage
from django.urls import reverse, reverse_lazy

from comics.achievements.catalogue import BUILTIN_CODES, CATEGORIES
from comics.achievements.medals import Rim, medal_for
from comics.models import Achievement, AchievementCategory, UserAchievement

from .factories import image_upload, make_achievement, make_category, make_user
from .manage_regression import UNSAFE_NEXT, RegressionCase
from .test_achievements import achievement
from .test_generic_achievements import christmas

CATEGORY_ICON = "/static/achievements/_category.svg"
HAS_ACHIEVEMENTS = "It has achievements: move them to another category first."
BUILT_IN = "Built-in achievements cannot be deleted: disable it instead."
EARNED = "Someone has already earned it, so it cannot be deleted: disable it instead."


# ---------- Categories ----------


class CategoryCase(RegressionCase):
    """RegressionCase with an empty category and the post of a valid one."""

    def setUp(self) -> None:
        super().setUp()
        self.golden = make_category(name_en="Golden age", name_es="Edad de oro", display_order=70)

    def data(self, **fields: str) -> dict[str, str]:
        """A valid category post, with `fields` overriding it."""
        values = {"name_en": "Special events", "name_es": "Eventos especiales", "display_order": "60"}
        values.update({"is_enabled": "on", **fields})
        return values

    def edit_url(self, category: AchievementCategory) -> str:
        """The edit page of `category`."""
        return reverse("manage_achievement_category_edit", args=[category.pk])


class CategoryListPins(CategoryCase):
    """Template, context key, order by display order then code, medallions and no pagination."""

    url = reverse_lazy("manage_achievement_categories")

    def test_template_and_context_keys(self) -> None:
        self.assert_list_contract(self.url, "manage/achievement_category_list.html", {"categories"})

    def test_order_ties_break_by_code_and_the_list_is_never_paginated(self) -> None:
        make_category(code="bbb", display_order=1)
        make_category(code="aaa", display_order=1)
        for index in range(26):
            make_category(code=f"extra{index:02d}", display_order=200)
        categories = self.get(self.url).context["categories"]
        self.assertEqual(len(categories), len(CATEGORIES) + 29)
        self.assertEqual([category.code for category in categories[:3]], ["aaa", "bbb", "collection"])

    def test_rows_carry_their_medallion_and_count(self) -> None:
        rows = {category.code: category for category in self.get(self.url).context["categories"]}
        golden = rows[self.golden.code]
        self.assertEqual((golden.medallion_url, golden.achievement_count), (CATEGORY_ICON, 0))


class CategoryFormPins(CategoryCase):
    """Rendered context, messages, one history entry per save, `next` handling and rejected posts."""

    new_url = reverse_lazy("manage_achievement_category_new")

    def test_new_page_context(self) -> None:
        response = self.get(self.new_url)
        self.assertTemplateUsed(response, "manage/achievement_category_form.html")
        context = response.context
        rendered = (context["category"], context["back_url"], context["medallion_url"], context["deletion_blocker"])
        self.assertEqual(rendered, (None, reverse("manage_achievement_categories"), None, None))
        self.assertContains(response, '<span class="is-current">New category</span>', html=True)

    def test_edit_page_context(self) -> None:
        context = self.get(self.edit_url(self.golden), next="/gestion/?x=1").context
        self.assertEqual((context["category"], context["back_url"]), (self.golden, "/gestion/?x=1"))
        self.assertEqual((context["medallion_url"], context["deletion_blocker"]), (CATEGORY_ICON, None))
        sagas = AchievementCategory.objects.get(code="sagas")
        self.assertEqual(self.get(self.edit_url(sagas)).context["deletion_blocker"], HAS_ACHIEVEMENTS)

    def test_create_writes_one_entry_and_a_message(self) -> None:
        response = self.client.post(self.new_url, self.data())
        self.assert_redirect(response, reverse("manage_achievement_categories"))
        created = AchievementCategory.objects.get(code="g_special_events")
        self.assertEqual(self.messages(response), ["Category created: Special events"])
        self.assertEqual(self.entries(created), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_create_with_save_continue_opens_the_edit_page_with_the_next(self) -> None:
        back = reverse("manage_achievement_categories") + "?x=1"
        response = self.client.post(self.new_url, self.data(save_continue="1", next=back))
        created = AchievementCategory.objects.get(code="g_special_events")
        self.assert_redirect(response, self.continue_url("manage_achievement_category_edit", created.pk, back))

    def test_edit_writes_one_entry_and_follows_a_safe_next(self) -> None:
        back = reverse("manage_home")
        response = self.client.post(self.edit_url(self.golden), self.data(name_en="Silver age", next=back))
        self.assert_redirect(response, back)
        self.golden.refresh_from_db()
        self.assertEqual(self.golden.name_en, "Silver age")
        self.assertEqual(self.messages(response), ["Category saved: Silver age"])
        self.assertEqual(self.entries(self.golden), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_next_and_save_continue_without_next(self) -> None:
        url, default = self.edit_url(self.golden), reverse("manage_achievement_categories")
        self.assert_redirect(self.client.post(url, self.data(next=UNSAFE_NEXT)), default)
        response = self.client.post(url, self.data(save_continue="1"))
        self.assert_redirect(response, self.continue_url("manage_achievement_category_edit", self.golden.pk, default))

    def test_rejected_edit_keeps_the_stored_name_and_logs_nothing(self) -> None:
        response = self.client.post(self.edit_url(self.golden), self.data(name_en="Renamed", display_order="-1"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"display_order"})
        self.assertContains(response, '<span class="is-current">Golden age</span>', html=True)
        self.golden.refresh_from_db()
        self.assertEqual(self.golden.name_en, "Golden age")
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])


class CategoryDeletePins(CategoryCase):
    """POST only, messages, one DELETION entry, `next` handling and the refused delete."""

    def delete_url(self, category: AchievementCategory) -> str:
        """The delete endpoint of `category`."""
        return reverse("manage_achievement_category_delete", args=[category.pk])

    def test_get_is_not_allowed(self) -> None:
        self.assertEqual(self.client.get(self.delete_url(self.golden)).status_code, 405)
        self.assertTrue(AchievementCategory.objects.filter(pk=self.golden.pk).exists())

    def test_delete_with_a_safe_next(self) -> None:
        back = reverse("manage_achievement_categories") + "?x=1"
        response = self.client.post(self.delete_url(self.golden), {"next": back})
        self.assert_redirect(response, back)
        self.assertFalse(AchievementCategory.objects.filter(pk=self.golden.pk).exists())
        self.assertEqual(self.messages(response), ["Category deleted: Golden age"])
        self.assertEqual(self.entries(self.golden), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_next_goes_to_the_list(self) -> None:
        response = self.client.post(self.delete_url(self.golden), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_achievement_categories"))

    def test_a_category_with_achievements_goes_back_to_its_edit_page(self) -> None:
        sagas = AchievementCategory.objects.get(code="sagas")
        back = reverse("manage_achievement_categories") + "?x=1"
        response = self.client.post(self.delete_url(sagas), {"next": back})
        self.assert_redirect(response, self.continue_url("manage_achievement_category_edit", sagas.pk, back))
        self.assertEqual(self.messages(response), [f"“Sagas” cannot be deleted. {HAS_ACHIEVEMENTS}"])
        self.assertTrue(AchievementCategory.objects.filter(pk=sagas.pk).exists())
        self.assertFalse(LogEntry.objects.exists())
        response = self.client.post(self.delete_url(sagas))
        default = reverse("manage_achievement_categories")
        self.assert_redirect(response, self.continue_url("manage_achievement_category_edit", sagas.pk, default))


# ---------- Achievements ----------


class AchievementCase(RegressionCase):
    """RegressionCase with an achievement created in Gestión and the posts that edit or create one."""

    def setUp(self) -> None:
        super().setUp()
        self.christmas = christmas(name_en="Christmas", name_es="Navidad")

    def edit_data(self, target: Achievement, **fields: str) -> dict[str, str]:
        """A valid edit post of the windowed `target`, with `fields` overriding it."""
        values = {
            "name_en": target.name_en,
            "name_es": target.name_es,
            "category": str(target.category_id),
            "display_order": str(target.display_order),
            "is_enabled": "on",
            "calendar_window": target.calendar_window,
            "window_start_day": str(target.window_start_day),
            "window_start_month": str(target.window_start_month),
            "window_end_day": str(target.window_end_day),
            "window_end_month": str(target.window_end_month),
            "tiers-TOTAL_FORMS": "0",
            "tiers-INITIAL_FORMS": "0",
        }
        values.update(fields)
        return values

    def create_data(self, **fields: str) -> dict[str, str]:
        """A valid post that creates a login_in_window achievement, with `fields` overriding it."""
        values = {
            "rule": "login_in_window",
            "name_en": "Christmas Eve",
            "name_es": "Nochebuena",
            "category": str(AchievementCategory.objects.get(code="community").pk),
            "display_order": "30",
            "is_enabled": "on",
            "calendar_window": "yearly",
            "window_start_day": "24",
            "window_start_month": "12",
            "window_end_day": "24",
            "window_end_month": "12",
            "tiers-TOTAL_FORMS": "0",
            "tiers-INITIAL_FORMS": "0",
        }
        values.update(fields)
        return values

    def edit_url(self, target: Achievement) -> str:
        """The edit page of `target`."""
        return reverse("manage_achievement_edit", args=[target.pk])


class AchievementListPins(AchievementCase):
    """Template, context keys, order (category order and code, then own order and code), row flags
    and no pagination."""

    url = reverse_lazy("manage_achievements")

    def test_template_and_context_keys(self) -> None:
        keys = {"achievements", "rules_without_row", "can_create"}
        self.assert_list_contract(self.url, "manage/achievement_list.html", keys)
        context = self.get(self.url).context
        self.assertEqual((context["rules_without_row"], context["can_create"]), ([], True))

    def test_order_and_no_pagination(self) -> None:
        early, late = make_category(code="aaa", display_order=1), make_category(code="bbb", display_order=1)
        make_achievement(code="zeta", category=late, display_order=5)
        make_achievement(code="alpha", category=late, display_order=5)
        make_achievement(code="first", category=late, display_order=1)
        make_achievement(code="later", category=early, display_order=99)
        for index in range(25):
            make_achievement(code=f"extra{index:02d}", category=early, display_order=200)
        codes = [row.code for row in self.get(self.url).context["achievements"]]
        self.assertEqual(len(codes), len(BUILTIN_CODES) + 30)
        self.assertEqual(codes[26:29], ["first", "alpha", "zeta"])
        self.assertEqual(codes[0], "later")

    def test_row_flags(self) -> None:
        achievement("great_power").tiers.all().delete()
        rows = {row.code: row for row in self.get(self.url).context["achievements"]}
        self.assertTrue(rows["great_power"].missing_tiers)
        self.assertFalse(rows["origin"].missing_tiers)
        self.assertTrue(rows["origin"].is_builtin)
        self.assertEqual(rows["origin"].rule_info.key, "origin")
        # The medal at the top level: veteran has three, christmas none (level 1).
        self.assertEqual((rows["veteran"].medal.level, rows["veteran"].medal.rim), (3, Rim.GOLD))
        self.assertEqual(rows["christmas"].medal, medal_for(self.christmas, 1))


class AchievementEditPins(AchievementCase):
    """Rendered context, message, one history entry, `next` handling and rejected posts."""

    def test_edit_page_context(self) -> None:
        response = self.get(self.edit_url(self.christmas), next="/gestion/?x=1")
        self.assertTemplateUsed(response, "manage/achievement_form.html")
        context = response.context
        self.assertEqual((context["achievement"], context["back_url"]), (self.christmas, "/gestion/?x=1"))
        self.assertEqual((context["rule"].key, context["deletion_blocker"]), ("login_in_window", None))
        self.assertTrue({"form", "tiers", "medals", "icon_source"} <= set(context.keys()))
        great_power = self.get(self.edit_url(achievement("great_power"))).context
        self.assertEqual(great_power["deletion_blocker"], BUILT_IN)
        UserAchievement.objects.award(make_user(), self.christmas, 1)
        self.assertEqual(self.get(self.edit_url(self.christmas)).context["deletion_blocker"], EARNED)

    def test_a_row_without_a_rule_in_code_still_opens(self) -> None:
        orphan = make_achievement(code="orphan", rule="no_such_rule")
        context = self.get(self.edit_url(orphan)).context
        self.assertEqual((context["achievement"], context["rule"]), (orphan, None))

    def test_save_writes_one_entry_and_a_message(self) -> None:
        response = self.client.post(self.edit_url(self.christmas), self.edit_data(self.christmas, name_en="Xmas"))
        self.assert_redirect(response, reverse("manage_achievements"))
        self.assertEqual(self.messages(response), ["Achievement saved: Xmas"])
        self.assertEqual(self.entries(self.christmas), [(CHANGE, "Modificado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_next_handling(self) -> None:
        url, back = self.edit_url(self.christmas), reverse("manage_achievements") + "?x=1"
        self.assert_redirect(self.client.post(url, self.edit_data(self.christmas, next=back)), back)
        response = self.client.post(url, self.edit_data(self.christmas, next=back, save_continue="1"))
        self.assert_redirect(response, self.continue_url("manage_achievement_edit", self.christmas.pk, back))
        response = self.client.post(url, self.edit_data(self.christmas, next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_achievements"))

    def test_rejected_post_saves_logs_and_announces_nothing(self) -> None:
        response = self.client.post(self.edit_url(self.christmas), self.edit_data(self.christmas, name_en=""))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.context["form"].errors), {"name_en"})
        self.assertEqual(achievement("christmas").name_en, "Christmas")
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])


class AchievementCreatePins(AchievementCase):
    """Rendered context (no medals nor deletion blocker), the posted rule, message, one history
    entry and `next` handling."""

    url = reverse_lazy("manage_achievement_new")

    def test_new_page_context(self) -> None:
        response = self.get(self.url)
        context = response.context
        self.assertTemplateUsed(response, "manage/achievement_form.html")
        self.assertEqual((context["achievement"], context["rule"].key), (None, "login_in_window"))
        self.assertEqual(context["back_url"], reverse("manage_achievements"))
        self.assertTrue({"form", "tiers"} <= set(context.keys()))
        self.assertFalse({"medals", "icon_source", "deletion_blocker"} & set(context.keys()))
        self.assertContains(response, '<span class="is-current">New achievement</span>', html=True)

    def test_a_rejected_post_keeps_the_posted_rule(self) -> None:
        data = self.create_data(rule="purchases_each_month_in_window", name_en="")
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["rule"].key, "purchases_each_month_in_window")
        self.assertEqual(Achievement.objects.count(), len(BUILTIN_CODES) + 1)
        self.assertFalse(LogEntry.objects.exists())
        self.assertEqual(self.messages(response), [])

    def test_create_writes_one_entry_and_a_message(self) -> None:
        response = self.client.post(self.url, self.create_data())
        self.assert_redirect(response, reverse("manage_achievements"))
        created = achievement("g_christmas_eve")
        self.assertEqual(self.messages(response), ["Achievement created: Christmas Eve"])
        self.assertEqual(self.entries(created), [(ADDITION, "Creado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_next_handling(self) -> None:
        back = reverse("manage_achievements") + "?x=1"
        response = self.client.post(self.url, self.create_data(save_continue="1", next=back))
        created = achievement("g_christmas_eve")
        self.assert_redirect(response, self.continue_url("manage_achievement_edit", created.pk, back))
        self.assert_redirect(self.client.post(self.url, self.create_data(next=back)), back)
        response = self.client.post(self.url, self.create_data(next=UNSAFE_NEXT))
        self.assert_redirect(response, reverse("manage_achievements"))


class AchievementDeletePins(AchievementCase):
    """Messages, one DELETION entry, `next` handling, the picture removed after the commit and the
    refused deletes."""

    def delete_url(self, target: Achievement) -> str:
        """The delete endpoint of `target`."""
        return reverse("manage_achievement_delete", args=[target.pk])

    def test_delete_with_a_safe_next(self) -> None:
        back = reverse("manage_achievements") + "?x=1"
        response = self.client.post(self.delete_url(self.christmas), {"next": back})
        self.assert_redirect(response, back)
        self.assertFalse(Achievement.objects.filter(pk=self.christmas.pk).exists())
        self.assertEqual(self.messages(response), ["Achievement deleted: Christmas"])
        self.assertEqual(self.entries(self.christmas), [(DELETION, "Eliminado desde Gestión.", self.manager.pk)])
        self.assertEqual(LogEntry.objects.count(), 1)

    def test_unsafe_next_goes_to_the_list(self) -> None:
        response = self.client.post(self.delete_url(self.christmas), {"next": UNSAFE_NEXT})
        self.assert_redirect(response, reverse("manage_achievements"))

    def test_the_icon_file_is_removed_after_the_commit(self) -> None:
        target = christmas(code="with_icon", icon_image=image_upload("icon.png"))
        stored = Achievement.objects.get(pk=target.pk).icon_image.name
        self.assertTrue(default_storage.exists(stored))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(self.delete_url(target))
        self.assertFalse(default_storage.exists(stored))

    def assert_refused(self, target: Achievement, message: str) -> None:
        """Deleting `target` shows `message` and goes back to its edit page, with the given `next` or
        the list; nothing is deleted or logged."""
        back = reverse("manage_achievements") + "?x=1"
        response = self.client.post(self.delete_url(target), {"next": back})
        self.assert_redirect(response, self.continue_url("manage_achievement_edit", target.pk, back))
        self.assertEqual(self.messages(response), [message])
        response = self.client.post(self.delete_url(target))
        default = reverse("manage_achievements")
        self.assert_redirect(response, self.continue_url("manage_achievement_edit", target.pk, default))
        self.assertTrue(Achievement.objects.filter(pk=target.pk).exists())
        self.assertFalse(LogEntry.objects.exists())

    def test_a_built_in_achievement_is_refused(self) -> None:
        self.assert_refused(achievement("great_power"), f"“With great power…” cannot be deleted. {BUILT_IN}")

    def test_an_earned_achievement_is_refused_and_keeps_its_icon(self) -> None:
        target = christmas(code="earned", name_en="Earned", icon_image=image_upload("icon.png"))
        stored = Achievement.objects.get(pk=target.pk).icon_image.name
        UserAchievement.objects.award(make_user(), target, 1)
        with self.captureOnCommitCallbacks(execute=True):
            self.assert_refused(target, f"“Earned” cannot be deleted. {EARNED}")
        self.assertTrue(default_storage.exists(stored))


class AnonymousPins(AchievementCase):
    """Anonymous visitors are sent to the login page from the achievement and category pages and
    change nothing."""

    def test_pages_and_deletes_send_to_the_login(self) -> None:
        category = make_category()
        self.client.logout()
        urls = [
            reverse("manage_achievements"),
            reverse("manage_achievement_new"),
            reverse("manage_achievement_categories"),
            reverse("manage_achievement_category_new"),
        ]
        deletes = [
            reverse("manage_achievement_delete", args=[self.christmas.pk]),
            reverse("manage_achievement_category_delete", args=[category.pk]),
        ]
        for url in urls + deletes:
            with self.subTest(url=url):
                login = f"{reverse('login')}?{urlencode({'next': url})}"
                send = self.client.post if url in deletes else self.client.get
                self.assert_redirect(send(url), login)
        self.assertTrue(Achievement.objects.filter(pk=self.christmas.pk).exists())
        self.assertTrue(AchievementCategory.objects.filter(pk=category.pk).exists())
        self.assertFalse(LogEntry.objects.exists())


class MissingRowPins(AchievementCase):
    """Edit and delete pages of a missing achievement or category are not found and log nothing."""

    def test_missing_rows_are_not_found(self) -> None:
        missing_achievement = Achievement.objects.order_by("-pk").first().pk + 1000
        missing_category = AchievementCategory.objects.order_by("-pk").first().pk + 1000
        requests = [
            ("get", reverse("manage_achievement_edit", args=[missing_achievement])),
            ("post", reverse("manage_achievement_edit", args=[missing_achievement])),
            ("post", reverse("manage_achievement_delete", args=[missing_achievement])),
            ("get", reverse("manage_achievement_category_edit", args=[missing_category])),
            ("post", reverse("manage_achievement_category_edit", args=[missing_category])),
            ("post", reverse("manage_achievement_category_delete", args=[missing_category])),
        ]
        for method, url in requests:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url, self.edit_data(self.christmas)).status_code, 404)
        self.assertFalse(LogEntry.objects.exists())
