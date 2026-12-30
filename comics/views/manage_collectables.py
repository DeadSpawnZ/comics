"""Gestión of the Collectables module: the article catalogue (Article) with the brands and product
lines its articles belong to (Brand, ProductLine), and the pieces (Collectable) of every collector,
laid out like the Gestión editions and collections."""

from __future__ import annotations

import copy
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.models import DELETION
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Count, ProtectedError, Q, QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from comics.decorators import management_required
from comics.forms import (
    ArticleManageForm,
    BrandForm,
    CollectableEntryForm,
    ProductLineForm,
    article_choices,
    product_line_choices,
)
from comics.models import Article, Brand, Collectable, ProductLine
from comics.views.collectables import CARRY_OVER, piece_form_context, save_piece
from comics.views.collection_entries import TYPE_TABS
from comics.views.listing import RECENT_COUNT_LONG, page_context
from comics.views.manage_crud import (
    ORIGIN,
    delete_or_explain,
    list_context,
    save_logged,
    save_with_history,
    saved_redirect,
)
from comics.views.utils import carry_over_query, first_sale_date, initial_from_query, log_action, safe_next_url

# ---------- Articles ----------


@management_required
def article_list(request: HttpRequest) -> HttpResponse:
    category_filter = request.GET.get("category", "")
    if category_filter not in Article.CategoryChoices.values:
        category_filter = ""
    line_filter = request.GET.get("line", "")
    if not line_filter.isdigit():
        line_filter = ""

    articles = Article.objects.select_related("line__brand").annotate(piece_count=Count("pieces"))
    listed = articles
    if category_filter:
        listed = listed.filter(category=category_filter)
    if line_filter:
        listed = listed.filter(line_id=line_filter)
    context = list_context(request, listed.order_by("name", "pk"), _search_articles)

    # The latest additions go first (only on the unfiltered first page), then the A-Z list.
    filtered = context["query"] or category_filter or line_filter
    first_page = context["page_obj"].number == 1
    recent = list(articles.order_by("-pk")[:RECENT_COUNT_LONG]) if first_page and not filtered else []
    context.update(
        {
            "recent": recent,
            "category_filter": category_filter,
            "category_choices": Article.CategoryChoices.choices,
            "line_filter": line_filter,
            "line_options": product_line_choices(),
        }
    )
    return render(request, "manage/article_list.html", context)


@management_required
def article_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    article = get_object_or_404(Article, pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_articles"))
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored name and image.
    form = ArticleManageForm(request.POST or None, request.FILES or None, instance=copy.copy(article))
    if request.method == "POST" and form.is_valid():
        # Article names may repeat: no duplicate to turn into a form error, so save_with_history.
        saved = save_with_history(request, form)
        message = _("Article created: %(article)s") if article is None else _("Article saved: %(article)s")
        return saved_redirect(
            request, saved, message % {"article": saved}, edit_url_name="manage_article_edit", back_url=back_url
        )
    piece_count = article.pieces.count() if article else 0
    return render(
        request,
        "manage/article_form.html",
        {"article": article, "form": form, "back_url": back_url, "piece_count": piece_count},
    )


@management_required
@require_POST
def article_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    article = get_object_or_404(Article, pk=pk)
    label = str(article)
    return delete_or_explain(
        request,
        article,
        back_url=safe_next_url(request, reverse("manage_articles")),
        deleted_message=_("Article deleted: %(article)s") % {"article": label},
        # Collectable.article is PROTECT: the pieces have to be deleted (or moved) first.
        blocked_message=lambda: _article_in_use_message(label, article.pieces.count()),
        delete=lambda: _delete_with_image(article),
    )


def _delete_with_image(article: Article) -> None:
    """Delete `article` and, once that is committed, its image file (as the artists' photos are
    deleted, comics.views.manage_artists). Call inside a transaction: a refused deletion (the
    ProtectedError of its pieces) is raised before the file deletion is scheduled, and a rolled-back
    one discards it, so the file is only removed together with the row."""
    image = article.image
    name, storage = image.name, image.storage
    article.delete()
    if name:
        transaction.on_commit(lambda: storage.delete(name))


def _search_articles(articles: QuerySet[Article], query: str) -> QuerySet[Article]:
    """The articles whose name or description contains `query`."""
    return articles.filter(Q(name__icontains=query) | Q(description__icontains=query))


def _article_in_use_message(name: str, pieces: int) -> str:
    """Why the article `name` cannot be deleted: the `pieces` registered of it."""
    return ngettext(
        "“%(name)s” cannot be deleted: %(count)d piece of it is registered.",
        "“%(name)s” cannot be deleted: %(count)d pieces of it are registered.",
        pieces,
    ) % {"name": name, "count": pieces}


# ---------- Brands ----------


@management_required
def brand_list(request: HttpRequest) -> HttpResponse:
    # Explicit order: Meta.ordering is ignored by aggregated queries.
    brands = Brand.objects.annotate(line_count=Count("lines")).order_by("name", "pk")
    context = list_context(request, brands, _search_brands)
    return render(request, "manage/brand_list.html", context)


@management_required
def brand_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    brand = get_object_or_404(Brand, pk=pk) if pk else None
    # Read before validation: a rejected POST must not change the page's title.
    title = str(brand) if brand else ""
    back_url = safe_next_url(request, reverse("manage_brands"))
    form = BrandForm(request.POST or None, instance=brand)
    if request.method == "POST" and form.is_valid():
        saved = save_logged(request, form, duplicate_message=form.duplicate_message)
        if saved is not None:
            message = _("Brand created: %(brand)s") if brand is None else _("Brand saved: %(brand)s")
            return saved_redirect(
                request, saved, message % {"brand": saved}, edit_url_name="manage_brand_edit", back_url=back_url
            )
    line_count = brand.lines.count() if brand else 0
    return render(
        request,
        "manage/brand_form.html",
        {"brand": brand, "title": title, "form": form, "back_url": back_url, "line_count": line_count},
    )


@management_required
@require_POST
def brand_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    brand = get_object_or_404(Brand, pk=pk)
    label = str(brand)
    return delete_or_explain(
        request,
        brand,
        back_url=safe_next_url(request, reverse("manage_brands")),
        deleted_message=_("Brand deleted: %(brand)s") % {"brand": label},
        # ProductLine.brand is PROTECT: the lines have to be deleted (or moved) first.
        blocked_message=lambda: _brand_in_use_message(label, brand.lines.count()),
    )


def _search_brands(brands: QuerySet[Brand], query: str) -> QuerySet[Brand]:
    """The brands whose name contains `query`."""
    return brands.filter(name__icontains=query)


def _brand_in_use_message(name: str, lines: int) -> str:
    """Why the brand `name` cannot be deleted: the product `lines` it still has."""
    return ngettext(
        "“%(name)s” cannot be deleted: it has %(count)d line.",
        "“%(name)s” cannot be deleted: it has %(count)d lines.",
        lines,
    ) % {"name": name, "count": lines}


# ---------- Product lines ----------


@management_required
def product_line_list(request: HttpRequest) -> HttpResponse:
    brand_filter = request.GET.get("brand", "")
    if not brand_filter.isdigit():
        brand_filter = ""

    lines = (
        ProductLine.objects.select_related("brand")
        .annotate(article_count=Count("articles"))
        .order_by("brand__name", "name", "pk")
    )
    if brand_filter:
        lines = lines.filter(brand_id=brand_filter)
    context = list_context(request, lines, _search_product_lines)
    context.update({"brand_filter": brand_filter, "brands": Brand.objects.order_by("name")})
    return render(request, "manage/product_line_list.html", context)


@management_required
def product_line_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    line = get_object_or_404(ProductLine.objects.select_related("brand"), pk=pk) if pk else None
    # Read before validation: a rejected POST must not change the page's title.
    title = str(line) if line else ""
    back_url = safe_next_url(request, reverse("manage_product_lines"))
    # `?brand=` (the "New line" link of a brand) preselects the brand of a new line.
    initial = initial_from_query(request, ("brand",)) if line is None else {}
    form = ProductLineForm(request.POST or None, instance=line, initial=initial)
    if request.method == "POST" and form.is_valid():
        saved = save_logged(request, form, duplicate_message=form.duplicate_message)
        if saved is not None:
            message = _("Line created: %(line)s") if line is None else _("Line saved: %(line)s")
            return saved_redirect(
                request, saved, message % {"line": saved}, edit_url_name="manage_product_line_edit", back_url=back_url
            )
    article_count = line.articles.count() if line else 0
    return render(
        request,
        "manage/product_line_form.html",
        {"line": line, "title": title, "form": form, "back_url": back_url, "article_count": article_count},
    )


@management_required
@require_POST
def product_line_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    line = get_object_or_404(ProductLine.objects.select_related("brand"), pk=pk)
    label = str(line)
    return delete_or_explain(
        request,
        line,
        back_url=safe_next_url(request, reverse("manage_product_lines")),
        deleted_message=_("Line deleted: %(line)s") % {"line": label},
        # Article.line is PROTECT: the articles have to be moved to another line (or left without) first.
        blocked_message=lambda: _product_line_in_use_message(label, line.articles.count()),
    )


def _search_product_lines(lines: QuerySet[ProductLine], query: str) -> QuerySet[ProductLine]:
    """The product lines whose own name or brand name contains `query`."""
    return lines.filter(Q(name__icontains=query) | Q(brand__name__icontains=query))


def _product_line_in_use_message(name: str, articles: int) -> str:
    """Why the product line `name` cannot be deleted: the `articles` that still belong to it."""
    return ngettext(
        "“%(name)s” cannot be deleted: %(count)d article belongs to it.",
        "“%(name)s” cannot be deleted: %(count)d articles belong to it.",
        articles,
    ) % {"name": name, "count": articles}


# ---------- Pieces of every collector ----------


@management_required
def collectable_list(request: HttpRequest) -> HttpResponse:
    query = request.GET.get("q", "").strip()
    collector_filter = request.GET.get("collector", "")
    article_filter = request.GET.get("article", "")
    type_filter = request.GET.get("tipo", "")

    # The search and the collector and article filters narrow the type tabs' counts too, so they are
    # applied here instead of through list_context.
    base = Collectable.objects.all()
    if query:
        base = base.filter(Q(article__name__icontains=query) | Q(participant__name__icontains=query))
    if collector_filter.isdigit():
        base = base.filter(collector_id=collector_filter)
    if article_filter.isdigit():
        base = base.filter(article_id=article_filter)
    labels = {"all": _("All"), "buying": _("Purchases"), "selling": _("Sales")}
    tabs = [
        (value, labels[key], (base.filter(trade_type=value) if value else base).count()) for value, key in TYPE_TABS
    ]
    related = ("collector", "participant", "article")
    pieces = (
        (base.filter(trade_type=type_filter) if type_filter else base)
        .select_related(*related)
        .with_sale_date()
        .order_by("article__name", "trade_date", "pk")
    )
    context = page_context(request, pieces)

    # The latest additions go first (only on the unfiltered first page), then the A-Z list.
    recent: list[Collectable] = []
    if context["page_obj"].number == 1 and not (query or collector_filter or article_filter or type_filter):
        recent = list(Collectable.objects.select_related(*related).with_sale_date().order_by("-pk")[:RECENT_COUNT_LONG])
    context.update(
        {
            "recent": recent,
            "tabs": tabs,
            "query": query,
            "type_filter": type_filter,
            "collector_filter": collector_filter,
            "collectors": User.objects.order_by("username"),
            "article_filter": article_filter,
            "article_options": article_choices(),
        }
    )
    return render(request, "manage/collectable_list.html", context)


@management_required
def collectable_form(request: HttpRequest, pk: int | None = None) -> HttpResponse:
    piece = get_object_or_404(Collectable.objects.select_related("article").with_sale_date(), pk=pk) if pk else None
    back_url = safe_next_url(request, reverse("manage_collectables"))
    # A new piece starts as the signed-in user's; "Save and add another" and `?article=` fill the rest.
    initial: dict[str, int | str] = {}
    if piece is None:
        initial = {"collector": request.user.pk, **initial_from_query(request, (*CARRY_OVER, "article"))}
    # The form gets a copy: a rejected post leaves its values on the form's instance, and the page
    # keeps showing the stored article.
    form = CollectableEntryForm(request.POST or None, instance=copy.copy(piece), initial=initial)
    if request.method == "POST" and form.is_valid():
        # save_piece (shared with the collector's own piece forms) shows the success message itself
        # and rejects a concurrent sale, so neither save_logged nor saved_redirect fits here.
        saved = save_piece(request, form, created=piece is None, origin=ORIGIN)
        if saved:
            next_query = urlencode({"next": back_url})
            if "save_add_another" in request.POST:
                query = carry_over_query(form, CARRY_OVER)
                return redirect(f"{reverse('manage_collectable_new')}?{query}&{next_query}")
            if "save_continue" in request.POST:
                return redirect(f"{reverse('manage_collectable_edit', args=[saved.pk])}?{next_query}")
            return redirect(back_url)
    context = piece_form_context(form, piece)
    context["back_url"] = back_url
    return render(request, "manage/collectable_form.html", context)


@management_required
@require_POST
def collectable_delete(request: HttpRequest, pk: int) -> HttpResponseRedirect:
    """Delete a piece. A purchase that has been sold is refused: its sale points to it and
    Collectable.previous_trade is PROTECT, so the sale has to be deleted first. Not delete_or_explain:
    the refusal message reads the sale's date from the ProtectedError itself."""
    piece = get_object_or_404(Collectable.objects.select_related("article"), pk=pk)
    label = str(piece)
    back_url = safe_next_url(request, reverse("manage_collectables"))
    try:
        with transaction.atomic():
            log_action(request, piece, DELETION, f"Eliminado desde {ORIGIN}.")
            piece.delete()
    except ProtectedError as error:
        # A sale is the only thing that can protect a piece.
        sold_on = first_sale_date(piece, error)
        reason = _("It was sold on %(date)s: delete the sale first.") % {"date": date_format(sold_on)}
        messages.error(request, _("“%(name)s” cannot be deleted. %(reason)s") % {"name": label, "reason": reason})
    else:
        messages.success(request, _("Piece deleted: %(piece)s") % {"piece": label})
    return redirect(back_url)
