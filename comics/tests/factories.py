"""Small helpers that create valid objects with sensible defaults (the project has no factory library)."""

import datetime
import io
import itertools
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from comics.models import (
    Achievement,
    AchievementCategory,
    Article,
    Brand,
    Collectable,
    Collection,
    Dealer,
    Edition,
    Editorial,
    ProductLine,
    Publishing,
    Title,
    WantedEdition,
)

_sequence = itertools.count(1)


def make_user(*, role: str | None = None, password: str = "secret-pass", **fields: Any) -> User:
    """A registered user, i.e. a Collector (the post_save signal adds that role), plus `role` if given
    (one of the group names in comics.roles, e.g. ADMINISTRATORS for Gestión access)."""
    username = fields.pop("username", f"user{next(_sequence)}")
    user = User.objects.create_user(username=username, password=password, **fields)
    if role:
        user.groups.add(Group.objects.get(name=role))
    return user


def make_superuser(**fields: Any) -> User:
    """A superuser with no extra group: whatever it can do comes from the superuser flag alone."""
    return make_user(is_staff=True, is_superuser=True, **fields)


def make_editorial(**fields: Any) -> Editorial:
    fields.setdefault("name", f"Editorial {next(_sequence)}")
    fields.setdefault("country", Editorial.CountryAbbr.US)
    return Editorial.objects.create(**fields)


def make_title(**fields: Any) -> Title:
    fields.setdefault("name", f"Title {next(_sequence)}")
    return Title.objects.create(**fields)


def make_publishing(*, editorials: list[Editorial] | None = None, **fields: Any) -> Publishing:
    fields.setdefault("publishing_title", f"Series {next(_sequence)}")
    fields.setdefault("year", 2000)
    publishing = Publishing.objects.create(**fields)
    if editorials:
        publishing.editorials.set(editorials)
    return publishing


def make_edition(*, publishing: Publishing | None = None, **fields: Any) -> Edition:
    fields.setdefault("number", str(next(_sequence)))
    fields.setdefault("release_date", datetime.date(2000, 1, 1))
    publishing = publishing or make_publishing()
    fields.setdefault("format", publishing.default_format)  # a collected publishing refuses single issues
    edition = Edition(publishing=publishing, **fields)
    edition.save()
    return edition


def make_dealer(*, owner: User | None = None, **fields: Any) -> Dealer:
    """A participant of `owner` (a new user if not given). A piece only accepts its collector's."""
    fields.setdefault("name", f"Dealer {next(_sequence)}")
    return Dealer.objects.create(owner=owner or make_user(), **fields)


def make_collection(*, collector: User, edition: Edition, **fields: Any) -> Collection:
    fields.setdefault("amount", Decimal(next(_sequence)))
    fields.setdefault("trade_date", datetime.date(2020, 1, 1))
    return Collection.objects.create(collector=collector, edition=edition, **fields)


def make_wanted_edition(*, collector: User, edition: Edition, notes: str = "") -> WantedEdition:
    return WantedEdition.objects.create(collector=collector, edition=edition, notes=notes)


def make_brand(**fields: Any) -> Brand:
    fields.setdefault("name", f"Brand {next(_sequence)}")
    return Brand.objects.create(**fields)


def make_product_line(*, brand: Brand | None = None, **fields: Any) -> ProductLine:
    fields.setdefault("name", f"Line {next(_sequence)}")
    return ProductLine.objects.create(brand=brand or make_brand(), **fields)


def make_article(**fields: Any) -> Article:
    fields.setdefault("name", f"Article {next(_sequence)}")
    return Article.objects.create(**fields)


def make_collectable(*, collector: User, article: Article, **fields: Any) -> Collectable:
    fields.setdefault("amount", Decimal(next(_sequence)))
    fields.setdefault("trade_date", datetime.date(2020, 1, 1))
    return Collectable.objects.create(collector=collector, article=article, **fields)


def image_upload(name: str = "cover.png", *, mode: str = "RGBA", fmt: str = "PNG") -> SimpleUploadedFile:
    """A tiny in-memory image file, as an upload."""
    buffer = io.BytesIO()
    Image.new(mode, (4, 4), (255, 0, 0, 128) if mode == "RGBA" else (255, 0, 0)).save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


def make_category(**fields: Any) -> AchievementCategory:
    """An achievement category (like the ones Gestión creates)."""
    number = next(_sequence)
    values = {"code": f"category{number}", "name_en": f"Category {number}", "name_es": f"Categoría {number}"}
    values.update(fields)
    return AchievementCategory.objects.create(**values)


def make_achievement(*, category: AchievementCategory | None = None, **fields: Any) -> Achievement:
    """An achievement row; its rule defaults to its code (like the built-in ones), in the seeded
    "collection" category unless another one is given."""
    number = next(_sequence)
    values = {"code": f"achievement{number}", "name_en": f"Achievement {number}", "name_es": f"Logro {number}"}
    values.update(fields)
    values.setdefault("rule", values["code"])
    category = (
        category
        or AchievementCategory.objects.get_or_create(
            code="collection", defaults={"name_en": "Collection", "name_es": "Colección"}
        )[0]
    )
    return Achievement.objects.create(category=category, **values)
