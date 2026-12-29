// What is looked up in MyComicShop, and the requests that carry it. Shared by the import box of the
// edition form (catalog_import.js), Gestión → Imports (import_batch_list.html) and the series dialog
// (catalog_series_dialog.js), so it is included before them. A lookup is exactly one of:
//
//   {tid}   a series id, typed or held by a pasted URL: every variant of the series.
//   {q}     a search ("Spawn 265"), typed or held by a pasted URL: only its results, which is what
//           a long series needs.
//   {page}  a results page the user saved from the browser (a File): the way in when the site
//           answers Comi with a check only a browser passes.
//
// The server keeps nothing between calls: the lookup goes with every request, the File included.
(function () {
  "use strict";

  const SITE = "mycomicshop.com";
  const SITE_ORIGIN = `https://www.${SITE}`;

  // The words of a MyComicShop URL's search ("…/search?q=spawn+265"), "" when it has none or the URL
  // is not theirs. The site mixes the case of its parameters.
  function searchOf(text) {
    let url;
    try {
      url = new URL(/^[a-z][a-z\d+.-]*:\/\//i.test(text) ? text : `https://${text.replace(/^\/\//, "")}`);
    } catch (error) {
      return "";
    }
    if (url.hostname !== SITE && !url.hostname.endsWith(`.${SITE}`)) return "";
    const entry = [...url.searchParams].find(([name, value]) => name.toLowerCase() === "q" && value.trim());
    return entry ? entry[1] : "";
  }

  // The lookup typed in an import box: {tid}, {q}, or {error: message for the user}.
  function parse(value) {
    const text = value.trim().replace(/\s+/g, " ");
    if (!text) return { error: gettext("Enter a series ID (TID), a MyComicShop URL or a search.") };
    if (/^\d+$/.test(text)) {
      return text.length <= 10 ? { tid: text } : { error: gettext("The series ID (TID) has too many digits.") };
    }
    const series = text.match(/^\S*[?&]TID=(\d{1,10})(?!\d)/i);
    if (series) return { tid: series[1] };
    if (!/^(?:[a-z][a-z\d+.-]*:)?\/\/|^www\.|^mycomicshop\.com(?:[/?#]|$)/i.test(text)) return { q: text };
    const q = searchOf(text).trim().replace(/\s+/g, " ");
    return q ? { q } : { error: gettext("This URL has no series (TID) and no MyComicShop search (q).") };
  }

  // `value` when it is a page of MyComicShop, else "": the only links the dialog opens from an answer.
  function siteUrl(value) {
    try {
      const url = new URL(value);
      return url.origin === SITE_ORIGIN ? url.href : "";
    } catch (error) {
      return "";
    }
  }

  // {ok, body}: whether the request succeeded and its JSON (null when it is not JSON). Rejects when
  // the server cannot be reached.
  async function send(url, init = {}) {
    const response = await fetch(url, { ...init, headers: { Accept: "application/json" }, credentials: "same-origin" });
    return { ok: response.ok, body: await response.json().catch(() => null) };
  }

  const given = (fields) => Object.entries(fields).filter(([, value]) => value !== undefined && value !== null && value !== "");

  // POST `fields` (an array is sent as a repeated field; empty ones are left out).
  function post(url, fields, csrfToken) {
    const body = new FormData();
    body.append("csrfmiddlewaretoken", csrfToken);
    for (const [name, value] of given(fields)) [value].flat().forEach((item) => body.append(name, item));
    return send(url, { method: "POST", body });
  }

  // Read `url` with `params` and the lookup's search or saved page: a file can only be POSTed. A TID
  // is a parameter of its own in each API, so it goes in `params`.
  function read(url, params, lookup, csrfToken) {
    if (lookup.page) return post(url, { ...params, page: lookup.page }, csrfToken);
    const target = new URL(url, window.location.origin);
    for (const [name, value] of given({ ...params, q: lookup.q })) target.searchParams.set(name, value);
    return send(target);
  }

  // Call `use({page: File})` with each file chosen in `input` (includes/saved_page_input.html). The
  // input is emptied, so choosing the same file again (saved once more, say) counts as a change.
  function onSavedPage(input, use) {
    input.addEventListener("change", () => {
      const page = input.files[0];
      input.value = "";
      if (page) use({ page });
    });
  }

  window.ComiCatalogLookup = { parse, siteUrl, post, read, onSavedPage };
})();
