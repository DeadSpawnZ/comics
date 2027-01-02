# Comi: producto

Qué hace Comi y con qué conceptos trabaja: funcionalidades, conceptos del catálogo, roles y áreas, y
cómo funcionan los logros. La descripción técnica (arquitectura, esquema de datos, instalación,
respaldos y desarrollo) está en el [`README.md`](README.md); el trabajo pendiente, las decisiones
abiertas y las limitaciones conocidas, en [`BACKLOG.md`](BACKLOG.md).

**Contenido:** [Funcionalidades](#funcionalidades) · [Conceptos del catálogo](#conceptos-del-catálogo) ·
[Roles y áreas](#roles-y-áreas) · [Logros](#logros)

## Funcionalidades

- **Catálogo** de editoriales, títulos, publishings, issues, ediciones (variantes, reimpresiones,
  compilaciones) y artistas. Se mantiene desde **Gestión**, un área propia separada del admin de
  Django.
- **Importación desde catálogos externos:** el formulario de ediciones de Gestión se puede precargar
  desde [Metron](https://metron.cloud) (fuente principal), [Comic Vine](https://comicvine.gamespot.com)
  (respaldo) o [MyComicShop](https://www.mycomicshop.com), para las variantes que no están en los otros
  dos (incentivos, exclusivas de tienda o convención…): con el `TID` de la serie se abre un modal con
  todas sus portadas, se elige una y se rellenan variante, ratio, impresión, tirada y exclusivas.
  En series muy largas conviene escribir una búsqueda ("Spawn 265", o pegar su URL) en el mismo cuadro:
  el modal muestra solo esos resultados, agrupados por serie, y cada uno conserva el `TID` de la suya.
  Si MyComicShop bloquea a Comi, se puede subir la página de resultados (o de la serie) guardada desde
  el navegador; el archivo solo se lee, no se guarda.
  El modal marca como "Posiblemente en Comi" las ediciones ya catalogadas que parecen ser esa portada
  (mismo publishing, número y letra, misma condición de exclusiva y la impresión si MyComicShop la
  indica) y que aún no tienen ID de MyComicShop; "Vincular" guarda ese ID en la edición (como una
  versión más del historial). El `TID` queda guardado en el publishing (al crearlo desde la
  importación o al vincular una portada, si no tenía otro) y empareja la serie antes que el título.
  Desde los mismos diálogos se crean el publishing, el título, la editorial y los
  artistas que falten. Las editoriales tienen alias para emparejar los nombres de cada fuente.
- **Lotes de importación desde MyComicShop** (Gestión → Importaciones): en el modal de una serie se
  marcan varias variantes y "Importar seleccionadas" crea un lote, guardado en la base, que se revisa
  antes de crear nada: valores comunes para todas las variantes, cambios por variante, cada nombre
  de artista sin coincidencia se resuelve una vez para todo el lote (asociar, crear o descartar) y
  las posibles coincidencias se pueden vincular. Las casillas de las variantes se guardan solas en
  cada cambio. "Crear seleccionadas" crea cada edición con su propia transacción y su versión en el
  historial; las que fallan se quedan con su error.
- **Colección personal** ("Mis comics"): compras y ventas de cada edición (con participante, precio y
  valoración; los participantes, las tiendas o personas a las que se compra o vende, son privados de
  cada usuario), firmas de artistas, lo que se tiene y lo que falta de cada publishing. También
  **arcos de lectura** (issues en orden, de varias series), **connectings** (portadas que forman una
  imagen mayor) y **collectables** (figuras, prints, pines, accesorios...: un catálogo de artículos
  compartido y las piezas que compra o vende cada coleccionista).
  En la lista de ediciones de Mis comics, lo que se tiene es un trofeo amarillo (con el número de
  copias) y lo que se busca un corazón rojo, cada uno en su columna; las 10 últimas ediciones
  agregadas salen primero en la primera página sin filtros, igual que en Gestión.
- **Cacería:** cada coleccionista marca con el corazón ("Lo busco") las ediciones que quiere
  conseguir, desde la lista o el detalle de ediciones y desde las piezas que le faltan de un
  connecting, y las ve juntas en Mis comics → Cacería: una cuadrícula de portadas en orden
  alfabético, atenuadas mientras no las tiene, cada una con un diálogo para su nota. Se puede buscar
  una edición que ya se tiene (otra copia o una en mejor estado; sale entera, con su trofeo). Al
  registrar la compra de una edición buscada, sale de la cacería y el comprador recibe una
  notificación desde la que puede seguir buscándola (con su nota) sin deshacer la compra.
- **Historial de versiones** de issues y ediciones: cada guardado es una versión (quién, cuándo,
  motivo), sea cual sea su origen. Cualquier versión se puede restaurar desde Gestión.
- **Solicitudes de cambio:** los coleccionistas proponen correcciones o altas de issues y ediciones;
  los revisores las validan y los administradores las aprueban. Al aprobarse se aplican como una
  versión más del historial. El autor recibe un aviso en cada paso.
- **Logros** con niveles, categorías y ventanas de tiempo. La regla de cada logro está en el código;
  textos, íconos, niveles y categorías se editan en Gestión.
- **Perfiles** públicos o privados con avatar y logros, **notificaciones** (campana de la barra
  superior) y **anuncios** de Gestión a todos o a ciertos roles.

## Conceptos del catálogo

| Concepto | Qué es |
| --- | --- |
| **Editorial** | La casa que publica (Marvel, DC, Panini…). Puede tener alias con los nombres que le dan Metron o Comic Vine. |
| **Title** | Un nombre que agrupa varios publishings, por ejemplo los volúmenes de una misma cabecera. |
| **Publishing** | Una serie concreta: nombre, volumen (`serie`), idioma, año de inicio y editoriales. Es lo que Metron llama *series* y Comic Vine *volume*. |
| **Issue** | El contenido de un número (la historia): número, sinopsis y creadores. Es único por publishing y número. |
| **Edition** | La pieza física, lo que se suele llamar "un cómic": portada o variante, impresión, formato, precio de portada, fecha de salida e imagen. Apunta al issue que contiene; si es una compilación, a varios issues en orden. Puede pertenecer a un publishing distinto al del issue (reediciones, ediciones extranjeras). |
| **Artist** | Creadores del interior (`IssueCreator`) y artistas de portada (`EditionCoverArtist`). No se puede borrar mientras tenga créditos. |
| **Collection** | Una compra o una venta de una edición por un coleccionista. Una venta apunta a la compra que cierra (`previous_trade`). |
| **Article** | Un artículo del catálogo de collectables (figura, print, pin…), compartido por todos. Se mantiene desde Gestión. |
| **Collectable** | Una compra o una venta de un artículo por un coleccionista. Como en `Collection`, una venta apunta a la compra que cierra (`previous_trade`). |

### Tipo de serie y formato

El **tipo de serie** de un publishing dice qué formato tienen normalmente sus ediciones, y es el que
se propone al dar de alta una edición en Gestión:

| Tipo de serie del publishing | Formato propuesto |
| --- | --- |
| Ongoing series, Limited series, One-shot, Annual | Grapa (*single issue*) |
| Magazine | Revista |
| Trade paperback, Graphic novel | TPB |
| Hardcover, Omnibus | HC |

Es solo una propuesta para ediciones nuevas: nunca reemplaza un formato elegido a mano, traído por la
importación o recuperado de un borrador, ni toca una edición guardada. En un lote de importación manda
el formato de la variante (el cambiado a mano o, si no lo hay, el valor común del lote y luego el del
catálogo); si nadie dice nada se usa el propuesto por el tipo del publishing, que la página del lote
muestra como "preseleccionado" antes de crear.

**Combinaciones rechazadas:** un publishing recopilatorio (Trade paperback, Hardcover, Omnibus, Graphic
novel) no admite ediciones en formato grapa, prestige, ashcan ni revista; sí TPB, HC (un HC en
una línea de TPB es válido) y digital. Tampoco se puede cambiar un publishing a un tipo recopilatorio
mientras tenga ediciones en esos formatos. Al revés sí se permite: un publishing periódico puede tener
una edición TPB o HC. La regla vale en Gestión, el admin, los lotes, las solicitudes de cambio y al
restaurar una versión.

### Edición principal de un issue

Un issue puede tener muchas ediciones; la **edición principal** es la que lo representa donde se
muestra el issue y no una edición concreta: su portada es la que sale en los **arcos de lectura** y en
los elementos de una **compilación**. En los formularios de Gestión de ambos, cada elemento lleva su
portada, su título y el mes y año de salida de la edición principal, y al elegir un issue se ve esa
misma información antes de agregarlo; la página pública de una compilación muestra igual sus issues.
Se calcula sola, entre las ediciones del propio issue, en este orden:

1. la portada A normal: variante A, 1.ª impresión, sin ratio ni exclusiva de tienda o evento, en el
   publishing del issue;
2. si no hay, otra portada normal de 1.ª impresión (las del publishing del issue antes que las de otros,
   como las ediciones extranjeras);
3. si tampoco hay, la primera que se dio de alta.

Los empates los gana la que se dio de alta primero. No se usa "la primera dada de alta" como regla
general porque a menudo se cataloga una variante antes que la A.

**Elección manual:** en el formulario de ediciones de Gestión, "Datos del issue" → "Edición principal"
(solo aparece si el issue tiene más de una edición; también está en el admin). Una elección manual
gana siempre, y "Automática (…)" vuelve a la regla. Solo vale mientras la edición siga siendo de ese
issue: si se borra, pasa a otro issue o se convierte en compilación, el issue vuelve a la automática. Si en el
mismo guardado se elige una edición principal y se cambia la edición a otro issue, se rechaza cuando
la elegida no pertenece a ese otro issue; si lo que se eligió fue "Automática (…)", no se aplica a
ninguno: cada issue conserva la elección que tenía.

**Sin portada:** si la edición principal no tiene miniatura se muestra la de la siguiente en el mismo
orden que sí tenga (la fecha sigue siendo la de la principal); si ninguna tiene, sale un icono
genérico.

La elección forma parte del historial de versiones del issue; al restaurar una versión cuya edición
principal ya no existe o ya no es del issue, queda en automática. No se puede proponer en las
solicitudes de cambio.

## Roles y áreas

Los roles son grupos de Django; las vistas comprueban permisos, nunca nombres de grupo
(`comics/roles.py`). Se recrean con `manage.py ensure_roles`.

| Rol | Puede |
| --- | --- |
| **Collectors** | Todo usuario registrado: su colección, perfil, notificaciones y proponer cambios. |
| **Reviewers** | Además, validar o rechazar solicitudes en el área de revisión. |
| **Administrators** | Además, entrar en Gestión y aprobar solicitudes. |
| Superusuarios | Todo lo anterior y el admin de Django, que es solo para ellos. |

| Ruta | Área |
| --- | --- |
| `/comics/` | Mis comics: colección, ediciones, cacería, arcos, connectings y solicitudes propias |
| `/collectables/` | Collectables propios (las piezas que se conservan) y catálogo de artículos |
| `/perfil/`, `/u/<usuario>/` | Perfil propio y perfiles de otros usuarios |
| `/notificaciones/` | Notificaciones |
| `/revisiones/` | Cola de revisión de solicitudes (Reviewers y Administrators) |
| `/gestion/` | Gestión: catálogo, colecciones, artículos y collectables, arcos, connectings, historial, logros y anuncios (Administrators) |
| `/admin/` | Admin de Django (superusuarios) |

## Logros

Cómo se gana cada logro está en el código (`comics/achievements/rules.py`); nombre, textos, ícono, niveles con sus umbrales, si es secreto y si está activo se editan en Gestión → Logros. Cada logro nuevo llega con una migración que crea su registro.

Los logros por fecha (como «Veterano», por años de antigüedad) solo se revisan al iniciar sesión o al correr `award_achievements` (ver [README](README.md#logros)): quien no vuelve a iniciar sesión no los recibe hasta entonces. No se usan programadores del sistema (cron, Programador de tareas de Windows); las tareas periódicas tienen que vivir dentro de la app o del stack de Docker (pendiente en `BACKLOG.md`).
