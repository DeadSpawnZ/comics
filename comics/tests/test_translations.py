"""Spanish translations of the texts added with the bug fixes, checked against OUR catalog only.

Going through Django's translation machinery would not prove anything: Django merges its own `es`
catalog as a fallback, and that one already translates e.g. "Unknown" as "Desconocido". So the
project's .po is compiled here with msgfmt (the same tool compilemessages uses) and read with the
standard gettext module, with no fallback. It needs GNU gettext: it runs in the Docker image (the
authoritative test run) and is skipped where msgfmt is not installed."""

import gettext
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

SPANISH_PO = Path(settings.BASE_DIR) / "locale" / "es" / "LC_MESSAGES" / "django.po"
SPANISH_JS_PO = SPANISH_PO.with_name("djangojs.po")

NEW_TRANSLATIONS = {
    "Unknown": "Desconocido",
    "Your username and password didn't match.": "El usuario y la contraseña no coinciden.",
    "Log in to continue.": "Inicia sesión para continuar.",
    # Format of an edition and its publishing's series type.
    (
        "“%(series_type)s” publishings cannot have “%(format)s” editions: change the format or choose another "
        "publishing."
    ): (
        "Un publishing de tipo “%(series_type)s” no puede tener ediciones en formato “%(format)s”: cambia el "
        "formato o elige otro publishing."
    ),
    # Main edition of an issue.
    "Main edition": "Edición principal",
    "Automatic (%(edition)s)": "Automática (%(edition)s)",
    "The main edition must be one of the editions of this issue.": (
        "La edición principal debe ser una de las ediciones de este issue."
    ),
    "The chosen main edition belongs to another issue: this edition is saved on %(issue)s.": (
        "La edición principal elegida pertenece a otro issue: esta edición se guarda en %(issue)s."
    ),
    # Accounts (login page, registration) and error pages.
    "Email": "Correo electrónico",
    "Confirm password": "Confirmar contraseña",
    "A user with that email already exists.": "Ya existe un usuario con ese correo electrónico.",
    "Don't have an account?": "¿No tienes cuenta?",
    "Create account": "Crear cuenta",
    "Register to keep track of your collection.": "Regístrate para llevar el control de tu colección.",
    "Already have an account?": "¿Ya tienes cuenta?",
    "Go to my comics": "Ir a mis comics",
    "Access denied": "Acceso denegado",
    "You don't have permission to open this page.": "No tienes permiso para abrir esta página.",
    "Page not found": "Página no encontrada",
    "This page doesn't exist or was moved.": "Esta página no existe o se movió.",
    # Profiles.
    "Enter a valid phone number.": "Introduce un número de teléfono válido.",
    "Phone": "Teléfono",
    "First name": "Nombre",
    "Last name": "Apellidos",
    "The picture is too large (maximum %(size)s MB).": "La imagen es demasiado grande (máximo %(size)s MB).",
    "Upload a JPEG, PNG, WebP or GIF picture.": "Sube una imagen JPEG, PNG, WebP o GIF.",
    "The picture has too many pixels.": "La imagen tiene demasiados píxeles.",
    "Profile picture": "Foto de perfil",
    "Public profile": "Perfil público",
    "Current password": "Contraseña actual",
    "New password": "Nueva contraseña",
    "Confirm new password": "Confirmar nueva contraseña",
    "Personal information saved.": "Información personal guardada.",
    "Profile picture updated.": "Foto de perfil actualizada.",
    "Privacy settings saved.": "Privacidad guardada.",
    "Password changed.": "Contraseña cambiada.",
    "Profile picture removed.": "Foto de perfil eliminada.",
    "Profile": "Perfil",
    "Member since %(date)s": "Miembro desde %(date)s",
    "Private profile": "Perfil privado",
    "View my profile": "Ver mi perfil",
    "Personal information": "Información personal",
    "Your email and phone are only visible to you.": "Tu correo y tu teléfono solo los ves tú.",
    "Privacy": "Privacidad",
    "A public profile can be seen by other signed-in users; a private one only shows your username.": "Un perfil público lo pueden ver los demás usuarios con sesión iniciada; uno privado solo muestra tu nombre de usuario.",
    "Upload a new picture (JPEG, PNG, WebP or GIF, up to 5 MB)": "Sube una imagen nueva (JPEG, PNG, WebP o GIF, hasta 5 MB)",
    "Upload": "Subir",
    "Remove picture": "Quitar foto",
    "Change profile picture": "Cambiar foto de perfil",
    "Change password": "Cambiar contraseña",
    "Achievements": "Logros",
    "No achievements yet.": "Todavía no hay logros.",
    "Edit profile": "Editar perfil",
    "Your profile is private: other users only see your username.": "Tu perfil es privado: los demás usuarios solo ven tu nombre de usuario.",
    "This profile is private.": "Este perfil es privado.",
    # Achievements.
    "Community": "Comunidad",
    "Seniority": "Antigüedad",
    "has registered a piece": "ha registrado una pieza",
    "comics in the collection": "cómics en la colección",
    "full years as a member": "años completos como miembro",
    "has made the profile private": "ha hecho privado su perfil",
    "Achievement unlocked: %(name)s (level %(level)s)": "Logro desbloqueado: %(name)s (nivel %(level)s)",
    "Achievement unlocked: %(name)s": "Logro desbloqueado: %(name)s",
    "Upload a JPEG, PNG or WebP picture.": "Sube una imagen JPEG, PNG o WebP.",
    "Icon image": "Imagen del ícono",
    "Name (English)": "Nombre (inglés)",
    "Name (Spanish)": "Nombre (español)",
    "Description (English)": "Descripción (inglés)",
    "Description (Spanish)": "Descripción (español)",
    "Hint (English)": "Pista (inglés)",
    "Hint (Spanish)": "Pista (español)",
    "Category": "Categoría",
    "Order": "Orden",
    "Secret": "Secreto",
    "Enabled": "Activo",
    "Level": "Nivel",
    "Threshold": "Umbral",
    "Label (English)": "Etiqueta (inglés)",
    "Label (Spanish)": "Etiqueta (español)",
    "This achievement is earned or not: it has no levels.": "Este logro se gana o no: no tiene niveles.",
    "Add at least one level.": "Agrega al menos un nivel.",
    "Levels must be numbered 1, 2, 3… with no gaps or repeats.": "Los niveles deben ir numerados 1, 2, 3… sin huecos ni repeticiones.",
    "Each level needs a higher threshold than the previous one.": "Cada nivel necesita un umbral mayor que el anterior.",
    "Achievement saved: %(name)s": "Logro guardado: %(name)s",
    "Achievement": "Logro",
    "Level %(level)s": "Nivel %(level)s",
    "Secret achievement.": "Logro secreto.",
    "Earned on %(date)s": "Obtenido el %(date)s",
    "Names, texts, icons and levels are edited here; how each one is earned is defined in code.": "Aquí se editan nombres, textos, íconos y niveles; cómo se gana cada uno está definido en el código.",
    "Rules in code without an achievement (they award nothing):": "Reglas en el código sin logro (no otorgan nada):",
    "Disabled": "Desactivado",
    "No rule in code": "Sin regla en el código",
    "No levels": "Sin niveles",
    "There are no achievements yet.": "Todavía no hay logros.",
    "Back to achievements": "Volver a logros",
    "Counts: %(measure)s": "Cuenta: %(measure)s",
    "There is no rule in code for this achievement: it is never awarded.": "No hay una regla en el código para este logro: nunca se otorga.",
    "Texts": "Textos",
    "Hints are shown instead of the description while a secret achievement is not earned. Leave them empty to show nothing but ???.": "Las pistas se muestran en lugar de la descripción mientras un logro secreto no se ha ganado. Déjalas vacías para mostrar solo ???.",
    "Appearance": "Apariencia",
    "Levels": "Niveles",
    "Each level is reached when the count gets to its threshold. To add a level, fill in the empty row.": "Cada nivel se alcanza cuando la cuenta llega a su umbral. Para agregar un nivel, llena la fila vacía.",
    "This achievement is earned or not: it has a single level.": "Este logro se gana o no: tiene un solo nivel.",
    # Edition rarity and the achievement catalogue.
    "Common": "Común",
    "Rare": "Rara",
    "Very rare": "Muy rara",
    "Legendary": "Legendaria",
    "Treasures": "Tesoros",
    "Sagas": "Sagas",
    "Rarity": "Rareza",
    "very rare or legendary editions owned": "ediciones muy raras o legendarias en la colección",
    "signed pieces owned": "piezas firmadas en la colección",
    "most editions owned of one issue": "máximo de ediciones de un mismo número",
    "most purchases on a single day": "máximo de compras en un solo día",
    "has bought again an issue they sold": "ha vuelto a comprar un número que vendió",
    "connectings completed": "connectings completos",
    "reading arcs completed": "arcos de lectura completos",
    "has signed in on October 31": "ha iniciado sesión un 31 de octubre",
    # Achievement medals.
    "Progress: %(progress)s / %(goal)s": "Progreso: %(progress)s / %(goal)s",
    "Base": "Base",
    "Silver": "Plata",
    "Gold": "Oro",
    "Medal": "Medalla",
    "The medal uses the uploaded image.": "La medalla usa la imagen subida.",
    "The medal uses the artwork included with Comi; an uploaded image replaces it.": "La medalla usa la ilustración incluida en Comi; una imagen subida la reemplaza.",
    # Achievement categories, time windows and achievements created in Gestión.
    "No date window": "Sin ventana de fechas",
    "Every year, between two days": "Cada año, entre dos días",
    "Between two dates": "Entre dos fechas",
    "Enter the day and the month.": "Indica el día y el mes.",
    "That day does not exist in that month.": "Ese día no existe en ese mes.",
    "Enter the start date.": "Indica la fecha de inicio.",
    "Enter the end date.": "Indica la fecha de fin.",
    "The end date cannot be before the start date.": "La fecha de fin no puede ser anterior a la de inicio.",
    "Enter both times, or neither.": "Indica ambas horas, o ninguna.",
    "The end time must be different from the start time.": "La hora de fin debe ser distinta de la de inicio.",
    "has signed in inside the achievement's time window": "ha iniciado sesión dentro de la ventana de tiempo del logro",
    "Medallion image": "Imagen del medallón",
    "Start month": "Mes de inicio",
    "End month": "Mes de fin",
    "Start day": "Día de inicio",
    "End day": "Día de fin",
    "End date": "Fecha de fin",
    "Date window": "Ventana de fechas",
    "From (time)": "Desde (hora)",
    "Until (time)": "Hasta (hora)",
    "Rule": "Regla",
    "This rule only counts inside a time window: set a date window, a time window or both.": "Esta regla solo cuenta dentro de una ventana de tiempo: indica una ventana de fechas, de horas o ambas.",
    "Built-in achievements cannot be deleted: disable it instead.": "Los logros incluidos no se pueden eliminar: desactívalo en su lugar.",
    "Someone has already earned it, so it cannot be deleted: disable it instead.": "Alguien ya lo consiguió, así que no se puede eliminar: desactívalo en su lugar.",
    "It has achievements: move them to another category first.": "Tiene logros: muévelos antes a otra categoría.",
    "Achievement created: %(name)s": "Logro creado: %(name)s",
    "Achievement deleted: %(name)s": "Logro eliminado: %(name)s",
    "“%(name)s” cannot be deleted. %(reason)s": "“%(name)s” no se puede eliminar. %(reason)s",
    "Category created: %(name)s": "Categoría creada: %(name)s",
    "Category saved: %(name)s": "Categoría guardada: %(name)s",
    "Category deleted: %(name)s": "Categoría eliminada: %(name)s",
    "Achievement categories": "Categorías de logros",
    "Achievement category": "Categoría de logros",
    "Categories": "Categorías",
    "New achievement": "Nuevo logro",
    "rule": "regla",
    "Created in Gestión": "Creado en Gestión",
    "No time window": "Sin ventana de tiempo",
    "Its code is made from the name and cannot be changed later.": "Su código se genera a partir del nombre y no se puede cambiar después.",
    "Only generic rules can be used here: they take their settings (such as the time window) from the achievement.": "Aquí solo se pueden usar reglas genéricas: toman su configuración (como la ventana de tiempo) del logro.",
    "Time window": "Ventana de tiempo",
    "The achievement only counts inside its windows (both, when both are set), in the project's time zone. A yearly window may wrap the end of the year (24/12 to 06/01) and a time window may wrap midnight (23:00 to 02:00; the end time is not included).": "El logro solo cuenta dentro de sus ventanas (ambas, si se indican las dos), en la zona horaria del proyecto. Una ventana anual puede cruzar el fin de año (24/12 a 06/01) y una de horas puede cruzar la medianoche (23:00 a 02:00; la hora de fin no se incluye).",
    "Every year: the start and end day and month. 29 February only exists in leap years: in other years a window starting on it starts on 1 March, and one ending on it ends on 28 February.": "Cada año: el día y mes de inicio y de fin. El 29 de febrero solo existe en años bisiestos: los demás años una ventana que empieza ese día empieza el 1 de marzo, y una que termina ese día termina el 28 de febrero.",
    "Between two dates: a one-off event; both days are included.": "Entre dos fechas: un evento único; ambos días se incluyen.",
    "Time of day (optional): leave both empty for the whole day.": "Horas del día (opcional): deja ambas vacías para todo el día.",
    "Delete achievement?": "¿Eliminar logro?",
    "Categories group achievements on profiles. A category can only be deleted when it has no achievements.": "Las categorías agrupan los logros en los perfiles. Una categoría solo se puede eliminar si no tiene logros.",
    "New category": "Nueva categoría",
    "There are no categories yet.": "Todavía no hay categorías.",
    "Back to categories": "Volver a categorías",
    "Medallion image (PNG, JPEG or WebP, up to 2 MB; replaces the generic medallion)": "Imagen del medallón (PNG, JPEG o WebP, hasta 2 MB; reemplaza al medallón genérico)",
    "A disabled category hides all its achievements from profiles and stops awarding them.": "Una categoría desactivada oculta todos sus logros de los perfiles y deja de otorgarlos.",
    "Delete category?": "¿Eliminar categoría?",
    # The Random category, window kinds and the generic medal.
    "a yearly date window": "una ventana anual de fechas",
    "a window between two dates": "una ventana entre dos fechas",
    "a time-of-day window": "una ventana de horas del día",
    "has registered": "se ha registrado",
    "has filled in first name, last name, email, phone and profile picture": "ha llenado nombre, apellidos, correo, teléfono y foto de perfil",
    "has a profile picture": "tiene foto de perfil",
    "has purchases in every month of the achievement's yearly window, in the same year": "tiene compras en cada mes de la ventana anual del logro, en el mismo año",
    "This rule does not use %(kind)s.": "Esta regla no usa %(kind)s.",
    "This rule needs %(kinds)s.": "Esta regla necesita %(kinds)s.",
    "Icon image (PNG, JPEG or WebP, up to 2 MB; replaces the medal artwork)": "Imagen del ícono (PNG, JPEG o WebP, hasta 2 MB; reemplaza la ilustración de la medalla)",
    "The medal uses the generic artwork until it has its own; an uploaded image replaces it.": "La medalla usa la ilustración genérica hasta tener la suya; una imagen subida la reemplaza.",
    # Achievements by category (challenges).
    "%(measure)s: %(count)s": "%(measure)s: %(count)s",
    "Nothing earned in this category yet.": "Todavía no hay nada conseguido en esta categoría.",
    # Versioned history of editions and issues (Gestión).
    "History": "Historial",
    "Issue history": "Historial del issue",
    "Back": "Volver",
    "History of the edition %(name)s": "Historial de la edición %(name)s",
    "History of the issue %(name)s": "Historial del issue %(name)s",
    "Versions": "Versiones",
    "Reason:": "Motivo:",
    "added": "añadidos",
    "removed": "quitados",
    "order changed": "orden cambiado",
    "Revert to this version": "Volver a esta versión",
    "Revert to this version?": "¿Volver a esta versión?",
    "Revert": "Volver a esta versión",
    "Reason (optional)": "Motivo (opcional)",
    "Restored the version of %(date)s.": "Se restauró la versión del %(date)s.",
    "This version cannot be restored: %(reason)s": "Esta versión no se puede restaurar: %(reason)s",
    "its %(field)s (#%(id)s) no longer exists.": "su %(field)s (#%(id)s) ya no existe.",
    "A deleted state cannot be restored: choose an earlier version.": "No se puede restaurar un estado eliminado: elige una versión anterior.",
    "#%(id)s (deleted)": "#%(id)s (eliminado)",
    "System": "Sistema",
    "Reverted": "Restaurada",
    "Reverted to the version of %(date)s": "Restaurada la versión del %(date)s",
    "Initial version": "Versión inicial",
    "Created": "Creado",
    "Thumbnail": "Miniatura",
    "Collected issues": "Issues recopilados",
    "Synopsis": "Sinopsis",
    "Creators": "Creadores",
    # Notifications and announcements.
    "Enter a path on this site that starts with “/”, e.g. /comics/.": "Introduce una ruta de este sitio que empiece por “/”, p. ej. /comics/.",
    "Everyone": "Todos",
    "Some roles": "Algunos roles",
    "An achievement you unlocked is no longer available.": "Un logro que desbloqueaste ya no está disponible.",
    "Collectors": "Coleccionistas",
    "Reviewers": "Revisores",
    "Administrators": "Administradores",
    "Title (English)": "Título (inglés)",
    "Title (Spanish)": "Título (español)",
    "Message (English)": "Mensaje (inglés)",
    "Message (Spanish)": "Mensaje (español)",
    "Link (optional)": "Enlace (opcional)",
    "A page of this site, e.g. /comics/. Opening the notification goes there.": "Una página de este sitio, p. ej. /comics/. Al abrir la notificación se va ahí.",
    "Roles": "Roles",
    "Send to": "Enviar a",
    "Choose at least one role.": "Elige al menos un rol.",
    "Announcement saved: %(title)s": "Aviso guardado: %(title)s",
    "Announcement deleted: %(title)s": "Aviso eliminado: %(title)s",
    "Announcements": "Avisos",
    "Announcement": "Aviso",
    "Notifications (%(badge)s unread)": "Notificaciones (%(badge)s sin leer)",
    "Notifications": "Notificaciones",
    "The notifications could not be loaded.": "No se pudieron cargar las notificaciones.",
    "Loading…": "Cargando…",
    "See all": "Ver todas",
    "Unread": "Sin leer",
    "Mark all as read": "Marcar todas como leídas",
    "You have no notifications.": "No tienes notificaciones.",
    "Announcements reach their recipients as notifications. Edits to the texts show up in the notifications already sent. Deleting one also removes its notifications.": "Los avisos llegan a sus destinatarios como notificaciones. Los cambios en los textos se ven en las notificaciones ya enviadas. Al eliminar uno también se eliminan sus notificaciones.",
    "New announcement": "Nuevo aviso",
    "There are no announcements yet.": "Todavía no hay avisos.",
    "Delete announcement?": "¿Eliminar aviso?",
    "Back to announcements": "Volver a avisos",
    "It is sent when you save it: one notification for each active user in its audience.": "Se envía al guardarlo: una notificación para cada usuario activo de su audiencia.",
    "Send": "Enviar",
    "Audience": "Audiencia",
    "Only used when sending to some roles. Users in several roles get it once.": "Solo se usa al enviar a algunos roles. Quien tenga varios roles lo recibe una vez.",
    # Change requests.
    "Suggest a correction": "Sugerir una corrección",
    "Suggest a correction to the issue": "Sugerir una corrección del issue",
    "Propose a new edition": "Proponer una edición nueva",
    "Propose a new issue": "Proponer un issue nuevo",
    "My requests": "Mis solicitudes",
    "Change requests": "Solicitudes de cambio",
    "Reviews": "Revisiones",
    "Why this change?": "¿Por qué este cambio?",
    "Evidence link (optional)": "Enlace de evidencia (opcional)",
    "Change at least one value: this is the current data.": "Cambia al menos un valor: estos son los datos actuales.",
    "Pending": "Pendiente",
    "Validated": "Validada",
    "Approved": "Aprobada",
    "Rejected": "Rechazada",
    "Withdrawn": "Retirada",
    "Correction": "Corrección",
    "Correction to the edition %(name)s": "Corrección de la edición %(name)s",
    "New issue %(name)s": "Nuevo issue %(name)s",
    "Your request was approved: %(title)s": "Tu solicitud fue aprobada: %(title)s",
    "Your request was rejected: %(title)s": "Tu solicitud fue rechazada: %(title)s",
    "Your request was validated: %(title)s": "Tu solicitud fue validada: %(title)s",
    "This request cannot be changed that way: it is %(status)s.": "Esta solicitud no se puede cambiar así: está %(status)s.",
    "Change request #%(id)s: %(reason)s": "Solicitud de cambio #%(id)s: %(reason)s",
    "Request sent: a reviewer will look at it soon.": "Solicitud enviada: un revisor la verá pronto.",
    "Request approved: the change is applied.": "Solicitud aprobada: el cambio ya está aplicado.",
    "Conflict": "Conflicto",
    "Approve and apply": "Aprobar y aplicar",
    "Validate": "Validar",
    "Reject": "Rechazar",
    "Withdraw request": "Retirar solicitud",
    "Note for the author (optional)": "Nota para el autor (opcional)",
    "Suggest a correction to the edition %(name)s": "Sugerir una corrección de la edición %(name)s",
    "has had a change request approved": "le han aprobado una solicitud de cambio",
    # External catalogues: import box of the edition form, identification numbers.
    "%(source)s rejected the credentials. Check them in the .env file.": "%(source)s rechazó las credenciales. Revísalas en el archivo .env.",
    "%(source)s is receiving too many requests from Comi. Wait a minute and try again.": "%(source)s está recibiendo demasiadas peticiones de Comi. Espera un minuto y vuelve a intentarlo.",
    "%(source)s is not working right now (error %(status)s). Try again later.": "%(source)s no está funcionando en este momento (error %(status)s). Inténtalo más tarde.",
    "%(source)s sent an answer Comi cannot read.": "%(source)s envió una respuesta que Comi no puede leer.",
    "%(source)s did not answer in time. Try again in a moment.": "%(source)s no respondió a tiempo. Inténtalo de nuevo en un momento.",
    "%(source)s could not be reached. Try again later.": "No se pudo conectar con %(source)s. Inténtalo más tarde.",
    "Covers can only be downloaded from the catalogues Comi imports from.": "Las portadas solo se pueden descargar de los catálogos de los que importa Comi.",
    "The cover could not be downloaded. Try again, or upload it yourself.": "No se pudo descargar la portada. Inténtalo de nuevo o súbela tú.",
    "The cover is too large (maximum %(size)s MB).": "La portada es demasiado grande (máximo %(size)s MB).",
    "%(source)s is not configured.": "%(source)s no está configurado.",
    "%(source)s has no issue with the id %(id)s.": "%(source)s no tiene ningún issue con el id %(id)s.",
    "%(source)s has no series with the id %(id)s.": "%(source)s no tiene ninguna serie con el id %(id)s.",
    "%(source)s is refusing automated requests right now. Open the page in your browser, save it as HTML and upload it here.": "%(source)s está rechazando las peticiones automáticas en este momento. Abre la página en tu navegador, guárdala como HTML y súbela aquí.",
    "The %(source)s results do not list the series %(id)s.": "Los resultados de %(source)s no incluyen la serie %(id)s.",
    "%(source)s has no results for “%(query)s”.": "%(source)s no tiene resultados para “%(query)s”.",
    "The file has no %(source)s results. Save the results page from your browser as HTML and upload it.": "El archivo no tiene resultados de %(source)s. Guarda la página de resultados desde tu navegador como HTML y súbela.",
    "Give one of these, and only one: the series ID, a search or a saved results page.": "Indica solo una de estas opciones: el ID de la serie, una búsqueda o una página de resultados guardada.",
    "The saved page is too large (maximum %(size)s MB).": "La página guardada es demasiado grande (máximo %(size)s MB).",
    "Enter the text to search for.": "Escribe el texto que quieres buscar.",
    "%(source)s has no issue with the id %(id)s in the series %(series)s.": "%(source)s no tiene ningún issue con el id %(id)s en la serie %(series)s.",
    "%(source)s also needs the series id.": "%(source)s también necesita el id de la serie.",
    "Check the artist name “%(name)s”: %(source)s's text does not make clear where it ends.": "Revisa el nombre del artista “%(name)s”: el texto de %(source)s no deja claro dónde acaba.",
    "%(field)s: Comi does not accept “%(value)s” from %(source)s, so it was left out. Fill it in yourself.": "%(field)s: Comi no acepta “%(value)s” de %(source)s, así que se ha dejado fuera. Rellénalo tú.",
    "Enter the series' number in the catalogue, e.g. 58451662.": "Escribe el número de la serie en el catálogo, p. ej. 58451662.",
    "Another edition already has this MyComicShop ID.": "Otra edición ya tiene este ID de MyComicShop.",
    "%(issue)s already has one of these ids: saving them on another issue will fail.": "%(issue)s ya tiene uno de estos ids: guardarlos en otro issue fallará.",
    "%(source)s lists the artists of all the covers together: check the cover artists of the cover you save.": "%(source)s lista juntos a los artistas de todas las portadas: revisa los artistas de la portada que guardes.",
    "The cover is on a server Comi does not download from: upload it yourself.": "La portada está en un servidor del que Comi no descarga: súbela tú.",
    "The number “%(number)s” is longer than Comi allows.": "El número “%(number)s” es más largo de lo que Comi permite.",
    "Only the cover date is known: the release date is usually a few months earlier.": "Solo se conoce la fecha de portada: la fecha de salida suele ser unos meses antes.",
    "The cover price is in %(currency)s.": "El precio de portada está en %(currency)s.",
    "The series type “%(type)s” has no matching format: choose it yourself.": "El tipo de serie “%(type)s” no corresponde a ningún formato: elígelo tú.",
    "Another issue already has this Metron ID.": "Otro issue ya tiene este ID de Metron.",
    "Another issue already has this Comic Vine ID.": "Otro issue ya tiene este ID de Comic Vine.",
    "Another issue already has one of these ids.": "Otro issue ya tiene uno de estos ids.",
    "Enter the issue's number in the catalogue, e.g. 15439.": "Escribe el número del issue en el catálogo, p. ej. 15439.",
    "Metron ID (optional)": "ID de Metron (opcional)",
    "Comic Vine ID (optional)": "ID de Comic Vine (opcional)",
    "GCD ID (optional)": "ID de GCD (opcional)",
    "Import from a catalogue": "Importar de un catálogo",
    "Fill in the form with an issue from a catalogue. With MyComicShop, enter a series ID or a search and pick the cover among the variants found. Check the values: nothing is saved until you save the form.": "Rellena el formulario con un issue de un catálogo. Con MyComicShop, escribe el ID de una serie o una búsqueda y elige la portada entre las variantes encontradas. Revisa los valores: no se guarda nada hasta que guardes el formulario.",
    "Series ID (TID), URL or search": "ID de la serie (TID), URL o búsqueda",
    "For long series, a search such as “Spawn 265” is better than the TID: only its results are loaded.": "En series largas, una búsqueda como “Spawn 265” es mejor que el TID: solo se cargan sus resultados.",
    "Use a saved page": "Usar una página guardada",
    "Open the page in MyComicShop, save it from your browser (Ctrl+S) as HTML and choose the saved file here.": "Abre la página en MyComicShop, guárdala desde tu navegador (Ctrl+S) como HTML y elige aquí el archivo guardado.",
    "Choose the cover to import": "Elige la portada que quieres importar",
    "Import": "Importar",
    "%(edition)s already has this MyComicShop ID: saving it on another edition will fail.": "%(edition)s ya tiene este ID de MyComicShop: guardarlo en otra edición fallará.",
    "not configured": "sin configurar",
    "Source": "Fuente",
    "Issue ID in the catalogue": "ID del issue en el catálogo",
    "Load": "Cargar",
    "Cover to fill in": "Portada que se rellena",
    "Do not use the imported cover": "No usar la portada importada",
    "Saved on the issue above (the edition's own issue unless you chose another one). Only the values you change are written.": "Se guarda en el issue de arriba (el issue propio de la edición, salvo que hayas elegido otro). Solo se escriben los valores que cambies.",
    "No creators yet.": "Todavía no hay creadores.",
    "Identification numbers": "Números de identificación",
    "(opens in a new tab)": "(se abre en una pestaña nueva)",
    "Copy the %(source)s number": "Copiar el número de %(source)s",
    # Creating a publishing (and its title and editorial) from the edition form; series ids.
    "Only the first issue's cover date is known: check the start date.": "Solo se conoce la fecha de portada del primer issue: revisa la fecha de inicio.",
    "The first issue's date is unknown: the start date is January 1, %(year)s. Check it.": "No se conoce la fecha del primer issue: la fecha de inicio es el 1 de enero de %(year)s. Revísala.",
    "The start date of the series is unknown: enter it.": "No se conoce la fecha de inicio de la serie: escríbela.",
    "The language “%(language)s” is not one of Comi's: choose it yourself.": "El idioma “%(language)s” no es uno de los de Comi: elígelo tú.",
    "%(source)s does not say the language of the series: check it.": "%(source)s no indica el idioma de la serie: revísalo.",
    "The publisher's name “%(name)s” is longer than Comi allows.": "El nombre de la editorial “%(name)s” es más largo de lo que Comi permite.",
    "The publisher's country “%(country)s” is not one of Comi's: choose it yourself.": "El país de la editorial “%(country)s” no es uno de los de Comi: elígelo tú.",
    "Metron series ID": "ID de serie en Metron",
    "Comic Vine volume ID": "ID de volumen en Comic Vine",
    "GCD series ID": "ID de serie en GCD",
    "Another publishing already has this Metron series ID.": "Otro publishing ya tiene este ID de serie de Metron.",
    "Another publishing already has this Comic Vine volume ID.": "Otro publishing ya tiene este ID de volumen de Comic Vine.",
    "MyComicShop series ID": "ID de serie en MyComicShop",
    "Another publishing already has this MyComicShop series ID.": "Otro publishing ya tiene este ID de serie de MyComicShop.",
    "A title with that name already exists.": "Ya existe un título con ese nombre.",
    "An editorial with that name already exists.": "Ya existe una editorial con ese nombre.",
    "Country": "País",
    "A publishing with these values already exists.": "Ya existe un publishing con estos valores.",
    "Series in external catalogues": "Serie en catálogos externos",
    "Create publishing": "Crear publishing",
    "Check before creating": "Revisa antes de crear",
    "Create title": "Crear título",
    "Edit title": "Editar título",
    "Update and continue editing": "Actualizar y seguir editando",
    "Create editorial": "Crear editorial",
    "The title groups publishings under a letter: choose it, or create it with +.": "El título agrupa publishings bajo una letra: elígelo, o créalo con +.",
    "Create": "Crear",
    "Groups publishings under a letter.": "Agrupa publishings bajo una letra.",
    "This page has unsaved changes from before it was reloaded.": "Esta página tiene cambios sin guardar de antes de recargarla.",
    "Restore them": "Recuperarlos",
    "Discard": "Descartar",
    "Choose a language": "Elige un idioma",
    "The Metron series is %(metron)s, but its Comic Vine volume is %(comicvine)s: the first one is used. Check whether they are the same publishing.": "La serie de Metron es %(metron)s, pero su volumen de Comic Vine es %(comicvine)s: se usa la primera. Comprueba si son el mismo publishing.",
    "%(source)s writes the title as “%(title)s”: check it against the cover (Comi keeps the title as printed).": "%(source)s escribe el título como “%(title)s”: compáralo con la portada (Comi guarda el título tal como está impreso).",
    "Matched “%(series)s” as “%(title)s”: check that it is the same series.": "Se ha emparejado “%(series)s” con “%(title)s”: comprueba que sea la misma serie.",
    # Import helpers: required hints, editorial aliases, creating artists.
    "Required: choose a title or create one with +.": "Obligatorio: elige un título o créalo con +.",
    "Required: choose an editorial or create one with +.": "Obligatorio: elige una editorial o créala con +.",
    "Required: choose the language.": "Obligatorio: elige el idioma.",
    "Required: enter the start date.": "Obligatorio: escribe la fecha de inicio.",
    "Required: choose an option.": "Obligatorio: elige una opción.",
    "Required: fill in this field.": "Obligatorio: rellena este campo.",
    "Editorial": "Editorial",
    "Alias": "Alias",
    "Enter a name.": "Escribe un nombre.",
    "“%(name)s” is longer than %(limit)d characters.": "“%(name)s” tiene más de %(limit)d caracteres.",
    "Send at most %(limit)d names at a time.": "Envía como máximo %(limit)d nombres a la vez.",
    "“%(name)s” is an alias of %(editorial)s: delete the alias first.": "“%(name)s” es un alias de %(editorial)s: borra primero el alias.",
    "“%(name)s” is already an alias of %(editorial)s.": "“%(name)s” ya es un alias de %(editorial)s.",
    "“%(name)s” is the name of an editorial: it needs no alias.": "“%(name)s” es el nombre de una editorial: no necesita alias.",
    "editorial alias": "alias de editorial",
    "editorial aliases": "alias de editoriales",
    "That alias already exists.": "Ese alias ya existe.",
    "The artists could not be created. Try again.": "No se pudieron crear los artistas. Inténtalo de nuevo.",
    "Create artist": "Crear artista",
    "It is added to the list you opened this from. If an artist already has that name, that one is added instead.": "Se añade a la lista desde la que lo abriste. Si un artista ya tiene ese nombre, se añade ese.",
    # Collectables module: the user's pieces and the article catalogue.
    "Collectables sections": "Secciones de collectables",
    "Articles": "Artículos",
    "Search name or description": "Buscar nombre o descripción",
    "Limited to %(count)s": "Limitado a %(count)s",
    "Seller": "Vendedor",
    "View article": "Ver artículo",
    "No articles match these filters.": "Ningún artículo coincide con estos filtros.",
    "View %(name)s": "Ver %(name)s",
    "Article data": "Datos del artículo",
    "Your purchases and sales": "Tus compras y ventas",
    "Seller / buyer": "Vendedor / comprador",
    "Sold": "Vendido",
    "You have no purchases or sales of this article.": "No tienes compras ni ventas de este artículo.",
    "Image": "Imagen",
    # Collectables: "New piece" form.
    "Article": "Artículo",
    "That piece is already registered (same article, date, amount, type and participant).": "Esa pieza ya está registrada (mismo artículo, fecha, monto, tipo y participante).",
    "Choose a purchase made on or before the sale date.": "Elige una compra hecha en o antes de la fecha de venta.",
    "Add to my collection": "Agregar a mi colección",
    "The piece you are selling. Once linked, it no longer counts as yours. Only pieces of this article bought on or before the sale date are listed.": "La pieza que vendes. Al vincularla deja de contar como tuya. Solo se listan las piezas de este artículo compradas en o antes de la fecha de venta.",
    "Choose an article": "Elige un artículo",
    # Gestión of the Collectables module (articles and pieces).
    "New article": "Nuevo artículo",
    "Delete article?": "¿Eliminar artículo?",
    "See its pieces": "Ver sus piezas",
    "Edit %(name)s": "Editar %(name)s",
    "Back to articles": "Volver a artículos",
    "Edit article": "Editar artículo",
    "Replace image": "Reemplazar imagen",
    "Upload image": "Subir imagen",
    "Current image": "Imagen actual",
    "JPEG, PNG or WebP. It is converted to JPEG on save.": "JPEG, PNG o WebP. Se convierte a JPEG al guardar.",
    "Collectable pieces": "Piezas de collectables",
    "Search article or participant": "Buscar artículo o participante",
    "Back to pieces": "Volver a piezas",
    "Article created: %(article)s": "Artículo creado: %(article)s",
    "Article saved: %(article)s": "Artículo guardado: %(article)s",
    "Article deleted: %(article)s": "Artículo eliminado: %(article)s",
    # Product lines of a brand (Article.line / Article.code).
    "Number or code inside its line, e.g. GX-01.": "Número o código dentro de su línea, p. ej. GX-01.",
    # Gestión of brands and product lines.
    "A code needs a line: choose the line or leave the code empty.": "Un código necesita una línea: elige la línea o deja el código vacío.",
    "This brand already has a line with that name.": "Esta marca ya tiene una línea con ese nombre.",
    "A brand with that name already exists.": "Ya existe una marca con ese nombre.",
    "Brand": "Marca",
    "Line": "Línea",
    "Code": "Código",
    "No line": "Sin línea",
    "Brand created: %(brand)s": "Marca creada: %(brand)s",
    "Brand saved: %(brand)s": "Marca guardada: %(brand)s",
    "Brand deleted: %(brand)s": "Marca eliminada: %(brand)s",
    "Line created: %(line)s": "Línea creada: %(line)s",
    "Line saved: %(line)s": "Línea guardada: %(line)s",
    "Line deleted: %(line)s": "Línea eliminada: %(line)s",
    "Brands": "Marcas",
    "Lines": "Líneas",
    "New brand": "Nueva marca",
    "Search name": "Buscar nombre",
    "No brands match these filters.": "Ninguna marca coincide con estos filtros.",
    "See its lines": "Ver sus líneas",
    "Delete brand?": "¿Eliminar marca?",
    "Back to brands": "Volver a marcas",
    "Edit brand": "Editar marca",
    "New line": "Nueva línea",
    "Search line or brand": "Buscar línea o marca",
    "No lines match these filters.": "Ninguna línea coincide con estos filtros.",
    "See its articles": "Ver sus artículos",
    "Delete line?": "¿Eliminar línea?",
    "Back to lines": "Volver a líneas",
    "Edit line": "Editar línea",
    # Collectables: product lines with the user's progress.
    "All brands": "Todas las marcas",
    "There are no lines with articles yet.": "Todavía no hay líneas con artículos.",
    "You have %(owned)s of %(total)s": "Tienes %(owned)s de %(total)s",
    "This line has no articles yet.": "Esta línea todavía no tiene artículos.",
    # Linking a MyComicShop cover to an existing edition (catalog_mycomicshop_link).
    "Choose the edition to link.": "Elige la edición que quieres vincular.",
    "The MyComicShop cover is missing.": "Falta la portada de MyComicShop.",
    "The edition does not exist: it may have been deleted.": "La edición no existe: puede que la hayan eliminado.",
    "%(edition)s is already linked to another MyComicShop cover (%(id)s).": "%(edition)s ya está vinculada a otra portada de MyComicShop (%(id)s).",
    "%(edition)s already has this MyComicShop ID.": "%(edition)s ya tiene este ID de MyComicShop.",
    "Linked to the MyComicShop cover %(id)s.": "Vinculada a la portada %(id)s de MyComicShop.",
    "Link this cover?": "¿Vincular esta portada?",
    "Link": "Vincular",
    # Deleting a purchase that has been sold.
    "It was sold on %(date)s: delete the sale first.": "Se vendió el %(date)s: elimina primero la venta.",
    "It was sold on %(date)s and it has signatures registered.": "Se vendió el %(date)s y tiene firmas registradas.",
    # Rules of the previous trade of a comic piece (Collection).
    "The previous trade must be a purchase of the same edition by the same collector.": (
        "La operación anterior debe ser una compra de la misma edición por el mismo coleccionista."
    ),
    # MyComicShop import batches.
    "The number belongs to another batch.": "El número pertenece a otro lote.",
    "Select at least one variant.": "Selecciona al menos una variante.",
    "A batch can have at most %(count)s variants.": "Un lote puede tener como máximo %(count)s variantes.",
    "Choose what to do with the name.": "Elige qué hacer con el nombre.",
    "Choose an existing artist.": "Elige un artista existente.",
    "An artist is only given to associate the name with it.": "Solo se indica un artista para asociarle el nombre.",
    "“%(name)s” is not a name of this batch.": "“%(name)s” no es un nombre de este lote.",
    "The batch is closed.": "El lote está cerrado.",
    "A new name is only given to create an artist.": "Solo se indica un nombre nuevo para crear un artista.",
    "The edition could not be saved: something it uses changed meanwhile. Try again.": (
        "No se pudo guardar la edición: algo que usa cambió mientras tanto. Inténtalo de nuevo."
    ),
    "Choose the publishing of the batch first.": "Elige primero el publishing del lote.",
    "Imported from MyComicShop (batch #%(batch)s).": "Importada desde MyComicShop (lote #%(batch)s).",
    "Resolve these names first: %(names)s.": "Resuelve primero estos nombres: %(names)s.",
    "The variant is not in this batch.": "La variante no está en este lote.",
    "The variant already has its edition.": "La variante ya tiene su edición.",
    "Choose one of the editions the variant may be.": "Elige una de las ediciones que puede ser la variante.",
    "Comi did not accept the catalogue's value: fill it in yourself.": (
        "Comi no aceptó el valor del catálogo: rellénalo tú."
    ),
    # Gestión of the MyComicShop import batches.
    "preselected": "preseleccionado",
    "Name resolved: %(name)s": "Nombre resuelto: %(name)s",
    "Resolution undone: %(name)s": "Resolución deshecha: %(name)s",
    "There was nothing to create: no selected variant is pending.": "No había nada que crear: ninguna variante seleccionada está pendiente.",
    "%(variant)s linked to %(edition)s.": "%(variant)s vinculada a %(edition)s.",
    "Batch closed.": "Lote cerrado.",
    "The name is missing.": "Falta el nombre.",
    "Imports": "Importaciones",
    "No import batches yet.": "Todavía no hay lotes de importación.",
    "No publishing": "Sin publishing",
    "By %(user)s on %(date)s": "Por %(user)s el %(date)s",
    "Open the batch of %(title)s": "Abrir el lote de %(title)s",
    "Open": "Abrir",
    "Back to imports": "Volver a importaciones",
    "Close batch": "Cerrar lote",
    "Create selected": "Crear seleccionadas",
    "MyComicShop series": "Serie de MyComicShop",
    "Publisher": "Editorial",
    "No publishing of Comi matched this series, so every number counts as a new issue. The variants cannot be created until the batch has a publishing.": "Ningún publishing de Comi coincide con esta serie, así que todos los números cuentan como issues nuevos. Las variantes no se pueden crear hasta que el lote tenga un publishing.",
    "The batch is closed: it is kept as a record of what was imported and can no longer change.": "El lote está cerrado: se guarda como registro de lo importado y ya no puede cambiar.",
    "Credit names": "Nombres de los créditos",
    "Resolve each name once: it applies to every variant of the batch. A variant with names still to resolve is not created.": "Resuelve cada nombre una vez: se aplica a todas las variantes del lote. Una variante con nombres sin resolver no se crea.",
    "Guessed from the text: %(artist)s?": "Adivinado del texto: ¿%(artist)s?",
    "No artist has this name": "Ningún artista tiene este nombre",
    "Existing artist": "Artista existente",
    "Associate": "Asociar",
    "New artist": "Artista nuevo",
    "No names to resolve.": "No hay nombres que resolver.",
    "Resolved": "Resueltos",
    "Deleted artist": "Artista eliminado",
    "New artist: %(name)s": "Artista nuevo: %(name)s",
    "Discarded": "Descartado",
    "Undo": "Deshacer",
    "Existing issue:": "Issue existente:",
    "New issue": "Issue nuevo",
    "The batch does not change the story creators of an existing issue.": "El lote no cambia los creadores de la historia de un issue existente.",
    "Story creators": "Creadores de la historia",
    "None proposed.": "Ninguno propuesto.",
    "Selected": "Seleccionada",
    "Not selected": "Sin seleccionar",
    "to fill in": "por rellenar",
    "None.": "Ninguno.",
    "It may be one of these editions": "Puede ser una de estas ediciones",
    "Those editions are no longer in Comi.": "Esas ediciones ya no están en Comi.",
    "MyComicShop text": "Texto de MyComicShop",
    "Close the batch?": "¿Cerrar el lote?",
    "A closed batch can no longer change: its pending variants are not created. The editions already created stay as they are.": "Un lote cerrado ya no puede cambiar: sus variantes pendientes no se crean. Las ediciones ya creadas se quedan como están.",
    "Matched an artist": "Coincide con un artista",
    "Guessed from the text: confirm it": "Adivinado del texto: confírmalo",
    "No artist has this name: resolve it": "Ningún artista tiene este nombre: resuélvelo",
    "Resolved as an existing artist": "Resuelto como un artista existente",
    "New artist, created with the batch": "Artista nuevo, se crea con el lote",
    # Choosing the publishing of an import batch and selecting its variants.
    "The publishing can no longer change: some variants of the batch already have their edition.": (
        "El publishing ya no puede cambiar: algunas variantes del lote ya tienen su edición."
    ),
    "Choose a publishing.": "Elige un publishing.",
    "Choose an existing publishing.": "Elige un publishing existente.",
    "The selection is not valid.": "La selección no es válida.",
    "The batch now goes to %(publishing)s.": "El lote va ahora a %(publishing)s.",
    "The batch already goes to %(publishing)s.": "El lote ya va a %(publishing)s.",
    "Selection saved.": "Selección guardada.",
    "Change publishing": "Cambiar publishing",
    "Use this publishing": "Usar este publishing",
    "Which numbers already have their issue and which variants Comi may already have are looked up again in it.": (
        "Se vuelve a buscar en él qué números ya tienen su issue y qué variantes puede tener ya Comi."
    ),
    "Check the variants to create, then save the selection.": "Marca las variantes que quieres crear y guarda la selección.",
    "Save selection": "Guardar selección",
    "Select all": "Seleccionar todas",
    "Select none": "No seleccionar ninguna",
    "The batch changed meanwhile (closed or given another publishing): the other variants were not tried.": (
        "El lote cambió mientras tanto (se cerró o se le dio otro publishing): las demás variantes no se intentaron."
    ),
    "Save the selection before creating.": "Guarda la selección antes de crear.",
    # Editing the values of an import batch and of its variants.
    "Not set": "Sin fijar",
    "Inherit": "Heredar",
    "Remove from this variant": "Quitar de esta variante",
    "Add existing artists": "Añadir artistas existentes",
    "Leave blank": "Dejar en blanco",
    "Choose existing artists.": "Elige artistas existentes.",
    "left blank": "en blanco",
    "Inherits nothing: Comi did not accept the catalogue's value.": (
        "No hereda nada: Comi no aceptó el valor del catálogo."
    ),
    "Inherits nothing.": "No hereda nada.",
    "Inherits the preselected value: %(value)s": "Hereda el valor preseleccionado: %(value)s",
    "Inherits the batch value: %(value)s": "Hereda el valor del lote: %(value)s",
    "Inherits the catalogue value: %(value)s": "Hereda el valor del catálogo: %(value)s",
    "The batch is busy (it is creating editions): try again in a moment.": (
        "El lote está ocupado (está creando ediciones): vuelve a intentarlo en un momento."
    ),
    "Values for every variant saved.": "Valores para todas las variantes guardados.",
    "%(variant)s saved.": "%(variant)s guardada.",
    "%(variant)s had no changes.": "%(variant)s no tenía cambios.",
    "%(variant)s is back to the proposal.": "%(variant)s vuelve a la propuesta.",
    "Values for every variant": "Valores para todas las variantes",
    "None set: each variant keeps what the catalogue gives.": (
        "No hay ninguno: cada variante se queda con lo que da el catálogo."
    ),
    "Change the values for every variant": "Cambiar los valores para todas las variantes",
    "A value set here replaces the catalogue's in every variant that does not change it. Leave a field empty to keep the catalogue's.": (
        "Un valor fijado aquí sustituye al del catálogo en todas las variantes que no lo cambian. Deja un campo vacío para mantener el del catálogo."
    ),
    "A field left empty inherits the value below it. Check “Leave blank” to save the edition without that value.": (
        "Un campo vacío hereda el valor que aparece debajo. Marca “Dejar en blanco” para guardar la edición sin ese valor."
    ),
    "Save changes": "Guardar cambios",
    "Reset to proposal": "Volver a la propuesta",
    # A new import batch from the MyComicShop series dialog.
    "Import selected": "Importar seleccionadas",
    "New batch": "Nuevo lote",
    "To start a batch, enter a MyComicShop series ID, its URL or a search, then check the variants to import.": (
        "Para empezar un lote, escribe el ID de una serie de MyComicShop, su URL o una búsqueda y marca las variantes que quieres importar."
    ),
    "The MyComicShop series is missing.": "Falta la serie de MyComicShop.",
    # Hunt (Cacería): editions the collector is looking for.
    "Hunt": "Cacería",
    "Looking for it": "Lo busco",
    "Stop looking for it": "Ya no lo busco",
    "You're not looking for any edition yet. Mark the ones you want from the Editions list.": (
        "Todavía no buscas ninguna edición. Marca las que quieras desde la lista de Ediciones."
    ),
    "Go to Editions": "Ir a Ediciones",
    "Edit note": "Editar nota",
    "Add a note": "Agregar una nota",
    "Note": "Nota",
    "Up to 500 characters. Leave it empty to remove the note.": "Hasta 500 caracteres. Déjala vacía para quitar la nota.",
    "%(edition)s is now in your hunt.": "%(edition)s ya está en tu cacería.",
    "%(edition)s is no longer in your hunt.": "%(edition)s ya no está en tu cacería.",
    "Note saved.": "Nota guardada.",
    "Note removed.": "Nota eliminada.",
    "The note was not saved: %(error)s": "No se guardó la nota: %(error)s",
    # A purchase completing a hunt, and bringing it back from the notification.
    "You got %(edition)s: it left your hunt.": "Conseguiste %(edition)s: salió de tu cacería.",
    "Keep looking for it": "Seguir buscándolo",
    "%(edition)s is back in your hunt.": "%(edition)s volvió a tu cacería.",
    # Filters and sorting of the Gestión collection list.
    "Sort by": "Ordenar por",
    "Title A–Z": "Título A–Z",
    "Trade date: newest first": "Fecha de operación: más recientes primero",
    "Trade date: oldest first": "Fecha de operación: más antiguas primero",
    "Amount: highest first": "Monto: mayor primero",
    "Amount: lowest first": "Monto: menor primero",
    "All participants": "Todos los participantes",
    "No participant": "Sin participante",
    "All statuses": "Todos los estados",
    "In collection": "En la colección",
    "Sale without linked purchase": "Venta sin compra vinculada",
    "No purchase linked": "Sin compra vinculada",
    # The Hunt page as a cover grid: the card's note indicator and the detail dialog.
    "With a note": "Con nota",
    "View edition": "Ver edición",
    # A connecting's page: how many of the missing pieces the collector is hunting.
    "You are looking for %(hunted)s of %(missing)s": "Buscas %(hunted)s de %(missing)s",
    # The publishing series type field and the duplicate rule that tells its lines apart. The type
    # labels themselves stay in English (see SeriesTypeChoices).
    "Series type": "Tipo de serie",
    "Magazine": "Revista",
    "A publishing with that title, year, series and language already exists for this kind of series.": "Ya existe un publishing con ese título, año, serie e idioma para este tipo de serie.",
    # Gestión of the participants (Dealer).
    "Participants": "Participantes",
    "Owner": "Propietario",
    "The owner cannot change: this participant already has pieces.": "El propietario no se puede cambiar: este participante ya tiene piezas.",
    "The participant must belong to the collector of the piece.": "El participante debe pertenecer al coleccionista de la pieza.",
    "New participant": "Nuevo participante",
    "Search name, real name or Facebook": "Buscar nombre, nombre real o Facebook",
    "No participants match this search.": "Ningún participante coincide con esta búsqueda.",
    "Delete participant?": "¿Eliminar participante?",
    "Back to participants": "Volver a participantes",
    "Edit participant": "Editar participante",
    "See its collection pieces": "Ver sus piezas de colección",
    "Real name": "Nombre real",
    "A participant with that name already exists.": "Ya existe un participante con ese nombre.",
    "Participant created: %(dealer)s": "Participante creado: %(dealer)s",
    "Participant saved: %(dealer)s": "Participante guardado: %(dealer)s",
    "Participant deleted: %(dealer)s": "Participante eliminado: %(dealer)s",
    "“%(name)s” cannot be deleted: it is the participant of %(pieces)s.": "“%(name)s” no se puede eliminar: es el participante de %(pieces)s.",
    "“%(name)s” cannot be deleted: it is the participant of %(collections)s and %(collectables)s.": "“%(name)s” no se puede eliminar: es el participante de %(collections)s y %(collectables)s.",
    # Gestión of the titles (Title).
    "Titles": "Títulos",
    "New title": "Nuevo título",
    "No titles match these filters.": "Ningún título coincide con estos filtros.",
    "Without editions": "Sin ediciones",
    "Delete title?": "¿Eliminar título?",
    "Back to titles": "Volver a títulos",
    "Title created: %(title)s": "Título creado: %(title)s",
    "Title saved: %(title)s": "Título guardado: %(title)s",
    "Title deleted: %(title)s": "Título eliminado: %(title)s",
    "“%(name)s” cannot be deleted: it is the title of %(publishings)s.": "“%(name)s” no se puede eliminar: es el título de %(publishings)s.",
    # Gestión of the artists (Artist).
    "Artists": "Artistas",
    "Search artist": "Buscar artista",
    "No artists match this search.": "Ningún artista coincide con esta búsqueda.",
    "Delete artist?": "¿Eliminar artista?",
    "Back to artists": "Volver a artistas",
    "Edit artist": "Editar artista",
    "Photo": "Foto",
    "Current photo": "Foto actual",
    "Photo (JPEG, PNG or WebP, up to 5 MB)": "Foto (JPEG, PNG o WebP, hasta 5 MB)",
    "An artist with that name already exists.": "Ya existe un artista con ese nombre.",
    "“%(name)s” already exists: artist names are compared ignoring case, accents and spaces.": "“%(name)s” ya existe: los nombres de artista se comparan sin distinguir mayúsculas, acentos ni espacios.",
    "Artist created: %(artist)s": "Artista creado: %(artist)s",
    "Artist saved: %(artist)s": "Artista guardado: %(artist)s",
    "Artist deleted: %(artist)s": "Artista eliminado: %(artist)s",
    "“%(name)s” cannot be deleted: it has %(first)s.": "“%(name)s” no se puede eliminar: tiene %(first)s.",
    "“%(name)s” cannot be deleted: it has %(first)s and %(second)s.": "“%(name)s” no se puede eliminar: tiene %(first)s y %(second)s.",
    "“%(name)s” cannot be deleted: it has %(first)s, %(second)s and %(third)s.": "“%(name)s” no se puede eliminar: tiene %(first)s, %(second)s y %(third)s.",
    "“%(name)s” could not be deleted. Try again.": "“%(name)s” no se pudo eliminar. Inténtalo de nuevo.",
    # Gestión of the editorials (Editorial) and their aliases.
    "Editorials": "Editoriales",
    "Aliases": "Alias",
    "No aliases": "Sin alias",
    "Search editorial or alias": "Buscar editorial o alias",
    "New editorial": "Nueva editorial",
    "No editorials match this search.": "Ninguna editorial coincide con esta búsqueda.",
    "Delete editorial?": "¿Eliminar editorial?",
    "Back to editorials": "Volver a editoriales",
    "Edit editorial": "Editar editorial",
    "Other names of this editorial in the external catalogues: an import matches a publisher by the editorial's name or by one of its aliases. To add an alias, fill in the empty row; to add more, save and continue editing.": "Otros nombres de esta editorial en los catálogos externos: una importación reconoce a una editorial por su nombre o por uno de sus alias. Para añadir un alias, llena la fila vacía; para añadir más, guarda y sigue editando.",
    "“%(name)s” is repeated: aliases are compared ignoring case, accents and spaces.": "“%(name)s” está repetido: los alias se comparan sin distinguir mayúsculas, acentos ni espacios.",
    "Editorial created: %(editorial)s": "Editorial creada: %(editorial)s",
    "Editorial saved: %(editorial)s": "Editorial guardada: %(editorial)s",
    "Editorial deleted: %(editorial)s": "Editorial eliminada: %(editorial)s",
    "“%(name)s” cannot be deleted: it is the editorial of %(publishings)s.": "“%(name)s” no se puede eliminar: es la editorial de %(publishings)s.",
    "The aliases could not be saved: one of them matches another alias. Check them and try again.": "No se pudieron guardar los alias: uno de ellos coincide con otro alias. Revísalos e inténtalo de nuevo.",
}


# JavaScript texts (djangojs.po), checked the same way.
NEW_JS_TRANSLATIONS = {
    "The participants could not be loaded": "No se pudieron cargar los participantes",
    # MyComicShop series dialog and the cover values of an import (catalog_import.js).
    "Cover: %(values)s": "Portada: %(values)s",
    "MyComicShop ID": "ID de MyComicShop",
    "Store (exclusive)": "Tienda (exclusiva)",
    "Enter a series ID (TID), a MyComicShop URL or a search.": "Escribe el ID de una serie (TID), una URL de MyComicShop o una búsqueda.",
    "The series ID (TID) has too many digits.": "El ID de la serie (TID) tiene demasiados dígitos.",
    "This URL has no series (TID) and no MyComicShop search (q).": "Esta URL no tiene una serie (TID) ni una búsqueda de MyComicShop (q).",
    "Results for “%(query)s”": "Resultados de “%(query)s”",
    "Covers in the saved page": "Portadas de la página guardada",
    "No covers found.": "No se encontraron portadas.",
    "Every cover found is already in Comi.": "Todas las portadas encontradas ya están en Comi.",
    "A batch takes variants of a single series.": "Un lote solo admite variantes de una misma serie.",
    "The page does not give the ID of this series, so its variants cannot be a batch.": "La página no indica el ID de esta serie, así que sus variantes no pueden formar un lote.",
    "Cover #%(label)s": "Portada #%(label)s",
    "Already in Comi": "Ya está en Comi",
    "Limited to %(count)s": "Limitada a %(count)s",
    "Printing: %(printing)s": "Impresión: %(printing)s",
    "Store: %(name)s": "Tienda: %(name)s",
    "Event: %(name)s": "Evento: %(name)s",
    "The catalogue lists no covers for this series.": "El catálogo no tiene portadas de esta serie.",
    "Every cover of this series is already in Comi.": "Todas las portadas de esta serie ya están en Comi.",
    "Cover from %(source)s (downloaded when you save)": "Portada de %(source)s (se descarga al guardar)",
    "Publishing: %(name)s": "Publishing: %(name)s",
    "Publishing not found in Comi: %(name)s. Choose it or create it.": "Publishing que no está en Comi: %(name)s. Elígelo o créalo.",
    "Use %(name)s": "Usar %(name)s",
    "Issue already in Comi: %(name)s": "Issue que ya está en Comi: %(name)s",
    "Issue not in Comi yet: it is created when you save.": "El issue todavía no está en Comi: se crea al guardar.",
    "Editorial not found in Comi: %(name)s": "Editorial que no está en Comi: %(name)s",
    "Creators not found in Comi (not added): %(names)s": "Creadores que no están en Comi (no se añaden): %(names)s",
    "Cover artists not found in Comi (not added): %(names)s": "Artistas de portada que no están en Comi (no se añaden): %(names)s",
    "A · Main cover": "A · Portada principal",
    "Open in %(source)s": "Abrir en %(source)s",
    "Loaded from %(source)s. Check the values, then save.": "Cargado de %(source)s. Revisa los valores y guarda.",
    "Enter the issue's ID in the catalogue.": "Escribe el ID del issue en el catálogo.",
    "The catalogue could not be read. Try again.": "No se pudo leer el catálogo. Inténtalo de nuevo.",
    "Copied": "Copiado",
    "Imported cover (downloaded when you save)": "Portada importada (se descarga al guardar)",
    "Could not copy": "No se pudo copiar",
    "Create publishing": "Crear publishing",
    "It could not be created. Check your session and try again.": "No se pudo crear. Revisa tu sesión e inténtalo de nuevo.",
    "It could not be created. Check your connection and try again.": "No se pudo crear. Revisa tu conexión e inténtalo de nuevo.",
    "Your changes were restored. Check them, then save.": "Se recuperaron tus cambios. Revísalos y guarda.",
    "Choose an editorial…": "Elige una editorial…",
    "Existing editorial": "Editorial existente",
    "Remember “%(source)s” as an alias of %(editorial)s": "Recordar “%(source)s” como alias de %(editorial)s",
    "Remember “%(source)s” as an alias of the chosen editorial": "Recordar “%(source)s” como alias de la editorial elegida",
    "Use this editorial": "Usar esta editorial",
    "Choose an editorial first.": "Elige primero una editorial.",
    "It could not be saved. Check your session and try again.": "No se pudo guardar. Revisa tu sesión e inténtalo de nuevo.",
    "It could not be saved. Check your connection and try again.": "No se pudo guardar. Revisa tu conexión e inténtalo de nuevo.",
    "The publisher “%(name)s” is not in Comi. Choose the editorial it is, or create it with +.": "La editorial “%(name)s” del catálogo no está en Comi. Elige a cuál corresponde, o créala con +.",
    "The artists could not be created. Check your session and try again.": "No se pudieron crear los artistas. Revisa tu sesión e inténtalo de nuevo.",
    "The artists could not be created. Check your connection and try again.": "No se pudieron crear los artistas. Revisa tu conexión e inténtalo de nuevo.",
    "Added to the form: %(names)s.": "Añadidos al formulario: %(names)s.",
    "Create artist %(name)s": "Crear el artista %(name)s",
    "Editorial: %(name)s": "Editorial: %(name)s",
    "Creators not found in Comi (create them with +):": "Creadores que no están en Comi (créalos con +):",
    "Cover artists not found in Comi (create them with +):": "Artistas de portada que no están en Comi (créalos con +):",
    "Create all missing artists": "Crear todos los artistas que faltan",
    "“%(source)s” is now an alias of %(editorial)s: next imports find it.": "“%(source)s” ahora es un alias de %(editorial)s: las próximas importaciones la encuentran.",
    "Editorial chosen: %(editorial)s.": "Editorial elegida: %(editorial)s.",
    # Collectables piece form (collectable_form.js).
    "Choose an article": "Elige un artículo",
    "Choose an article first": "Elige primero un artículo",
    "No purchases of this article to sell": "No hay compras de este artículo para vender",
    "The purchases could not be loaded": "No se pudieron cargar las compras",
    # Gestión article form (article_form.js).
    "New image: %(name)s (applied on save)": "Nueva imagen: %(name)s (se aplica al guardar)",
    # Probable matches of the MyComicShop series dialog and their "Link" (catalog_import.js).
    "Link": "Vincular",
    "Possibly in Comi: %(cover)s": "Posiblemente en Comi: %(cover)s",
    "Mark this MyComicShop cover as %(edition)s": "Marcar esta portada de MyComicShop como %(edition)s",
    "Mark the MyComicShop cover #%(label)s as %(edition)s? Its MyComicShop ID is saved on that edition.": "¿Marcar la portada #%(label)s de MyComicShop como %(edition)s? Su ID de MyComicShop se guarda en esa edición.",
    "The cover could not be linked. Try again.": "No se pudo vincular la portada. Inténtalo de nuevo.",
    "Linked: %(edition)s is this cover now.": "Vinculada: %(edition)s es ahora esta portada.",
    "The cover could not be linked. Check your connection and try again.": "No se pudo vincular la portada. Revisa tu conexión e inténtalo de nuevo.",
    "Publishing in Comi: %(name)s": "Publishing en Comi: %(name)s",
    "No publishing in Comi matches this series, so the covers it already has without a MyComicShop ID are not detected.": "Ningún publishing de Comi coincide con esta serie, así que no se detectan las portadas que ya tiene sin ID de MyComicShop.",
    # A new import batch from the series dialog (catalog_series_dialog.js).
    "Import selected (%(count)s)": "Importar seleccionadas (%(count)s)",
    "A batch can have at most %(count)s variants.": "Un lote puede tener como máximo %(count)s variantes.",
    "Add to the batch": "Añadir al lote",
    "Creating the import batch…": "Creando el lote de importación…",
    "The import batch could not be created. Try again.": "No se pudo crear el lote de importación. Inténtalo de nuevo.",
    "The import batch could not be created. Check your connection and try again.": "No se pudo crear el lote de importación. Revisa tu conexión e inténtalo de nuevo.",
    # The selection of an import batch, saved at each change (import_batch_selection.js).
    "Check the variants to create: each change is saved at once.": "Marca las variantes que quieres crear: cada cambio se guarda al momento.",
    "Selection saved.": "Selección guardada.",
    "Selection not saved: %(error)s": "Selección no guardada: %(error)s",
    "Selection not saved. Check your connection and try again.": "Selección no guardada. Revisa tu conexión e inténtalo de nuevo.",
    "Selection not saved. Check your session and try again.": "Selección no guardada. Revisa tu sesión e inténtalo de nuevo.",
}


NEW_PLURALS = {
    (
        "%(count)d edition of this publishing has a format “%(series_type)s” publishings cannot have: change its "
        "format first.",
        "%(count)d editions of this publishing have a format “%(series_type)s” publishings cannot have: change "
        "their format first.",
    ): (
        "%(count)d edición de este publishing tiene un formato que el tipo “%(series_type)s” no admite: cambia "
        "antes su formato.",
        "%(count)d ediciones de este publishing tienen un formato que el tipo “%(series_type)s” no admite: cambia "
        "antes su formato.",
    ),
    (
        "You unlocked %(count)d achievement: see it on your profile.",
        "You unlocked %(count)d achievements: see them on your profile.",
    ): ("Desbloqueaste %(count)d logro: míralo en tu perfil.", "Desbloqueaste %(count)d logros: míralos en tu perfil."),
    ("%(counter)s user", "%(counter)s users"): ("%(counter)s usuario", "%(counter)s usuarios"),
    ("%(counter)s achievement", "%(counter)s achievements"): ("%(counter)s logro", "%(counter)s logros"),
    ("%(earned)s of %(counter)s challenge", "%(earned)s of %(counter)s challenges"): (
        "%(earned)s de %(counter)s reto",
        "%(earned)s de %(counter)s retos",
    ),
    ("Have at least %(count)s comic in your collection", "Have at least %(count)s comics in your collection"): (
        "Ten al menos %(count)s cómic en tu colección",
        "Ten al menos %(count)s cómics en tu colección",
    ),
    ("Be a member for at least %(count)s full year", "Be a member for at least %(count)s full years"): (
        "Sé miembro durante al menos %(count)s año completo",
        "Sé miembro durante al menos %(count)s años completos",
    ),
    (
        "Own at least %(count)s very rare or legendary edition",
        "Own at least %(count)s very rare or legendary editions",
    ): (
        "Ten al menos %(count)s edición muy rara o legendaria",
        "Ten al menos %(count)s ediciones muy raras o legendarias",
    ),
    ("Own at least %(count)s signed piece", "Own at least %(count)s signed pieces"): (
        "Ten al menos %(count)s pieza firmada",
        "Ten al menos %(count)s piezas firmadas",
    ),
    ("Own %(count)s different edition of the same issue", "Own %(count)s different editions of the same issue"): (
        "Ten %(count)s edición distinta del mismo número",
        "Ten %(count)s ediciones distintas del mismo número",
    ),
    ("Buy %(count)s comic on the same day", "Buy %(count)s comics on the same day"): (
        "Compra %(count)s cómic el mismo día",
        "Compra %(count)s cómics el mismo día",
    ),
    ("Complete %(count)s connecting", "Complete %(count)s connectings"): (
        "Completa %(count)s connecting",
        "Completa %(count)s connectings",
    ),
    ("Complete %(count)s reading arc", "Complete %(count)s reading arcs"): (
        "Completa %(count)s arco de lectura",
        "Completa %(count)s arcos de lectura",
    ),
    (
        "You have %(count)d achievement: see it on your profile.",
        "You have %(count)d achievements: see them on your profile.",
    ): (
        "Tienes %(count)d logro: míralo en tu perfil.",
        "Tienes %(count)d logros: míralos en tu perfil.",
    ),
    ("Announcement sent to %(count)d user.", "Announcement sent to %(count)d users."): (
        "Aviso enviado a %(count)d usuario.",
        "Aviso enviado a %(count)d usuarios.",
    ),
    ("Read by %(read)s of %(counter)s recipient", "Read by %(read)s of %(counter)s recipients"): (
        "Leído por %(read)s de %(counter)s destinatario",
        "Leído por %(read)s de %(counter)s destinatarios",
    ),
    ("%(counter)s article", "%(counter)s articles"): ("%(counter)s artículo", "%(counter)s artículos"),
    ("%(counter)s piece registered", "%(counter)s pieces registered"): (
        "%(counter)s pieza registrada",
        "%(counter)s piezas registradas",
    ),
    (
        "“%(name)s” cannot be deleted: %(count)d piece of it is registered.",
        "“%(name)s” cannot be deleted: %(count)d pieces of it are registered.",
    ): (
        "“%(name)s” no se puede eliminar: tiene %(count)d pieza registrada.",
        "“%(name)s” no se puede eliminar: tiene %(count)d piezas registradas.",
    ),
    ("%(counter)s brand", "%(counter)s brands"): ("%(counter)s marca", "%(counter)s marcas"),
    ("%(counter)s line", "%(counter)s lines"): ("%(counter)s línea", "%(counter)s líneas"),
    (
        "“%(name)s” cannot be deleted: it has %(count)d line.",
        "“%(name)s” cannot be deleted: it has %(count)d lines.",
    ): (
        "“%(name)s” no se puede eliminar: tiene %(count)d línea.",
        "“%(name)s” no se puede eliminar: tiene %(count)d líneas.",
    ),
    (
        "“%(name)s” cannot be deleted: %(count)d article belongs to it.",
        "“%(name)s” cannot be deleted: %(count)d articles belong to it.",
    ): (
        "“%(name)s” no se puede eliminar: tiene %(count)d artículo.",
        "“%(name)s” no se puede eliminar: tiene %(count)d artículos.",
    ),
    # Why a brand or line of the Gestión lists cannot be deleted (data-delete-blocked).
    (
        "It has %(counter)s line: delete it or move it to another brand first.",
        "It has %(counter)s lines: delete them or move them to another brand first.",
    ): (
        "Tiene %(counter)s línea: elimínala o muévela a otra marca primero.",
        "Tiene %(counter)s líneas: elimínalas o muévelas a otra marca primero.",
    ),
    (
        "%(counter)s article belongs to it: move it to another line first.",
        "%(counter)s articles belong to it: move them to another line first.",
    ): (
        "Tiene %(counter)s artículo: muévelo a otra línea primero.",
        "Tiene %(counter)s artículos: muévelos a otra línea primero.",
    ),
    # Reverting an issue's series or number while editions follow it.
    (
        "it changes the series or number, and %(count)d edition that shares them would no longer match "
        "its issue. Correct them from the edition.",
        "it changes the series or number, and %(count)d editions that share them would no longer match "
        "their issue. Correct them from the editions.",
    ): (
        "cambia la serie o el número, y %(count)d edición que los comparte dejaría de coincidir con su issue. "
        "Corrígelos desde la edición.",
        "cambia la serie o el número, y %(count)d ediciones que los comparten dejarían de coincidir con su "
        "issue. Corrígelos desde las ediciones.",
    ),
    # Gestión of the MyComicShop import batches.
    ("%(count)d edition created.", "%(count)d editions created."): (
        "%(count)d edición creada.",
        "%(count)d ediciones creadas.",
    ),
    ("%(count)d artist created.", "%(count)d artists created."): (
        "%(count)d artista creado.",
        "%(count)d artistas creados.",
    ),
    (
        "%(count)d variant could not be created: see its errors.",
        "%(count)d variants could not be created: see their errors.",
    ): (
        "%(count)d variante no se pudo crear: mira sus errores.",
        "%(count)d variantes no se pudieron crear: mira sus errores.",
    ),
    ("%(counter)s import batch", "%(counter)s import batches"): (
        "%(counter)s lote de importación",
        "%(counter)s lotes de importación",
    ),
    ("%(counter)s variant", "%(counter)s variants"): ("%(counter)s variante", "%(counter)s variantes"),
    ("%(counter)s pending", "%(counter)s pending"): ("%(counter)s pendiente", "%(counter)s pendientes"),
    ("%(counter)s created", "%(counter)s created"): ("%(counter)s creada", "%(counter)s creadas"),
    ("%(counter)s linked", "%(counter)s linked"): ("%(counter)s vinculada", "%(counter)s vinculadas"),
    ("%(counter)s failed", "%(counter)s failed"): ("%(counter)s con error", "%(counter)s con errores"),
    ("Story: %(counter)s number", "Story: %(counter)s numbers"): (
        "Historia: %(counter)s número",
        "Historia: %(counter)s números",
    ),
    ("Cover: %(counter)s variant", "Cover: %(counter)s variants"): (
        "Portada: %(counter)s variante",
        "Portada: %(counter)s variantes",
    ),
    # Gestión of the participants (Dealer).
    ("%(counter)s participant", "%(counter)s participants"): ("%(counter)s participante", "%(counter)s participantes"),
    ("%(counter)s collection piece", "%(counter)s collection pieces"): (
        "%(counter)s pieza de colección",
        "%(counter)s piezas de colección",
    ),
    ("%(counter)s collectable piece", "%(counter)s collectable pieces"): (
        "%(counter)s pieza de collectables",
        "%(counter)s piezas de collectables",
    ),
    # Gestión of the titles (Title). The publishing count reuses the publishing list's entry.
    ("%(counter)s title", "%(counter)s titles"): ("%(counter)s título", "%(counter)s títulos"),
    ("%(counter)s publishing", "%(counter)s publishings"): ("%(counter)s publishing", "%(counter)s publishings"),
    # Gestión of the artists (Artist).
    ("%(counter)s artist", "%(counter)s artists"): ("%(counter)s artista", "%(counter)s artistas"),
    ("%(counter)s story credit", "%(counter)s story credits"): (
        "%(counter)s crédito de historia",
        "%(counter)s créditos de historia",
    ),
    ("%(counter)s cover credit", "%(counter)s cover credits"): (
        "%(counter)s crédito de portada",
        "%(counter)s créditos de portada",
    ),
    ("%(counter)s signature", "%(counter)s signatures"): ("%(counter)s firma", "%(counter)s firmas"),
    # Gestión of the editorials (Editorial). The publishing count reuses the publishing list's entry.
    ("%(counter)s editorial", "%(counter)s editorials"): ("%(counter)s editorial", "%(counter)s editoriales"),
    (
        "It has %(counter)s alias, which is deleted with it.",
        "It has %(counter)s aliases, which are deleted with it.",
    ): (
        "Tiene %(counter)s alias, que se elimina con ella.",
        "Tiene %(counter)s alias, que se eliminan con ella.",
    ),
}


NEW_JS_PLURALS = {
    ("%(count)s cover. Choose the one to import.", "%(count)s covers. Choose the one to import."): (
        "%(count)s portada. Elige la que quieres importar.",
        "%(count)s portadas. Elige la que quieres importar.",
    ),
    ("%(count)s cover. Select the ones to import.", "%(count)s covers. Select the ones to import."): (
        "%(count)s portada. Marca las que quieres importar.",
        "%(count)s portadas. Marca las que quieres importar.",
    ),
}

NEW_CONTEXT_TRANSLATIONS = {
    ("pieces", "All (newest trade first)"): "Todas (más recientes primero)",
    ("rarities", "All"): "Todas",
    ("challenge", "Earned"): "Conseguido",
    ("challenge", "Not earned yet"): "Aún no conseguido",
    ("change request", "New"): "Nueva",
    ("requests", "All"): "Todas",
    ("save button", "Update"): "Actualizar",
    ("categories", "All"): "Todas",
    ("article", "Limited to"): "Limitado a",
    ("articles", "All"): "Todos",
    ("lines", "All"): "Todas",
    ("brands", "All"): "Todas",
    # MyComicShop import batches.
    ("import batch", "Open"): "Abierto",
    ("import batch", "Closed"): "Cerrado",
    ("import row", "No match"): "Sin coincidencia",
    ("import row", "Possible match"): "Posible coincidencia",
    ("import row", "Pending"): "Pendiente",
    ("import row", "Created"): "Creada",
    ("import row", "Linked"): "Vinculada",
    ("import row", "Failed"): "Con error",
    ("import row", "Changed"): "Modificada",
}


class SpanishCatalogTests(SimpleTestCase):
    def test_po_file_has_the_new_entries(self) -> None:
        # Runs everywhere (no gettext tools needed); the compiled check below is the stronger one.
        source = SPANISH_PO.read_text(encoding="utf-8")
        for msgid, msgstr in NEW_TRANSLATIONS.items():
            with self.subTest(msgid=msgid):
                self.assertIn(f'\nmsgid "{msgid}"\nmsgstr "{msgstr}"\n', source)

    @unittest.skipUnless(shutil.which("msgfmt"), "GNU gettext (msgfmt) is not installed")
    def test_compiled_catalog_translates_the_new_texts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            compiled = Path(tmp) / "django.mo"
            # --check also validates the whole file (format strings, headers), like a real build.
            result = subprocess.run(
                ["msgfmt", "--check", "-o", str(compiled), str(SPANISH_PO)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with compiled.open("rb") as fh:
                catalog = gettext.GNUTranslations(fh)

        for source, spanish in NEW_TRANSLATIONS.items():
            with self.subTest(msgid=source):
                self.assertEqual(catalog.gettext(source), spanish)
        for (context, source), spanish in NEW_CONTEXT_TRANSLATIONS.items():
            with self.subTest(context=context, msgid=source):
                self.assertEqual(catalog.pgettext(context, source), spanish)
        for (singular, plural), forms in NEW_PLURALS.items():
            for count, spanish in [(1, forms[0]), (2, forms[1])]:
                with self.subTest(msgid=singular, count=count):
                    self.assertEqual(catalog.ngettext(singular, plural, count), spanish)

    def test_js_po_file_has_the_new_entries(self) -> None:
        source = SPANISH_JS_PO.read_text(encoding="utf-8")
        for msgid, msgstr in NEW_JS_TRANSLATIONS.items():
            with self.subTest(msgid=msgid):
                self.assertIn(f'\nmsgid "{msgid}"\nmsgstr "{msgstr}"\n', source)

    @unittest.skipUnless(shutil.which("msgfmt"), "GNU gettext (msgfmt) is not installed")
    def test_compiled_js_catalog_translates_the_new_texts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            compiled = Path(tmp) / "djangojs.mo"
            result = subprocess.run(
                ["msgfmt", "--check", "-o", str(compiled), str(SPANISH_JS_PO)], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            with compiled.open("rb") as fh:
                catalog = gettext.GNUTranslations(fh)
        for source, spanish in NEW_JS_TRANSLATIONS.items():
            with self.subTest(msgid=source):
                self.assertEqual(catalog.gettext(source), spanish)
        for (singular, plural), forms in NEW_JS_PLURALS.items():
            for count, spanish in [(1, forms[0]), (2, forms[1])]:
                with self.subTest(msgid=singular, count=count):
                    self.assertEqual(catalog.ngettext(singular, plural, count), spanish)
