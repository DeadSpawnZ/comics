# Backlog

Trabajo pendiente, decisiones abiertas y limitaciones conocidas de Comi. Sirve para que una sesión de
trabajo nueva (humana o de IA) tenga contexto suficiente para retomar cualquier punto sin la
conversación que lo originó. Lo que ya está hecho se describe en `PRODUCT.md` (funcionalidades y
negocio) y en el `README.md` (técnico), no aquí.

Cómo trabajar un punto: seguir `CLAUDE.md` (flujo backend con `backend-senior` → `code-reviewer`,
tests solo en MySQL, Ruff una vez por feature, migraciones ensayadas en `comic_refactor` antes de la
base real). Quitar el punto de este archivo en el mismo commit que lo resuelve.

Última actualización: 2026-12-30, sin lo que ya estaba hecho y con las pruebas de navegador en una sola lista.

## Primera tarea de la próxima sesión

### Corregir el tipo de serie de 28 publishings (para el 2026-12-31)

Tienen ediciones TPB o HC pero su `Publishing.series_type` es `ongoing`, el valor por defecto: se dieron
de alta sin elegir el tipo. Importa porque el tipo propone el formato de las ediciones nuevas e impide
guardar una grapa en una línea recopilatoria (`comics/models/series_types.py`; `PRODUCT.md`, "Tipo de
serie y formato"). Lista sacada de la base real el 2026-12-30, con el id de cada publishing.

**A Trade paperback (23), solo tienen ediciones TPB:** Amalgam Age of Comics The DC Comics Collection
(268), Amalgam Age of Comics The Marvel Comics Collection (234), Angela 1995 (201), Batman Muerte en la
Familia (328), Batman Tarzan Claws of the Catwoman (225), Batman vs. Predator 1993 (177), Batman vs.
Predator II Bloodmatch 1995 (100), Batman vs. Predator III Blood Ties 1998 (289), Dark Horse Comics/DC
Comics: Superman (271), DC Comics/Dark Horse Comics: Batman vs. Predator (269), Gen 13 # 13 A,B & C
Collected Edition (119), Green Lantern Emerald Twilight (147), Injustice vs. Masters of the Universe
(41), Kingdom Come 1997 (319), Medieval Spawn Witchblade 1997 (173), Planetary Batman Night on Earth
(433), Return to the Amalgam Age of Comics The DC Comics Collection (333), Return to the Amalgam Age of
Comics The Marvel Comics Collection (334), Spawn Original Collection (45), Superman Aliens 1996 (224),
Superman Aliens II Godwar (399), Superman and Savage Dragon Chicago (437) y Superman Tarzan Sons of the
Jungle (226).

**Solo tienen ediciones HC (2):** DC vs. Marvel Omnibus (278) y DC vs. Marvel The Amalgam Age Omnibus
(279). Decidir entre Omnibus, que es lo que dice su nombre, y Hardcover; los dos proponen HC.

**Mezclan TPB y grapas (3), decidir uno por uno:** Aliens Depredador La Más Mortal de las Especies 2011
(13), Robocop vs. Terminator 1992 (261) y La Mole Artbook 2020 (351). Un tipo recopilatorio no admite sus
grapas: o se pasa el TPB a un publishing propio, o se quedan como están.

Pasos: el usuario aprueba la lista, respaldo de la base, ensayo en `comic_refactor` y cambio en la base
real. Guardar con `save()`, no con `QuerySet.update()`, para que se comprueben el formato de las ediciones
y la línea única. Nada de esto se ha cambiado todavía.

## Pruebas pendientes en el navegador

Todo está en `master` y en la imagen local; los tests pasan, pero nadie ha confirmado cómo se ve o se
comporta en el navegador. Quitar cada línea al comprobarla.

- [ ] **Líneas de collectables:** dar de alta las primeras marcas y líneas (no hay ninguna) y ver Gestión →
  Marcas y Líneas, la línea y el código en el formulario y la lista de artículos, los filtros por línea en
  Colección y Artículos, la página Líneas ("tienes X de Y") y el detalle de línea (lo que no tienes, al 50 %).
- [ ] **Secciones de Gestión del PR #15:** el menú lateral completo, la miniatura y el "Quitar" de la foto de
  un artista, el aviso de alias que se borran con la editorial, el lápiz de título del diálogo del
  publishing como administrador sin superusuario, y las filas sin miniatura de Títulos y Participantes.
- [ ] **Filtros de Colección (comics y collectables):** cómo se envuelve la fila de arriba en móvil y en tema
  oscuro.
- [ ] **Filtros de Gestión → Colecciones:** las dos filas de la barra en pantallas estrechas, que cambiar el
  orden conserve los filtros, "Clear", los chips y los textos en español. Maqueta aprobada:
  https://claude.ai/artifact/P8dB26MYBQ2RogrBmsarro.
- [ ] **Trofeo y corazón en Mis comics → Ediciones, y corazón en Connectings:** alineación entre filas, ancho
  de móvil, tema claro y oscuro, borde del trofeo, y el corazón en la celda y en "Piezas que faltan".
- [ ] **Diálogos bloqueados:** borrar una compra ya vendida y revertir la serie o el número de un issue con
  ediciones.
- [ ] **Fecha de salida propuesta** en el alta de ediciones: toma la fecha de inicio del publishing al
  elegirlo, cambiarlo, crearlo con "+" o entrar desde "Nueva edición"; no cambia si se escribió a mano, la
  puso el importador, viene de un borrador, el formulario volvió con errores o se edita una edición
  existente (`comics/static/js/custom/edition_form.js`, sección "Release date").
- [ ] **Edición principal y formato propuesto:** el selector "Main edition" del issue, y el formato propuesto
  al importar de un catálogo, recuperar un borrador o crear el publishing en el diálogo.
- [ ] **Importador de Metron/Comic Vine y diálogos del formulario de edición:** el panel "Números de
  identificación" de issues y publishings, crear publishing, título y editorial, el borrador
  (`js/custom/form_draft.js`), los campos obligatorios marcados, recordar alias de editoriales y crear los
  artistas que faltan.
- [ ] **"Vincular" una coincidencia probable de MyComicShop:** con el TID `19609941` (Image United).

## Próximas features

### Paridad Gestión ↔ Admin (catálogo del 2026-12-20)

Objetivo del usuario: que todo el trabajo del día a día sea posible desde Gestión y el admin quede
como respaldo de superusuarios. Criterio: cada entidad que una persona edita tiene su sección (CRUD)
en Gestión; las tablas hijas se editan dentro del formulario de su padre y lo que genera la app no
necesita CRUD. Participantes, Títulos, Artistas y Editoriales llegaron con el PR #15; Marcas y Líneas
con el PR #14.

Pendiente, por prioridad:

1. **Usuarios y roles** (alta): asignar Revisores/Administradores y activar/desactivar cuentas solo se
   puede en el admin (`User`/`Group` de `django.contrib.auth`). Dar superusuario o tocar los permisos de
   los grupos se queda en el admin a propósito (ver `comics/roles.py`).
2. **Estadísticas de colección** (media): la página `admin/comics/collection/stats/`
   (`CollectionAdmin.stats_view`) no tiene equivalente en Gestión.
3. **Logros otorgados** (`UserAchievement`, baja): otorgar o quitar uno a mano solo en el admin. Los
   calculan las reglas; sirve solo para corregir.

Pendientes menores de las secciones que ya existen:

- **Fusionar artistas duplicados** no existe en ningún lado.
- Los conteos de Editoriales y Títulos y los chips de Artistas no enlazan, porque la lista de publishings
  no filtra por editorial ni por título y ninguna lista de Gestión filtra por artista.
- El selector de editoriales del diálogo del publishing y el de artistas del formulario de la edición no
  tienen lápiz de edición: son de selección múltiple con chips y `related_links.js` solo sigue un valor (los
  chips de artistas los crea también `edition_form.js`).
- Fotos de artistas: las subidas antes de pasar a `PictureModel` conservan su nombre y su EXIF hasta que se
  reemplacen; borrar un artista desde el admin de Django deja el archivo en disco (igual que en perfiles y
  logros).

Excepciones (no necesitan sección propia en Gestión):

- **Issues:** se editan desde el formulario de la edición y su historial (ver "Renombrar un issue
  desde el admin" en Deuda técnica).
- **Solicitudes de cambio:** se mueven en el área de revisión; el admin es de solo lectura.
- **Notificaciones:** las crea la app; el admin no deja crearlas.
- **Cacería (`WantedEdition`) y perfiles (`Profile`):** son datos de cada usuario y los maneja él mismo.
- **Tablas hijas:** firmas (formulario de colección), niveles de logro, entradas de arcos, piezas de
  connectings, issues recopilados y artistas de portada (formulario de la edición).
- **Lotes de importación:** no están en el admin; viven en Gestión → Importaciones.

### Solicitudes de cambio, siguientes iteraciones
- Solicitudes para **Connectings**.
- **Strikes** para los usuarios cuyas solicitudes se rechacen por infundadas (cada solicitud guarda
  quién decidió y el resultado, así que los strikes se pueden calcular a partir de ellas).
- Ampliar lo que se puede proponer (recortes de la v1): imágenes de portada, el contenido de las
  compilaciones y, en un issue, algo más que sinopsis y creadores (hoy la serie y el número se
  corrigen desde la edición).

### Catálogos externos
- **Importación masiva** de un issue o de una serie completa, convertida en **solicitudes de
  cambio**, reutilizando el mapeador (`comics/catalog_sources/mapper.py`).
- **Alias de artistas** (aplazado por el usuario el 2026-10-12), como los de editoriales. El
  emparejamiento ya ignora mayúsculas, acentos y espacios, pero no nombres distintos de la misma
  persona entre fuentes ("Jim Lee" / "James Lee", "J. Scott Campbell" / "J Scott Campbell").
  Propuesta: modelo `ArtistAlias` con clave normalizada (como `EditorialAlias`), emparejar por nombre
  o alias en `ArtistMatcher`, en el resumen de la importación elegir un artista existente con "Recordar
  como alias", y rellenarlo también con los nombres que se resuelven en los lotes de importación.
- **Portada importada descargada de nuevo al reenviar:** la descarga ocurre en `clean()` del
  formulario de edición, así que si el formulario vuelve con errores (p. ej. de la sección del issue)
  la portada se descarga otra vez en cada envío. Valorar guardarla temporalmente (o en caché) la
  primera vez, o descargarla solo cuando todo el formulario es válido.
- **Tipo de serie al importar:** el importador crea los publishings como `ongoing`. Rellenar
  `Publishing.series_type` desde el tipo de serie de Metron (ya se lee para el formato de la
  edición, `FORMAT_BY_SERIES_TYPE`) y desde MyComicShop, cuyos títulos de serie llevan el formato
  como sufijo (" TPB", " HC"): quitarlo del título propuesto y usarlo como tipo. Valorar también que
  el emparejamiento de publishing por título tenga en cuenta el tipo.
- Con Metron y Comic Vine, impresión, ratio (salvo cuando el nombre de la variante lo dice, p. ej.
  "1:25"), exclusivas de tienda/evento y país siguen siendo manuales (MyComicShop sí los propone).

### Importar desde MyComicShop

En uso (ver `PRODUCT.md`). Queda:

- **Bloqueo (2026-12-29):** el `POST` a `search?TID=` y a `search?q=` devolvía el reto JS de Imperva (antes
  solo lo hacía el `GET`); no se sabe si es temporal, y la búsqueda directa por texto nunca se ha visto
  responder. Mientras dure, se sube la página guardada desde el navegador. Si es permanente: quitar la
  petición directa o valorar Playwright (~400 MB más en la imagen).
  **Límite acordado con el usuario:** nada de plugins "stealth", falseo de huella ni proxies.
- **Límites conocidos del parser** (`comics/catalog_sources/mycomicshop.py`):
  - Formato "(W) (A) (CA)": si tres o más variantes de un número tienen artistas de portada con el
    mismo apellido ("Jae Lee", "Jim Lee", "Stan Lee") y ninguna usa el formato de frases, el nombre se
    corta en el apellido sin marcarse como dudoso.
  - Una nota que termina en una palabra de una letra ("… Variant Cover B. Written by X.") no se corta
    ahí y el guionista acaba dentro de la nota.
  - Si un crédito en frase va antes de los códigos ("Cover by X. (W) A (A) B …"), los códigos acaban
    en la sinopsis.
  - "48 pages, full color. Rated Teen" se queda al final de la sinopsis.
  - Una exclusiva conjunta de varias tiendas que pase de 60 caracteres se descarta con aviso.
  - **Bug: sufijo de impresión como variante.** En los TPB/HC MyComicShop etiqueta la edición como
    "1-1ST" y `split_label` toma todo lo que sigue al número como variante, así que la edición queda con
    variante `-1ST` (la impresión ya se rellena aparte). Se repite: las ediciones 1078 y 1094 ya se
    corrigieron a mano, y la 1102 (DC/Top Cow Crossover, TPB) sigue con `-1ST` el 2026-12-30. Arreglo:
    reconocer un sufijo de impresión (`-1ST`, `-2ND`, `-3RD`…) en la etiqueta, quitarlo de la variante y
    usarlo como impresión si la nota no la da. Si no queda nada, la variante va vacía (una edición sin
    otras variantes no lleva letra). Corregir también la 1102.
- **Menores:** re-importar en una edición su propio IVID avisa de que ya existe una edición con ese
  ID (la consulta no sabe qué edición está abierta); el panel "Identification numbers" no muestra el
  IVID; la caché de la serie y el `throttle` usan la `LocMemCache` por proceso (sin `CACHES`
  configurado), así que con varios workers la búsqueda tras el modal puede volver a pedir la página.
- **Coincidencia probable + "Vincular", límites:** no compara qué tienda o evento es (solo si es exclusiva o
  no) ni normaliza números ("01" ≠ "1"); sin publishing emparejado (o con varios) no hay candidatas; las
  exclusivas casi nunca tendrán candidata, porque el sufijo de MyComicShop ("B&N", "CUSTOM.B") rara vez
  coincide con la letra de Comi (solo se pierden coincidencias, nunca se inventan).
- **TID en `Publishing`:** guardar la edición importada desde MyComicShop en un publishing ya existente
  (envío del formulario) no rellena el TID; habría que llevarlo en un campo oculto del formulario de
  ediciones. El enlace del panel de identificadores abre `search?TID=` por GET (sin probar si el
  reto de Imperva lo deja pasar en un navegador real).
  Menores de revisión: un publishing emparejado por título que ya tiene **otro** TID (otra serie de
  MyComicShop) se acepta igual y el modal ofrece sus ediciones como probables (descartarlo o avisar;
  Metron/Comic Vine se comportan igual); `link_mycomicshop_edition` devuelve `(Edition, bool, bool)`
  (pasar a un `NamedTuple`); la URL de la serie está duplicada en `Publishing` y
  `mycomicshop.series_url` (un test la vigila); en `test_publishing_mycomicshop_tid.py`, helpers
  con `Any` y un parche global de `QuerySet.exists`.
- **Búsqueda y páginas guardadas, límites:** solo se lee la primera página de resultados; las consultas
  crecen con el número de series distintas del resultado (no con las variantes); un lote es de una
  sola serie; el publishing nuevo se propone con fecha 1 de enero del año de la serie, porque un
  resultado parcial no dice cuándo salió el primer número. `mycomicshop.py` pasa de 800 líneas: separar
  el lector del texto libre en su propio módulo.
  Menores de revisión: volver a guardar la página sobre el mismo archivo con el diálogo abierto hace
  fallar la importación hasta elegirlo otra vez (copiar el contenido al elegirlo, `onSavedPage` en
  `catalog_lookup.js`); no hay límite de series por resultado (unas 5-9 consultas por serie) ni test que lo
  mida; un POST sin archivo responde 400 o 405 según el caso (`_posts_no_page`); un título solo numérico
  ("1602") se lee como TID (pegar la URL `search?q=1602` sí funciona); el diálogo no avisa de que solo lee
  la primera página de resultados.
- **Para más adelante:** importar como solicitudes de cambio; "Editar completa" una fila de un lote, en un
  diálogo con todos los campos de la edición.

### Logros que esperan otra feature
- **Popular / Super Popular** (20 / 100 seguidores): necesitan un sistema de seguidores.
- **Logros de collectables:** los collectables ya tienen dueño (`Collectable.collector`, sobre el
  catálogo `Article`), así que se pueden crear logros de collectables por usuario; aún no hay ninguno.

### Evaluación diaria de logros (aplazada por el usuario)
Los logros por fecha (Veterano) solo se comprueban al iniciar sesión o con `award_achievements`. El
usuario **no** quiere programadores del sistema (Programador de tareas de Windows / cron del host):
cualquier tarea periódica debe vivir dentro de la app o del stack de Docker. Opciones comentadas:
evaluar las reglas por fecha en la primera visita del día de cada usuario (recomendada) o un servicio
`scheduler` en `docker-compose`. Al hacerlo, actualizar la sección "Logros" de `PRODUCT.md`.

## Deuda técnica

### Líneas de collectables (menores de revisión)
- El detalle de línea ordena por `code` como texto: los artículos sin código salen primero y "GX-10"
  va antes que "GX-2". Orden natural o una clave de orden si molesta.
- `line_list` (`comics/views/collectables.py`) no valida `?brand=`: un id inexistente muestra "aún no
  hay líneas" con "Todas las marcas"; ignorarlo como hace `_filter_context`.
- Con el filtro de marca activo, el selector de línea sigue ofreciendo las líneas de todas las marcas
  (elegir otra da una cuadrícula vacía); limitar `line_options` a la marca elegida.
- Los botones de borrar de `manage/brand_form.html` y `product_line_form.html` no llevan
  `data-delete-blocked` (las listas sí); el servidor igual rechaza el borrado.
- La búsqueda de artículos de Gestión no mira `code` (la del admin sí).

### Historial (de la revisión de la tarea 1)
- Revertir una edición puede restaurar un issue borrado; si uno de los creadores de ese issue ya no
  existe, el mensaje de rechazo menciona "Creators", lo que confunde en la reversión de una edición.
- `IssueCreator.__str__` y `EditionCoverArtist.__str__` consultan la base (issue → publishing,
  `edition.short_name`); la página de "objetos protegidos" del admin hace ~2 consultas por crédito.
- Faltan tests de `process_image` para reemplazar una portada existente y para filas antiguas con
  miniatura pero sin imagen.
- No hay forma desde la interfaz de llegar al historial de una edición borrada (el servicio sí puede
  restaurarla).
- Versión del dueño al escribir filas de créditos (menores de revisión):
  - `VERSIONED_RELATION_ROWS` (`comics/signals.py`) copia a mano los `m2m_fields` de
    `TrackedHistory`; derivarlo de `TrackedHistory.tracked` + `versioned_m2m_fields()`.
  - Si un `remove()`/`clear()` falla fuera de un lote, su marcador queda vivo en el hilo y silencia
    borrados directos posteriores de ese dueño; limpiarlo en el siguiente `pre_remove`/`pre_clear`
    o documentar el límite en `note_manager_removal`.
  - Tipos: `relation_owner_field -> ForeignKey`; `origin` como `Model | QuerySet[Model] | None`;
    helpers del test sin `Any`.
  - `relation_row_saving` hace un SELECT extra aunque `update_fields` no incluya el FK del dueño.
  - El test de consultas (`assertLess(len(queries), 20)`) debería comparar 1 vs 5 créditos.
- Los respaldos anteriores a la existencia del historial se restauran sin versión inicial; un comando
  `ensure_history` podría crearlas.
- **Renombrar un issue desde el admin:** `IssueAdmin` deja cambiar `publishing`/`number` de un issue
  al que siguen ediciones, lo que las desincroniza (Gestión, las solicitudes y las importaciones no
  lo permiten). Además, tras un renombrado así, revertir una edición a una versión anterior restaura
  el número viejo con el mismo `issue` (`restoring=True` no pasa por `assign_default_issue`) y la
  desincroniza. Propuesta: campos de solo lectura en el admin si `following_editions_count() > 0`,
  y en la reversión de ediciones rechazarla o volver a asignar el issue por defecto.
- Bloqueo de reversiones de issues (menores de revisión): la regla está escrita dos veces en
  `comics/versions.py` (`revert_to_version` y `version_entries`; sacar un helper); `version_entries`
  pasa un `Issue | None` a `changes_issue_identity` y lee la fila del issue dos veces; falta un test
  con una edición cuyo número tiene espacios ("5 ").

### Lotes de importación (menores de revisión)
- En el formulario de ediciones, "Importar seleccionadas" navega a la página del lote y pierde lo que
  no se haya guardado del formulario; avisarlo en el diálogo o pedir confirmación si hay cambios.
- `manage_imports.py` importa `catalog_answer` y `series_dialog_data` de `manage_editions.py`;
  moverlos a `comics/views/utils.py` o a un `comics/views/catalog_api.py`.
- `series_dialog_data()` devuelve `dict[str, Any]`; usar un `TypedDict`.
- `comics/diagrams.py` no tiene componente para los servicios de primer nivel
  (`comics.import_batch_values`, `comics.editions`), así que el diagrama del README no los muestra.
- `row.is_edited` solo mira `EDITED_KEYS`, pero "Reset to proposal" borra todas las claves (también
  `cover_url`): revisarlo si algo empieza a escribir otras claves.
- El candado del lote se mantiene durante la descarga de cada portada: una acción enviada durante una
  creación espera (si pasa `innodb_lock_wait_timeout` se muestra "el lote está ocupado").
- Carrera conocida: dos transacciones que crean a la vez el mismo issue nuevo pueden escribir los
  créditos de historia de la segunda sobre el issue de la primera (app local, un usuario).
- `djangojs.po` tiene dos entradas que ya no usa ningún JS ("Creators not found in Comi (not added)…"
  y "Cover artists not found in Comi (not added)…"); `test_translations.py` las comprueba, así que hay
  que quitarlas de los dos sitios.

### Catálogos externos (menores de revisión)
- Con Comic Vine (no da número de volumen) el diálogo de publishing conserva la serie por defecto
  `1st`; valorar tratarla como el idioma y la fecha (vacía y obligatoria).
- El borrador guarda el campo oculto `next` (añadirle `data-draft-skip`) y el texto del aviso de
  recuperación ("antes de recargar") no es exacto cuando se vuelve otro día a la misma página.
- Al apilar diálogos, el de abajo sigue en el árbol de accesibilidad: marcarlo `inert`.
- **Formato y tipo de serie a la vez (límite conocido):** cambiar un publishing a un tipo recopilatorio
  mientras otra petición le agrega una grapa puede guardar las dos cosas, porque cada comprobación lee
  el otro lado sin candado. No se pierde nada: esa edición pide corregir su formato la próxima vez que
  se guarde.
- Tipo de serie (menores de revisión): `Publishing.validate_duplicates` convierte cualquier fallo
  de `validate_constraints()` en el mensaje de línea duplicada (correcto mientras solo haya una
  restricción; dejar que el error se propague o filtrar por `DUPLICATE_PUBLISHING_CODE`).
  `Edition.__str__` no muestra el tipo de serie, así que una edición TPB y la del número suelto se
  leen igual en autocompletados y entradas de colección. `Publishing.__str__` consulta las
  editoriales con `Editorial.objects.filter(...)` e ignora el prefetch (N+1 en listas); la etiqueta
  `<dt>Publishing</dt>` de `my_comics/edition_detail.html` no está traducida.
- Admin: dos alias nuevos en el mismo guardado que se normalizan igual (o que la intercalación de
  MySQL considera iguales) dan un `IntegrityError` (500). Gestión ya lo resuelve
  (`BaseEditorialAliasFormSet.clean` rechaza `name_key` repetidos y el `IntegrityError` se muestra como
  error del formulario); el inline del admin (`EditorialAliasInline`) podría usar ese mismo formset.
  En ambos, renombrar una editorial a uno de sus alias borrando ese alias en el mismo guardado requiere
  dos guardados, y borrar un alias y escribirlo de nuevo en una fila nueva del mismo guardado se
  rechaza como alias ya usado.
- Un artista creado con el "+" del selector no se refleja en el resumen de la importación (sigue como
  "no encontrado" hasta reimportar); emitir un evento `comi:artists-created` que
  `catalog_import.js` escuche.
- La clave del alias se trunca a 255 caracteres al guardar, pero las búsquedas usan la clave
  completa; unificar en un helper o rechazar nombres demasiado largos.
- `NameListField` acepta nombres formados solo por marcas combinantes (clave vacía); rechazarlos.
- Tipos: `UniqueNameMixin` con `Any`;
  mensajes de duplicado repetidos en las vistas; `Publishing.IDENTIFIER_FIELDS` e
  `Issue.IDENTIFIER_FIELDS` sin usar.
- Código duplicado: índice de artistas por `name_key` (`ensure_named` y `ArtistMatcher`); el envío POST
  con CSRF ya vive en `catalog_lookup.js`, pero `createArtists` (`catalog_import.js`) y `rememberAlias`
  (`publishing_dialogs.js`) siguen con el suyo y con su propia lectura de errores; `max_length` fijo
  en `EditorialAliasForm`; `RepeatableTextInput.format_value` sin uso real.

### General
- **`makemessages` daña el catálogo:** el comando documentado en el README (sección Traducciones),
  corrido sobre este árbol, reescribe y reordena todo `django.po` (unas 7,000 líneas) y
  `djangojs.po`, marca como obsoletas (`#~`) entradas que se siguen usando ("Community" y
  "Seniority", que `test_translations.py` comprueba, además de "Treasures", "Sagas", "Details" y una
  cadena de JS) y propone traducciones fuzzy equivocadas. Por eso las 14 cadenas de la Cacería se
  añadieron a mano al final de `django.po`. Averiguar por qué no extrae esas cadenas y arreglar el
  comando (o documentar el procedimiento manual) antes de volver a regenerar el catálogo.
- **Edición principal borrada a la vez (mensaje engañoso):** en `IssueSectionForm.apply_to`
  (`comics/forms/catalog.py`), si otra petición borra la edición principal elegida entre la
  comprobación y el guardado, el `IntegrityError` se muestra como "Another issue already has one of
  these ids.". La ventana es muy estrecha y no se guarda nada.
- Guardado automático de la selección del lote (menores de revisión):
  - `to_create` se calcula de dos formas: `count()` en `batch_select_rows` y un `sum(...)` en
    `batch_detail`; sacar la regla "seleccionadas pendientes de crear" a `batches.py` o al QuerySet
    de `ImportBatchRow`.
  - `_json_error` (`manage_imports.py`) no tiene docstring y repite el `JsonResponse({"error": ...})`
    de `manage_editions.py`; moverlo a `views/utils.py` si se reutiliza.
  - Las referencias `#: …import_batch_selection.js` de `djangojs.po` no llevan número de línea
    (escritas a mano); se regeneran con el próximo `makemessages`.
- Corazón en Connectings (menores de revisión):
  - `test_connecting_hunt.py` fija el coste de cada connecting en la lista a exactamente 2 consultas
    (`+ 2`); bastaría con comprobar que no se consultan `WantedEdition` ni `editorials`.
  - En connectings con muchas columnas, el disco de 32 px del corazón tapa buena parte de una celda
    pequeña; escalarlo con la celda (`min(32px, 45%)`) u ocultarlo en celdas estrechas (la lista ya
    ofrece el botón).
  - El `aria-label` del corazón usa `short_name`, que no distingue impresión, año ni idioma: dos
    piezas que solo difieren en eso tienen la misma etiqueta.
  - `Edition.is_compilation` hace un `exists()` por cada edición sin issue: un connecting de
    compilaciones sigue costando una consulta por pieza en el detalle.
- Cacería en cuadrícula (menores de revisión): `test_the_cover_or_a_placeholder` solo cubre el
  placeholder; añadir una edición con `thumbnail`/`image` y comprobar ambos `src`.
- Cacería (menores de revisión):
  - El texto de ayuda "Up to 500 characters" de `WantedEditionNoteForm` lleva el límite escrito a
    mano; usar un msgid con marcador que lea `max_length` del modelo.
  - El chip "Looking for it" se repite en `edition_detail.html` e `includes/edition_row.html`, y el
    marcador "You own it / You own N" en la tarjeta y el diálogo de `hunt_list.html`; sacarlos a
    includes. La Cacería (ahora en cuadrícula de portadas) no indica si la edición es una compilación,
    cosa que sí hace la lista de ediciones.
  - `my_comics.edition_detail` consulta `WantedEdition` con el ORM en la vista; añadir
    `WantedEditionQuerySet.is_wanted_by`. `owned_counts` es una consulta de dominio que vive en
    `views/my_comics.py` y ya la importa `hunt.py`; moverla al QuerySet de `Collection`.
  - La altura del `textarea` de la nota va en `attrs={"style": ...}` del formulario; pasarla a
    `.hunt-note-edit__form textarea` en `collections.css`.
  - Guardar vacía una nota que ya estaba vacía muestra "Note removed."; comparar con
    `form.has_changed()`.
  - Si una nota se rechaza se pierde lo escrito (solo ocurre con una petición manipulada: el
    navegador limita a 500 caracteres y es igual o más estricto que el servidor).
  - Las marcas completadas (`completed_at`) no se pueden borrar desde la interfaz: se acumulan hasta
    que se borra la edición o el usuario. Inofensivo hoy; si molesta, borrarlas al dejar de buscar o
    mostrarlas como historial de cacerías completadas.
  - `set_wanted(True)` reactiva una marca completada con una actualización condicionada al estado
    leído, sin test de concurrencia (se consideró desproporcionado).
  - `NotificationAdmin` no tiene `change_request` en `raw_id_fields`: el formulario del admin carga
    un select con todas las solicitudes (ya estaba así antes de la Cacería).
- Filtros de Gestión → Colecciones (menores de revisión):
  - `_sales_of_outer_row() -> QuerySet` (`comics/models/collections.py`) devuelve un `QuerySet` sin
    parámetro; anotarlo como `QuerySet[Any]` (lo comparten `Collection` y `Collectable`).
  - Falta un test del cambio deliberado de comportamiento: un `tipo` desconocido ahora lista todas
    las piezas con la pestaña "All" activa (antes, lista vacía).
  - `collection_row.html` compara con el literal `'selling'` (como el resto de la plantilla).
  - El filtro `sold` exige que la venta sea del mismo coleccionista (como `with_sold_flag`) y el
    chip "Sold" usa `sold_on` (`with_sale_date`), que no lo comprueba; solo pueden discrepar en filas
    escritas sin pasar por el modelo. Si se quiere que coincidan por construcción, sacar el chip de
    `is_sold`.
  - La lista de Collectables de Gestión no tiene estos filtros (participante, estado, orden); el
    usuario los dejó fuera de esta tanda.
- Bloqueo del borrado de compras vendidas (menores de revisión): `collectable_delete` pasa a
  `date_format` el resultado de `first_sale_date` sin comprobar `None` (hoy no ocurre, porque solo
  una venta protege un collectable; devolver el mensaje genérico si pasa); el texto "no se puede
  borrar… se vendió el …" se arma igual en `collection_delete` y `collectable_delete` (extraer un
  helper en `views/utils.py`); `delete_dialog.html` lee `event.relatedTarget.dataset` sin
  comprobar que exista (abrir el diálogo desde JS sin botón fallaría).
- **Compra ya vendida editable:** las reglas de compra previa (`PreviousTradeRules`) solo se
  comprueban desde la venta. Una compra ya vendida todavía puede cambiar de coleccionista, de
  edición/artículo o pasar a venta, y su venta queda apuntando a una compra inválida (al volver a
  guardarla falla o pierde el vínculo). Rechazar esos cambios si la pieza tiene `next_trades`.
- Reglas de compra previa (menores de revisión): los `clean()` de `CollectionEntryForm` y
  `CollectableEntryForm` son idénticos (sacar un mixin de formulario); en el admin,
  `CollectionForm.filter_previous_trade` usa el coleccionista y la edición guardados, no los
  enviados, así que cambiar ambos y elegir una compra del nuevo da "Select a valid choice";
  `PreviousTradeRules` no declara los atributos que usa (como hace `CurrentValuesMixin`); el test de
  bloqueo compara el SQL exacto; si la carrera se detecta en el `save()` del admin, sale un 500 en
  vez de un error de formulario.
- Collectables: el autocompletado de "compra previa" del admin solo muestra el nombre del artículo,
  así que varias piezas del mismo artículo se ven iguales.
- Collectables, pendientes de la feature:
  - Los coleccionistas solo pueden dar de alta sus piezas; editarlas o borrarlas solo se puede desde
    Gestión (igual que las piezas de cómics).
  - `Article` no tiene miniatura: las listas cargan la imagen completa (en diferido). Añadir una si
    el catálogo crece.
  - Gestión no puede quitar la imagen de un artículo, solo reemplazarla (`FileInput`).
  - Código repetido: las pestañas por tipo de operación (`TYPE_TABS` y sus contadores) están copiadas
    entre `manage_collectables.collectable_list` y `collection_entries.collection_list`, y
    `manage_collectables` importa `CARRY_OVER` y `TYPE_TABS` de otros dos módulos de vistas
    (`PAGE_SIZE` y `RECENT_COUNT` ya viven en `views/listing.py`); moverlas a `views/utils.py` o a
    `TradeChoices`.
- Reemplazar la imagen de una edición o de un artículo, o borrar una edición, deja el archivo viejo en
  `media/` (borrar un artículo ya borra el suyo).
- Menores de la división de `models.py` / `forms.py` en paquetes: `_random_name`
  (`comics/models/base.py`) ya se usa desde dos módulos, renombrarlo a `random_name`;
  `assertNoLogs("comics.models")` en `test_edition_images.py` podría apuntar a
  `comics.models.catalog`; las referencias `#: comics/models.py:NNN` / `comics/forms.py:NNN` del `.po`
  se regenerarán con el próximo `makemessages`. El orden de imports de `comics/models/__init__.py`
  (`# isort: off`) reproduce el orden de registro de los modelos: no reordenarlo.
- `ReadingArcForm` todavía duplica el bucle de estilos de los widgets que ahora está en
  `MaterialFieldsMixin`.
- Dos archivos JS tienen las URLs `/ajax/...` escritas a mano en lugar de usar `{% url %}`:
  `comics/static/js/custom/collection_form_events.js`, `fill_release_date.js`.
- `edition_form` en `comics/views/manage_editions.py`, `evaluate` en
  `comics/achievements/engine.py`, `edition_values` en `comics/catalog_sources/mapper.py`,
  `resolved_credits` en `comics/catalog_sources/batches.py` y `_create_new_artists_once` en
  `comics/catalog_sources/batch_creation.py` son demasiado complejas (`# noqa: C901`); dividirlas
  ahora que hay tests.
- Las excepciones de `comics/catalog_sources/errors.py` y `InvalidTransition` no llevan el sufijo
  `Error` (`# noqa: N818`); renombrarlas si se toca esa zona.
- `comics/views/manage_imports.py` pasa de 700 líneas (727 antes del refactor de los helpers de
  Gestión, 712 después) y mezcla la lista y las acciones del lote (`batch_list`, `batch_new`,
  `batch_create`, `batch_close`, selección, editorial) con la página del lote y la edición y
  resolución de sus filas (`batch_detail` y sus `_chips`/`_summary`/`_row_form`, `batch_edit_row`,
  `batch_reset_row`, `batch_link_row`, `batch_resolve_name`, `batch_clear_name`). Dividirlo en dos
  módulos de vistas, con lo común (`wants_json`, `_json_error`, `answers_busy_batch`, el formateo de
  errores `_error_message` / `_first_form_error` / `_field_errors_message`) en un módulo pequeño de
  helpers.
- Paginación copiada a mano: `hunt.py`, `collection_entries.py`, `manage_editions.py`,
  `change_requests.py`, `collection.py`, `manage_history.py`, `manage_home.py`, `notifications.py` y
  `reviews.py` (en `comics/views/`) siguen armando su `Paginator` +
  `get_elided_page_range(on_each_side=1, on_ends=1)`; pasarlos a `listing.page_context`. Ojo:
  `test_comics_edition_list.py:69` y `test_manage_collection_filters.py:246` parchean el `PAGE_SIZE`
  de su módulo, así que esas vistas tienen que pasar `per_page=PAGE_SIZE` explícito (leído en cada
  llamada) para que el parche siga valiendo.
- Diálogos de Publishings (`comics/views/manage_publishings.py`): `editorial_alias_create_api` sigue
  mostrando cualquier `IntegrityError` como "That alias already exists." (también una FK a una
  editorial borrada mientras tanto); separarlo con `comics.db_errors.is_duplicate_key` como ya hace
  `_create`. Y `publishing_dialogs.js:235` muestra "Check your session and try again" para cualquier
  respuesta sin errores en el cuerpo, lo que confunde ante un 500; cambiarlo por algo neutro como
  "It could not be created. Reload and try again." (con su traducción en `djangojs.po`).
- Borrar una fila junto con su archivo está copiado tres veces: `_delete_with_image`
  (`comics/views/manage_collectables.py`), `_delete_with_photo` (`comics/views/manage_artists.py`) y
  `_delete_with_picture` (`comics/achievements/gestion.py`, que además abre su propio atomic). Extraer
  un helper `delete_with_file(obj, file)` que se llame dentro de una transacción y borre el archivo en
  `on_commit`, en una capa neutral (junto a `PictureModel` en `comics/models/base.py` o un
  `comics/storage.py`), y usarlo en las tres.

## Limitaciones conocidas y seguridad

- **Sin SMTP:** no hay verificación de correo al registrarse ni recuperación de contraseña por correo.
- **Sin límite de intentos** en el login ni en el registro (fuerza bruta, registros de spam).
- **`/media/` se sirve sin autenticación:** cualquiera que tenga la URL (aleatoria, imposible de
  adivinar) puede ver las fotos de perfiles privados.
- **El tamaño de las subidas** se comprueba después de recibir el archivo; un límite duro debe ir en
  el servidor web o proxy.
- **Configuración de producción:** `DJANGO_DEBUG` vale `True` por defecto y `DJANGO_ALLOWED_HOSTS`
  vale `*` si no se definen las variables de entorno (`comic/settings.py`); un despliegue real debe
  definir ambas, además de `DJANGO_SECRET_KEY`.
- **Unicidad de publishings en MySQL:** la regla de línea (título, año, serie, idioma y tipo, con
  los tipos periódicos como una sola línea) es una restricción única funcional
  (`unique_publishing_line`), que necesita MySQL 8.0.13 o posterior. En MariaDB Django la omite
  con solo un aviso del system check y la regla quedaría solo en Python. Deshacer la migración
  `0124` falla mientras haya dos publishings que solo se distingan por el tipo.
- Las re-evaluaciones de logros que lanza Gestión se ejecutan dentro de la propia petición
  (`schedule_for_everyone`); vale para unos cientos de usuarios, más allá habría que pasarlas a una
  tarea en segundo plano.
- **Catálogos externos (v1):** de Metron solo se lee la primera página de la lista de issues de una
  serie (comprobado el 2026-10-11: viene ordenada por número, el #1 primero); el país de la
  editorial solo lo da Metron; Metron lista juntos a los artistas de todas las portadas (para la A se
  proponen los que también dibujan el interior, para las variantes los que aparecen en su nombre);
  las letras de variante (B, C…) son una sugerencia; las impresiones a partir de la 7.ª no existen en
  Comi; el límite propio de peticiones por minuto se cuenta en la caché local de cada proceso. Comic
  Vine no tiene variantes, precio, idioma ni número de volumen.

## Decisiones de producto abiertas

- **Solicitudes de cambio:** confirmar tres reglas que se decidieron al implementarlas: nadie revisa sus
  propias solicitudes; los revisores no pueden rechazar una solicitud ya validada; el autor no ve los
  nombres de quienes la revisaron.
- Los perfiles son **públicos por defecto**; el usuario quizá prefiera privados.
- Los mensajes de contraseña de Django en español usan "usted", mientras que la app usa "tú".
- Los superusuarios nuevos creados con `createsuperuser` solo entran en Coleccionistas (aun así
  acceden a Gestión).
- `speed_force` cuenta las compras que comparten fecha, así que catalogar de una sentada una
  colección antigua puede desbloquearlo.
