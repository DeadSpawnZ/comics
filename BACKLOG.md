# Backlog

Trabajo pendiente, decisiones abiertas y limitaciones conocidas de Comi. Sirve para que una sesión de
trabajo nueva (humana o de IA) tenga contexto suficiente para retomar cualquier punto sin la
conversación que lo originó. Lo que ya está hecho se describe en `PRODUCT.md` (funcionalidades y
negocio) y en el `README.md` (técnico), no aquí.

Cómo trabajar un punto: seguir `CLAUDE.md` (flujo backend con `backend-senior` → `code-reviewer`,
tests solo en MySQL, Ruff una vez por feature, migraciones ensayadas en `comic_refactor` antes de la
base real). Quitar el punto de este archivo en el mismo commit que lo resuelve.

Última actualización: 2026-12-29, con la búsqueda por texto de MyComicShop (`feat/mycomicshop-search`).

## Primera tarea de la próxima sesión

### Probar en el navegador las secciones nuevas de Gestión (PR #15, en `develop`)

Rama `feat/manage-dealers`, fusionada en `develop` con el PR #15 el 2026-12-24 (después de los PR #13 y
#14). Gestión → Participantes, Publishings → Títulos y Editoriales (con sus alias), Artistas (con foto),
Importaciones dentro del grupo Ediciones y Colecciones ordenada por defecto por fecha de operación (lo
más reciente primero). Suite en MySQL tras fusionar `develop`: 1547 tests OK; Ruff limpio; sin
migraciones. Falta verlo: el menú lateral completo (los grupos Ediciones, Publishings y Collectables
juntos, con Marcas y Líneas), los textos en español, la miniatura y el "Quitar" de la foto de un
artista, el aviso de alias que se borran con la editorial, el lápiz de título del diálogo del
publishing como administrador sin superusuario, y las filas sin miniatura de Títulos y Participantes.
Después, PR de release de `develop` a `master`.

### Probar en el navegador las líneas de collectables (marca → línea)

Rama `feat/collectable-lines`, 2026-12-16, fusionada en `develop` con el PR #14 el 2026-12-21. Tres tareas, todas APPROVED en 1 ronda: 1 modelos `Brand` y `ProductLine`, `Article.line`
(opcional, PROTECT) y `Article.code` (opcional; `Article.clean()` exige línea si hay código), migración
`0125_article_product_lines` (solo añade) y admin; 2 Gestión → Marcas y Líneas (lista, alta, edición,
borrado bloqueado si tiene líneas o artículos), línea y código en el formulario y la lista de artículos
de Gestión con filtro por línea; 3 Collectables: filtro por línea (y por marca, desde las páginas de
líneas) en Colección y Artículos, página Líneas con "tienes X de Y" agrupada por marca, detalle de
línea con cuadrícula (lo que no tienes al 50 %), línea y código en el detalle del artículo. Suite en
MySQL: 1407 tests OK; Ruff limpio. `0125` aplicada en la base real el 2026-12-16 (copia previa en
`backups/comic-pre-0125-20261216_212232.sql`; ensayada antes en `comic_refactor`: aplicar con un artículo
en una línea, revertir con esos datos, aplicar). Falta **ver las páginas en el navegador** (nadie las
ha visto) y dar de alta las primeras marcas y líneas.

### Probar en el navegador: filtros arriba en Colección (comics y collectables)

Rama `feat/collection-search` (2026-12-16), fusionada en `develop` con el PR #13 el 2026-12-21. Mis comics → Colección: 32 piezas por página
(4 filas completas de 8 portadas), y el filtro por país de la editorial pasa a ser por idioma
(`Publishing.language`, sin join ni `distinct()`), en la misma fila que la búsqueda y en un
formulario aparte que conserva la letra y la búsqueda. Collectables → Colección: búsqueda y
categoría arriba de la cuadrícula, con las letras debajo. Ya no hay panel de filtros en la columna
lateral de ninguna de las dos. Suite en MySQL: 1304 tests OK; Ruff limpio. Falta verlo: cómo se
envuelve la fila en móvil y en tema oscuro (los estáticos van en la imagen: reconstruirla antes).

### Probar la Cacería en el navegador

Feature nueva (2026-11-16), en `feat/mycomicshop-batch-import`. Tres tareas, todas APPROVED:
1 modelo `WantedEdition` + `0123` (2 rondas de revisión); 2 página Mis comics → Cacería, botón "Lo
busco" en lista y detalle de ediciones, nota editable en la página (1 ronda); 3 comprar una edición
buscada completa la marca (`completed_at`, conserva la nota) y crea una notificación
`hunt_completed` con la acción "Seguir buscándolo", que la reactiva sin tocar la compra (2 rondas).
Commiteado en `1fdc3eb` (feature) y `a22e8d6` (Ruff), en `develop` con el PR #7. Suite en MySQL: 1221 tests OK. La
migración `0123` (crea `comics_wantededition`, añade `notification.edition` y amplía la CHECK de
notificaciones) ya está aplicada en la base real (2026-11-16, copia previa en
`backups/comic-pre-0123-20261116_142810.sql`, ensayada antes en `comic_refactor`: aplicar, revertir
con una notificación de cacería presente, aplicar) y la imagen reconstruida. Falta: **ver las
páginas en el navegador** (nadie las ha visto: icono `travel_explore`, botones en lista y detalle,
la acción de la notificación en la página y dentro del menú de la campana, el texto de la
notificación en español).

**Cacería en cuadrícula de portadas** (2026-11-16, commit `f5f00ff`, APPROVED en 1 ronda): la lista pasó
a tarjetas como las de Colección; la portada de lo que no tienes sale al 50 % de opacidad (100 % al
pasar el cursor o con foco), lo que ya tienes (cacería de reemplazo) sale entera con el trofeo de "La
tienes"; insignia de cacería, indicador de nota y bandera; cada tarjeta es un botón que abre un
diálogo con la nota y su editor, "Ver edición" y "Dejar de buscarla". Falta verla en el navegador
(opacidad y posición de las insignias son propuesta, validarlas; ancho de móvil; tema oscuro).
Arreglado de paso: los diálogos dentro de `.row` (también en Colección) se desplazaban por el gutter
de Bootstrap (`.row > .modal` en `collections.css`).

### Probar en el navegador: selección del lote, recientes, trofeo y corazón, Connectings

Commits `3b78362` (lotes) y `f5f00ff` (Mis comics), 2026-11-16, sin push; suite en MySQL 1273 OK, Ruff limpio; imagen reconstruida.
- **Lotes de importación:** las casillas de las variantes se perdían al guardar cualquier otro
  formulario de la página (p. ej. "Guardar cambios" de una variante). Ahora cada cambio de casilla se
  guarda solo (`js/custom/import_batch_selection.js` → `batch_select_rows` con JSON) y los demás
  formularios del lote esperan a que termine (si falla, no se envían y el estado lo dice). APPROVED
  en 1 ronda. Probar: marcar/desmarcar y guardar una variante, "Crear seleccionadas" justo después
  de un cambio, "Cerrar lote" con un guardado fallido, y que logout/idioma no esperen.
- **Mis comics → Ediciones:** bloque "Agregadas recientemente" con las 5 últimas ediciones (Gestión
  sigue con 10), solo en la primera página sin filtros.
- **Trofeo y corazón:** en la lista de ediciones de Mis comics, "La tienes" es un trofeo amarillo
  relleno (con "×N" si hay varias copias; en tema claro lleva un borde oscuro fino para el
  contraste) y la cacería es un corazón que también es el botón (gris de contorno / rojo relleno).
  Cada uno tiene su columna fija (`.edition-row` en `manage.css`), vacía si no aplica. El corazón
  sustituye al marcador en el detalle de la edición y en la Cacería. Probar: alineación entre filas,
  ancho de móvil, tema claro/oscuro y que el borde del trofeo se vea bien.
- **Connectings:** cada pieza que falta tiene el corazón para buscarla (en la esquina de la celda y
  en la lista "Piezas que faltan"), y el encabezado dice "Buscas X de Y". APPROVED en 1 ronda.

### Probar los filtros de Gestión → Colecciones en el navegador

Feature nueva (2026-11-16), commit `c889bdc`, en `develop` con el PR #7. Una tarea, APPROVED
en 1 ronda. La lista de piezas de Gestión (`collection_list` en `comics/views/collection_entries.py`)
gana: selector de participante (`participant`: id de dealer o `none`), selector de estado (`status`:
`owned` / `sold` / `unlinked`, en `TradeQuerySet.with_status`), selector de orden (`sort`, a la
derecha de las pestañas) y los chips "Sold" y "No purchase linked" en cada fila. La búsqueda de texto
pasa a ser solo por título. Sin migraciones. Suite en MySQL: 1246 tests OK; Ruff limpio. Falta: **ver
la página en el navegador** (nadie la ha visto: las dos filas de la barra, cómo se envuelve en
pantallas estrechas, que cambiar el orden conserve los filtros, "Clear", los chips y los textos en
español), reconstruyendo antes la imagen porque los estáticos y las traducciones van dentro de ella.
La maqueta aprobada por el usuario está en https://claude.ai/artifact/P8dB26MYBQ2RogrBmsarro.

### Probar los lotes de importación desde MyComicShop (en `develop` con el PR #7)

Rama `feat/mycomicshop-batch-import` (sale de `develop` tras el PR #6; fusionada con el PR #7). Spec en "Próximas
features → Lotes de importación desde MyComicShop". Todas las tareas están APPROVED y en staged
(2026-11-01/02): 1 modelos + `0122` (sin aplicar); 2 servicio del lote (`batches.py`); 3 alta de
ediciones en `comics/editions.py`; 4 creación de filas (`batch_creation.py`, "preseleccionar, pero
nunca inventar"); 5a página del lote (resolver nombres, crear, vincular, cerrar); 5b elegir/cambiar
publishing con recálculo y selección de filas; 5c valores del lote y de cada fila
(`comics/import_batch_values.py`); 6 casillas e "Importar seleccionadas" en el diálogo de series
(`catalog_series_dialog.js`, separado de `catalog_import.js`) y "Nuevo lote" en Gestión →
Importaciones. Suite MySQL: 1137 OK. No hay tests de JS: el diálogo no se ha probado en un navegador.

Commiteado en `55dfcc1` (feature) y `c316d32` (Ruff). La migración `0122` ya está aplicada en la base
real (2026-11-01, copia previa en `backups/comic-pre-0122-20261101_185727.sql`, ensayada antes en
`comic_refactor`) y la imagen reconstruida. Falta: probar en el navegador (crear un lote desde el
formulario de ediciones y desde Importaciones, resolver nombres, editar valores, crear, vincular);
El push y el PR a `develop` ya están hechos (PR #7).

MINOR que quedaron de las revisiones (para después):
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
  y "Cover artists not found in Comi (not added)…").

### Terminar la tanda de integridad de datos (rama `chore/adjustments`)

Commiteada (bloqueo del borrado de compras vendidas, reglas de compra previa compartidas, bloqueo de
la reversión de serie/número de un issue con ediciones, versión del dueño al escribir filas de
créditos). La migración `0121` ya está aplicada en la base real (2026-10-31, copia previa en
`backups/comic-pre-0121-20261031_174524.sql`) y la imagen reconstruida. Falta probar en el navegador
los diálogos bloqueados de borrado (hay 15 compras de cómics vendidas; ningún collectable vendido) y
de reversión.

### Probar la fecha de salida propuesta

**Probar en el navegador la fecha de salida propuesta desde el publishing** (commit `7af8afd`).
Antes hay que reconstruir la imagen, porque los estáticos van dentro de ella. El cambio no tiene
migraciones.

En el formulario de alta de ediciones de Gestión (`/gestion/ediciones/nueva/`), la fecha de salida
debe tomar la fecha de inicio del publishing en estos casos:
- al elegir un publishing en el selector;
- al cambiar a otro publishing;
- al crear uno con el diálogo "+";
- al entrar desde "Nueva edición" de la página de un publishing.

En cambio, la fecha **no** debe cambiar en estos casos:
- si la fecha se escribió a mano;
- si la puso el importador de Metron/Comic Vine;
- si viene de un borrador recuperado;
- si el formulario volvió con errores;
- si se está editando una edición existente.

La lógica está en `comics/static/js/custom/edition_form.js` (sección "Release date"). Las fechas
salen de `form_data.publishingDates` y `fillReleaseDate` en `comics/views/manage_editions.py`.

## En curso

### Solicitudes de cambio y catálogos externos (en `develop`)

Todo está en `develop` (PR #5, que también trajo `chore/codegraph` y `feat/mycomicshop-import`) y
desplegado en local. Falta:

- **Probar en el navegador:**
  - el importador de Metron/Comic Vine y el panel "Números de identificación" de issues y
    publishings;
  - los diálogos para crear publishing, título y editorial desde el formulario de edición, y el
    borrador del formulario (`js/custom/form_draft.js`);
  - las ayudas del importador: campos obligatorios marcados, recordar alias de editoriales y crear
    los artistas que faltan.
- **Publicar:** PR `develop` → `master` (`chore/adjustments` ya está en `develop` por el PR #6).
- **Confirmar con el usuario** tres decisiones que tomó el implementador: nadie revisa sus propias
  solicitudes; los revisores no pueden rechazar una solicitud ya validada; el autor no ve los nombres
  de quienes la revisaron.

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
2. ~~**Editoriales y sus alias** (alta)~~: resuelto en el PR #15 (Gestión → Publishings →
   Editoriales, CRUD con los alias dentro del formulario de la editorial y conteo de publishings; borrar
   una editorial que algún publishing usa se bloquea, porque `Publishing.editorials` es M2M y la base de
   datos no lo protege). Pendiente menor: el conteo no enlaza porque la lista de publishings no tiene
   filtro por editorial; el selector de editoriales del diálogo del publishing no tiene lápiz de edición
   (es de selección múltiple con chips y `related_links.js` solo sigue un valor).
3. ~~**Títulos** (alta)~~: resuelto en el PR #15 (Gestión → Publishings → Títulos, CRUD
   con conteo de publishings; el lápiz del diálogo abre esa página para todo usuario de Gestión).
   Pendiente menor: el conteo no enlaza porque la lista de publishings no tiene filtro por título.
4. ~~**Artistas** (alta)~~: resuelto en el PR #15 (Gestión → Artistas, CRUD con foto y
   conteo de créditos de historia, de portada y firmas; el nombre no puede coincidir con otro ignorando
   mayúsculas, acentos y espacios). Pendiente: **fusionar duplicados** no existe en ningún lado; los
   chips no enlazan porque ninguna lista de Gestión filtra por artista; el selector de artistas del
   formulario de la edición no tiene lápiz de edición (sus chips los crea también `edition_form.js`).
   Fotos: las subidas antes de pasar a `PictureModel` conservan su nombre y su EXIF hasta que
   se reemplacen; borrar un artista desde el admin de Django deja el archivo en disco (igual que en
   perfiles y logros).
5. **Estadísticas de colección** (media): la página `admin/comics/collection/stats/`
   (`CollectionAdmin.stats_view`) no tiene equivalente en Gestión.
6. **Logros otorgados** (`UserAchievement`, baja): otorgar o quitar uno a mano solo en el admin. Los
   calculan las reglas; sirve solo para corregir.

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
  o alias, y en el resumen de la importación elegir un artista existente con "Recordar como alias".
- **Portada importada descargada de nuevo al reenviar:** la descarga ocurre en `clean()` del
  formulario de edición, así que si el formulario vuelve con errores (p. ej. de la sección del issue)
  la portada se descarga otra vez en cada envío. Valorar guardarla temporalmente (o en caché) la
  primera vez, o descargarla solo cuando todo el formulario es válido.
- **Tipo de serie al importar:** el importador crea los publishings como `ongoing`. Rellenar
  `Publishing.series_type` desde el tipo de serie de Metron (ya se lee para el formato de la
  edición, `FORMAT_BY_SERIES_TYPE`) y desde MyComicShop, cuyos títulos de serie llevan el formato
  como sufijo (" TPB", " HC"): quitarlo del título propuesto y usarlo como tipo. Valorar también que
  el emparejamiento de publishing por título tenga en cuenta el tipo.
- **Revisar el tipo de 28 publishings "ongoing"** que solo o en parte tienen ediciones TPB/HC (son
  datos anteriores al tipo de serie; ver `PRODUCT.md`, "Tipo de serie y formato"):
  - 25 solo tienen ediciones recopilatorias (23 en TPB y 2 en HC llamadas "Omnibus"): lo normal es
    darles el tipo recopilatorio que les toque.
  - 3 mezclan formatos: Aliens Depredador La Más Mortal de las Especies (2011), Robocop vs. Terminator
    (1992) y La Mole Artbook (2020). Un tipo recopilatorio no admite sus ediciones sueltas: decidir si
    se separan en dos publishings o se quedan como están.
- Con Metron y Comic Vine, impresión, ratio (salvo cuando el nombre de la variante lo dice, p. ej.
  "1:25"), exclusivas de tienda/evento y país siguen siendo manuales (MyComicShop sí los propone).

### Importar desde MyComicShop (en `develop`)

Implementado (ver `PRODUCT.md`) y en `develop` con el PR #5. Falta:

- **Probar en el navegador** (la migración `0116` ya está aplicada en la base real) con los TID `57389539`
  (Batman Spawn) y `65211284` (Vampirella X Witchblade): modal, teclado, importar una RI, una
  exclusiva con tirada y una 2.ª impresión, re-importar otra portada, portada ya existente
  deshabilitada, errores (TID `1`, texto no numérico) y que Metron/Comic Vine sigan igual.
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
  - **Bug (2026-12-20): sufijo de impresión como variante.** En los TPB/HC MyComicShop etiqueta la
    edición como "1-1ST" y `split_label` toma todo lo que sigue al número como variante, así que la
    edición queda con variante `-1ST` (la impresión ya se rellena aparte). Pasó en las ediciones
    1078 (Marvel vs. DC, 1996, TPB) y 1094 (Superman vs. Predator, 2001, TPB); el usuario las
    corrige a mano. Arreglo: reconocer un sufijo de impresión (`-1ST`, `-2ND`, `-3RD`…) en
    la etiqueta, quitarlo de la variante y usarlo como impresión si la nota no la da. Si no queda
    nada, la variante va vacía (una edición sin otras variantes no lleva letra).
- **Menores:** re-importar en una edición su propio IVID avisa de que ya existe una edición con ese
  ID (la consulta no sabe qué edición está abierta); el panel "Identification numbers" no muestra el
  IVID; la caché de la serie y el `throttle` usan la `LocMemCache` por proceso (sin `CACHES`
  configurado), así que con varios workers la búsqueda tras el modal puede volver a pedir la página.
- **Coincidencia probable + "Vincular"** (rama `chore/adjustments`, ver `PRODUCT.md`): falta probarlo en el
  navegador con el TID `19609941` (Image United). Límites: no compara qué tienda o evento es (solo
  si es exclusiva o no) ni normaliza números ("01" ≠ "1"); sin publishing emparejado (o con varios)
  no hay candidatas; las exclusivas casi nunca tendrán candidata, porque el sufijo de MyComicShop
  ("B&N", "CUSTOM.B") rara vez coincide con la letra de Comi (solo se pierden coincidencias, nunca
  se inventan). `catalog_import.js` pasa de 900 líneas: separar el diálogo de series en su propio
  módulo.
- **TID en `Publishing`** (rama `chore/adjustments`, migración `0120` ya aplicada en la base real,
  ver `PRODUCT.md`). Falta: guardar la edición importada desde MyComicShop en un publishing ya existente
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
- **Para más adelante:** importar como solicitudes de cambio. Importar varias variantes de golpe: ver "Lotes de importación desde
  MyComicShop".

### Lotes de importación desde MyComicShop (diseño aprobado el 2026-10-31, implementado: ver arriba)

Crear varias ediciones de una serie de MyComicShop (TID) con un paso de revisión antes de guardar.
Resuelve tres límites de hacerlo desde el formulario de una edición o en automático: cada edición
tiene sus propios artistas de portada; los créditos salen de una regex sobre texto libre y pueden
venir cortados o mal; y en automático no se puede configurar nada antes de guardar.

Rama: `feat/mycomicshop-batch-import` desde `develop`, **después** de fusionar el PR #6 (usa el modal
de variantes, "Vincular" y el TID de `chore/adjustments`).

Decisiones del usuario:
- El lote se guarda en la base (sobrevive a recargas; se puede dejar a medias).
- Las variantes "probables" se pueden vincular **o** crear como edición nueva (por si la coincidencia
  es falsa); salen sin marcar. Las que ya tienen su IVID (`existing`) no se pueden importar.
- Si el issue de un número ya existe, sus artistas de historia **no se tocan** (solo se muestran).
- Solo Gestión (`management_required`, Administrators) de momento.
- `ArtistAlias` (recordar correcciones de nombres entre lotes) va en la fase 2.

Datos que ya hay: una página de serie (`mycomicshop.fetch_series`, cacheada) trae todas las
variantes con su texto ya leído (`McsDetails`), así que el lote hace una sola petición a MyComicShop;
las portadas se descargan al crear cada edición (`catalog_cover_url`, `download_cover`). Los artistas
de historia son del issue (`Issue.creators`), los de portada de cada edición
(`Edition.cover_artists`); `SourceCredit.uncertain` marca los nombres adivinados y
`ArtistMatcher.match` separa los que no coinciden con ningún artista.

Flujo:
1. Modal de variantes: una casilla por variante y "Importar seleccionadas" crea el lote y lleva a su
   página. Límite propuesto: 30 variantes por lote (las portadas se descargan en la misma petición).
2. Página del lote (Gestión → Importaciones): valores del lote (publishing, formato, rareza, fecha de
   salida, notas) que heredan todas las filas; un grupo por número con su issue (existente o
   nuevo) y sus artistas de historia, una vez; una fila por variante con letra, impresión, ratio,
   tirada, exclusivas, precio, miniatura, artistas de portada, el texto original de MyComicShop y el
   aviso "posible coincidencia" con su "Vincular". Cada campo de fila hereda del lote salvo que se
   cambie. "Guardar cambios" guarda la revisión sin crear nada.
3. Nombres: cada nombre sin coincidencia o adivinado se resuelve **una vez por lote** (asociar a un
   artista existente, crear artista nuevo o descartar) y se aplica a todas sus filas. Una fila con
   nombres sin resolver no se puede crear.
4. "Crear seleccionadas": cada fila pasa por `EditionManageForm` (+ `IssueSectionForm` para los
   artistas de historia de un issue nuevo), con su propia transacción, `history_batch` y `LogEntry`.
   Las válidas se crean, las que fallan se quedan con su error, las creadas enlazan a su edición. Los
   artistas nuevos se crean antes, una vez. Al terminar, el TID se rellena en el publishing si estaba
   vacío (como en `link_mycomicshop_edition`).

Tareas (una por `backend-senior`, en orden):
1. Modelos y migración: `ImportBatch` (creado por, TID, título/año/editorial de la serie, publishing,
   valores del lote en JSON, resoluciones de nombres en JSON, estado abierto/cerrado, fechas),
   `ImportBatchNumber` (lote, número, issue existente o None, artistas de historia propuestos) e
   `ImportBatchRow` (lote, IVID único por lote, etiqueta, orden, propuesta en JSON, cambios en JSON,
   tipo de coincidencia y ediciones probables, seleccionada, estado pendiente/creada/error,
   errores, edición creada con `SET_NULL`). Sin historial.
2. Servicio `comics/catalog_sources/batches.py`: crear el lote desde un TID y una lista de IVIDs
   (una `fetch_series`; por variante `to_source_issue` + las piezas del mapper (`edition_values`), sin
   `build_proposal`, que vuelve a buscar el publishing y el issue; un solo `ArtistMatcher`; consultas
   fijas, no por variante), valores efectivos de una fila (lote + cambios), nombres
   pendientes y aplicar una resolución.
3. Sacar el alta de ediciones de la vista (`_save_edition` y la lógica de issue de `edition_form` en
   `comics/views/manage_editions.py`) a un servicio reutilizable, sin cambiar el comportamiento.
4. Crear las filas del lote con ese servicio (lo del paso 4 del flujo):
   `comics/catalog_sources/batch_creation.py` (`create_rows`, `link_row`). Los artistas nuevos se
   crean con el nombre corregido de la resolución (`new_name`) y la resolución pasa a "artist".
   "Preseleccionar, pero nunca inventar": si el catálogo no dice nada de impresión/formato/rareza,
   la fila toma lo que preselecciona la página de Gestión (1st, common y el formato habitual del
   tipo del publishing del lote, que no es inventado: sale del publishing que eligió el usuario, y la
   página del lote lo enseña como "preseleccionado" antes de crear); si dio un
   valor que Comi rechazó (7th+, tipo de serie sin formato; `proposal["rejected"]`), la fila falla
   en ese campo hasta que lo den los valores del lote o la fila. Fecha de salida y precio nunca se
   rellenan. La fila que crea el issue de un número lo deja como issue del número. Vincular no
   guarda su error en la fila (se responde al momento).
5. Vistas, URL y plantilla de la página del lote; lista de lotes en Gestión.
6. Modal: casillas, "Importar seleccionadas" y JS (separar antes el diálogo de series de
   `catalog_import.js`, que pasa de 900 líneas).

Fase 2: `ArtistAlias` (texto de origen → artista, como `EditorialAlias`) rellenado con las
resoluciones y usado por `ArtistMatcher`; "Editar completa" de una fila en un diálogo con todos los
campos de la edición.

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
  restricción; dejar que el error se propague o filtrar por `DUPLICATE_PUBLISHING_CODE`); el alias
  `Publishing.PERIODICAL_TYPES` solo lo usa un test (importar `PERIODICAL_SERIES_TYPES`).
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
- Tipos: `_create(...) -> Model | None` genérico con `TypeVar`; `UniqueNameMixin` con `Any`;
  mensajes de duplicado repetidos en las vistas; `Publishing.IDENTIFIER_FIELDS` e
  `Issue.IDENTIFIER_FIELDS` sin usar.
- Código duplicado: índice de artistas por `name_key` (`ensure_named` y `ArtistMatcher`), envío POST
  con CSRF y lectura de errores en `catalog_import.js` y `publishing_dialogs.js`; `max_length` fijo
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
- Reemplazar o borrar la imagen de una edición o de un artículo deja el archivo viejo en `media/`.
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
  `test_comics_edition_list.py:69` y `test_manage_collection_filters.py:226` parchean el `PAGE_SIZE`
  de su módulo, así que esas vistas tienen que pasar `per_page=PAGE_SIZE` explícito (leído en cada
  llamada) para que el parche siga valiendo.
- Diálogos de Publishings (`comics/views/manage_publishings.py`): `editorial_alias_create_api` sigue
  mostrando cualquier `IntegrityError` como "That alias already exists." (también una FK a una
  editorial borrada mientras tanto); separarlo con `comics.db_errors.is_duplicate_key` como ya hace
  `_create`. Y `publishing_dialogs.js:233` muestra "Check your session and try again" para cualquier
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

- Los perfiles son **públicos por defecto**; el usuario quizá prefiera privados.
- Los mensajes de contraseña de Django en español usan "usted", mientras que la app usa "tú".
- Los superusuarios nuevos creados con `createsuperuser` solo entran en Coleccionistas (aun así
  acceden a Gestión).
- `speed_force` cuenta las compras que comparten fecha, así que catalogar de una sentada una
  colección antigua puede desbloquearlo.
