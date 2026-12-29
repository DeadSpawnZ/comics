"""
URL configuration for comic project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.i18n import JavaScriptCatalog
from django.views.static import serve as serve_static

from comics.views import (
    accounts,
    change_requests,
    collectables,
    collection,
    collection_entries,
    hunt,
    manage,
    manage_achievement_categories,
    manage_achievements,
    manage_announcements,
    manage_arcs,
    manage_artists,
    manage_collectables,
    manage_dealers,
    manage_editions,
    manage_editorials,
    manage_history,
    manage_home,
    manage_imports,
    manage_publishings,
    manage_titles,
    my_comics,
    notifications,
    profiles,
    publishing,
    reviews,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("jsi18n/", JavaScriptCatalog.as_view(), name="javascript-catalog"),
    path("login/", accounts.login_view, name="login"),
    path("logout/", accounts.logout_view, name="logout"),
    path("registro/", accounts.register_view, name="register"),
    path("perfil/", profiles.own_profile, name="profile"),
    path("u/<str:username>/", profiles.user_profile, name="user_profile"),
    path("notificaciones/", notifications.notification_list, name="notifications"),
    path("notificaciones/menu/", notifications.notification_menu, name="notification_menu"),
    path("notificaciones/<int:pk>/abrir/", notifications.notification_open, name="notification_open"),
    path(
        "notificaciones/<int:pk>/seguir-buscando/",
        notifications.notification_resume_hunt,
        name="notification_resume_hunt",
    ),
    path(
        "notificaciones/marcar-leidas/",
        notifications.notification_mark_all_read,
        name="notifications_mark_all_read",
    ),
    path("ajax/get-publishing-date/<int:publishing_id>/", publishing.get_publishing_date, name="get_publishing_date"),
    path("ajax/get-comics/<int:publishing_id>/", publishing.get_comics_by_publishing, name="get_comics_by_publishing"),
    path("ajax/get-previous-trades/<int:edition_id>/", collection.get_previous_trades, name="get_previous_trades"),
    path("comics/", collection.comics_view, name="comics"),
    path("comics/coleccion/nueva/", collection_entries.my_piece_new, name="comics_piece_new"),
    path("comics/api/ediciones/", collection_entries.api_editions, name="comics_api_editions"),
    path("comics/api/compras/", collection_entries.api_purchases, name="comics_api_purchases"),
    path("comics/api/participantes/", collection_entries.api_participants, name="comics_api_participants"),
    path("comics/ediciones/", my_comics.edition_list, name="comics_editions"),
    path("comics/ediciones/<int:pk>/", my_comics.edition_detail, name="comics_edition_detail"),
    # Url names of the Hunt pages contain "hunt" (and no "edition"): the side menu highlights by it.
    path("comics/ediciones/<int:pk>/caceria/", hunt.hunt_mark, name="comics_hunt_mark"),
    path("comics/caceria/", hunt.hunt_list, name="comics_hunt"),
    path("comics/caceria/<int:pk>/nota/", hunt.hunt_note, name="comics_hunt_note"),
    path(
        "comics/ediciones/<int:pk>/sugerir/",
        change_requests.suggest_edition_change,
        name="comics_edition_suggest",
    ),
    path("comics/issues/<int:pk>/sugerir/", change_requests.suggest_issue_change, name="comics_issue_suggest"),
    path("comics/solicitudes/", change_requests.my_requests, name="comics_requests"),
    path("comics/solicitudes/nueva/<str:kind>/", change_requests.propose_new, name="comics_request_new"),
    path("comics/solicitudes/<int:pk>/", change_requests.my_request_detail, name="comics_request_detail"),
    path(
        "comics/solicitudes/<int:pk>/retirar/",
        change_requests.withdraw_request,
        name="comics_request_withdraw",
    ),
    path("comics/arcos/", my_comics.arc_list, name="comics_arcs"),
    path("comics/arcos/<int:pk>/", my_comics.arc_detail, name="comics_arc_detail"),
    path("comics/connectings/", my_comics.connecting_list, name="comics_connectings"),
    path("comics/connectings/<int:pk>/", my_comics.connecting_detail, name="comics_connecting_detail"),
    path("collectables/", collectables.collectables_view, name="collectables"),
    path("collectables/nueva/", collectables.piece_new, name="collectables_piece_new"),
    path("collectables/api/compras/", collectables.api_purchases, name="collectables_api_purchases"),
    path("collectables/articulos/", collectables.article_list, name="collectables_articles"),
    path("collectables/articulos/<int:pk>/", collectables.article_detail, name="collectables_article_detail"),
    path("collectables/lineas/", collectables.line_list, name="collectables_lines"),
    path("collectables/lineas/<int:pk>/", collectables.line_detail, name="collectables_line_detail"),
    path("revisiones/", reviews.review_queue, name="review_queue"),
    path("revisiones/<int:pk>/", reviews.review_detail, name="review_detail"),
    path("revisiones/<int:pk>/validar/", reviews.review_validate, name="review_validate"),
    path("revisiones/<int:pk>/aprobar/", reviews.review_approve, name="review_approve"),
    path("revisiones/<int:pk>/rechazar/", reviews.review_reject, name="review_reject"),
    path("gestion/", manage_home.manage_home, name="manage_home"),
    path("gestion/ediciones/", manage_editions.edition_list, name="manage_editions"),
    path("gestion/ediciones/nueva/", manage_editions.edition_form, name="manage_edition_new"),
    path("gestion/ediciones/<int:pk>/", manage_editions.edition_form, name="manage_edition_edit"),
    path("gestion/ediciones/<int:pk>/eliminar/", manage_editions.edition_delete, name="manage_edition_delete"),
    path("gestion/ediciones/<int:pk>/historial/", manage_history.edition_history, name="manage_edition_history"),
    path(
        "gestion/ediciones/<int:pk>/historial/<int:version_id>/restaurar/",
        manage_history.edition_revert,
        name="manage_edition_revert",
    ),
    path("gestion/issues/<int:pk>/historial/", manage_history.issue_history, name="manage_issue_history"),
    path(
        "gestion/issues/<int:pk>/historial/<int:version_id>/restaurar/",
        manage_history.issue_revert,
        name="manage_issue_revert",
    ),
    path("gestion/colecciones/", collection_entries.collection_list, name="manage_collections"),
    path("gestion/colecciones/nueva/", collection_entries.collection_form, name="manage_collection_new"),
    path("gestion/colecciones/<int:pk>/", collection_entries.collection_form, name="manage_collection_edit"),
    path(
        "gestion/colecciones/<int:pk>/eliminar/", collection_entries.collection_delete, name="manage_collection_delete"
    ),
    path("gestion/participantes/", manage_dealers.dealer_list, name="manage_dealers"),
    path("gestion/participantes/nuevo/", manage_dealers.dealer_form, name="manage_dealer_new"),
    path("gestion/participantes/<int:pk>/", manage_dealers.dealer_form, name="manage_dealer_edit"),
    path("gestion/participantes/<int:pk>/eliminar/", manage_dealers.dealer_delete, name="manage_dealer_delete"),
    path("gestion/publishings/", manage_publishings.publishing_list, name="manage_publishings"),
    path("gestion/publishings/nuevo/", manage_publishings.publishing_form, name="manage_publishing_new"),
    path("gestion/publishings/<int:pk>/", manage_publishings.publishing_form, name="manage_publishing_edit"),
    path(
        "gestion/publishings/<int:pk>/eliminar/", manage_publishings.publishing_delete, name="manage_publishing_delete"
    ),
    path("gestion/titulos/", manage_titles.title_list, name="manage_titles"),
    path("gestion/titulos/nuevo/", manage_titles.title_form, name="manage_title_new"),
    path("gestion/titulos/<int:pk>/", manage_titles.title_form, name="manage_title_edit"),
    path("gestion/titulos/<int:pk>/eliminar/", manage_titles.title_delete, name="manage_title_delete"),
    path("gestion/editoriales/", manage_editorials.editorial_list, name="manage_editorials"),
    path("gestion/editoriales/nueva/", manage_editorials.editorial_form, name="manage_editorial_new"),
    path("gestion/editoriales/<int:pk>/", manage_editorials.editorial_form, name="manage_editorial_edit"),
    path("gestion/editoriales/<int:pk>/eliminar/", manage_editorials.editorial_delete, name="manage_editorial_delete"),
    path("gestion/artistas/", manage_artists.artist_list, name="manage_artists"),
    path("gestion/artistas/nuevo/", manage_artists.artist_form, name="manage_artist_new"),
    path("gestion/artistas/<int:pk>/", manage_artists.artist_form, name="manage_artist_edit"),
    path("gestion/artistas/<int:pk>/eliminar/", manage_artists.artist_delete, name="manage_artist_delete"),
    path("gestion/api/issues/", manage_editions.publishing_issues, name="manage_publishing_issues"),
    path("gestion/api/catalogo/", manage_editions.catalog_lookup, name="manage_catalog_lookup"),
    path(
        "gestion/api/catalogo/mycomicshop/series/",
        manage_editions.catalog_mycomicshop_series,
        name="manage_catalog_mycomicshop_series",
    ),
    path(
        "gestion/api/catalogo/mycomicshop/vincular/",
        manage_editions.catalog_mycomicshop_link,
        name="manage_catalog_mycomicshop_link",
    ),
    path(
        "gestion/api/publishings/nuevo/", manage_publishings.publishing_create_api, name="manage_publishing_create_api"
    ),
    path("gestion/api/titulos/nuevo/", manage_publishings.title_create_api, name="manage_title_create_api"),
    path("gestion/api/editoriales/nueva/", manage_publishings.editorial_create_api, name="manage_editorial_create_api"),
    path(
        "gestion/api/editoriales/alias/nuevo/",
        manage_publishings.editorial_alias_create_api,
        name="manage_editorial_alias_create_api",
    ),
    path("gestion/api/artistas/nuevos/", manage_publishings.artists_create_api, name="manage_artists_create_api"),
    path("gestion/importaciones/", manage_imports.batch_list, name="manage_import_batches"),
    path("gestion/api/importaciones/nueva/", manage_imports.batch_new, name="manage_import_batch_new"),
    path("gestion/importaciones/<int:pk>/", manage_imports.batch_detail, name="manage_import_batch"),
    path(
        "gestion/importaciones/<int:pk>/nombres/resolver/",
        manage_imports.batch_resolve_name,
        name="manage_import_batch_resolve_name",
    ),
    path(
        "gestion/importaciones/<int:pk>/nombres/deshacer/",
        manage_imports.batch_clear_name,
        name="manage_import_batch_clear_name",
    ),
    path("gestion/importaciones/<int:pk>/crear/", manage_imports.batch_create, name="manage_import_batch_create"),
    path(
        "gestion/importaciones/<int:pk>/variantes/<int:row_pk>/vincular/",
        manage_imports.batch_link_row,
        name="manage_import_batch_link",
    ),
    path(
        "gestion/importaciones/<int:pk>/publishing/",
        manage_imports.batch_set_publishing,
        name="manage_import_batch_publishing",
    ),
    path(
        "gestion/importaciones/<int:pk>/seleccion/",
        manage_imports.batch_select_rows,
        name="manage_import_batch_select",
    ),
    path(
        "gestion/importaciones/<int:pk>/valores/",
        manage_imports.batch_set_defaults,
        name="manage_import_batch_defaults",
    ),
    path(
        "gestion/importaciones/<int:pk>/variantes/<int:row_pk>/editar/",
        manage_imports.batch_edit_row,
        name="manage_import_batch_edit_row",
    ),
    path(
        "gestion/importaciones/<int:pk>/variantes/<int:row_pk>/restablecer/",
        manage_imports.batch_reset_row,
        name="manage_import_batch_reset_row",
    ),
    path("gestion/importaciones/<int:pk>/cerrar/", manage_imports.batch_close, name="manage_import_batch_close"),
    path("gestion/arcos/", manage_arcs.arc_list, name="manage_arcs"),
    path("gestion/arcos/nuevo/", manage_arcs.arc_form, name="manage_arc_new"),
    path("gestion/arcos/<int:pk>/", manage_arcs.arc_form, name="manage_arc_edit"),
    path("gestion/arcos/<int:pk>/eliminar/", manage_arcs.arc_delete, name="manage_arc_delete"),
    path("gestion/connectings/", manage.connecting_list, name="manage_connectings"),
    path("gestion/connectings/nuevo/", manage.connecting_editor, name="manage_connecting_new"),
    path("gestion/connectings/<int:pk>/", manage.connecting_editor, name="manage_connecting_edit"),
    path("gestion/api/comics/", manage.publishing_comics, name="manage_publishing_comics"),
    path("gestion/logros/", manage_achievements.achievement_list, name="manage_achievements"),
    path("gestion/logros/nuevo/", manage_achievements.achievement_create, name="manage_achievement_new"),
    path("gestion/logros/<int:pk>/", manage_achievements.achievement_form, name="manage_achievement_edit"),
    path("gestion/logros/<int:pk>/eliminar/", manage_achievements.achievement_delete, name="manage_achievement_delete"),
    path(
        "gestion/logros/categorias/",
        manage_achievement_categories.category_list,
        name="manage_achievement_categories",
    ),
    path(
        "gestion/logros/categorias/nueva/",
        manage_achievement_categories.category_form,
        name="manage_achievement_category_new",
    ),
    path(
        "gestion/logros/categorias/<int:pk>/",
        manage_achievement_categories.category_form,
        name="manage_achievement_category_edit",
    ),
    path(
        "gestion/logros/categorias/<int:pk>/eliminar/",
        manage_achievement_categories.category_delete,
        name="manage_achievement_category_delete",
    ),
    path("gestion/avisos/", manage_announcements.announcement_list, name="manage_announcements"),
    path("gestion/avisos/nuevo/", manage_announcements.announcement_create, name="manage_announcement_new"),
    path("gestion/avisos/<int:pk>/", manage_announcements.announcement_form, name="manage_announcement_edit"),
    path(
        "gestion/avisos/<int:pk>/eliminar/",
        manage_announcements.announcement_delete,
        name="manage_announcement_delete",
    ),
    path("gestion/articulos/", manage_collectables.article_list, name="manage_articles"),
    path("gestion/articulos/nuevo/", manage_collectables.article_form, name="manage_article_new"),
    path("gestion/articulos/<int:pk>/", manage_collectables.article_form, name="manage_article_edit"),
    path("gestion/articulos/<int:pk>/eliminar/", manage_collectables.article_delete, name="manage_article_delete"),
    path("gestion/marcas/", manage_collectables.brand_list, name="manage_brands"),
    path("gestion/marcas/nueva/", manage_collectables.brand_form, name="manage_brand_new"),
    path("gestion/marcas/<int:pk>/", manage_collectables.brand_form, name="manage_brand_edit"),
    path("gestion/marcas/<int:pk>/eliminar/", manage_collectables.brand_delete, name="manage_brand_delete"),
    path("gestion/lineas/", manage_collectables.product_line_list, name="manage_product_lines"),
    path("gestion/lineas/nueva/", manage_collectables.product_line_form, name="manage_product_line_new"),
    path("gestion/lineas/<int:pk>/", manage_collectables.product_line_form, name="manage_product_line_edit"),
    path(
        "gestion/lineas/<int:pk>/eliminar/",
        manage_collectables.product_line_delete,
        name="manage_product_line_delete",
    ),
    path("gestion/collectables/", manage_collectables.collectable_list, name="manage_collectables"),
    path("gestion/collectables/nuevo/", manage_collectables.collectable_form, name="manage_collectable_new"),
    path("gestion/collectables/<int:pk>/", manage_collectables.collectable_form, name="manage_collectable_edit"),
    path(
        "gestion/collectables/<int:pk>/eliminar/",
        manage_collectables.collectable_delete,
        name="manage_collectable_delete",
    ),
]

# Static files are served by WhiteNoise (see MIDDLEWARE), in dev and in local "production".
# Media (images uploaded by users) is served here unconditionally: this project
# has no separate static server/object store for it.
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve_static, {"document_root": settings.MEDIA_ROOT}),
]
