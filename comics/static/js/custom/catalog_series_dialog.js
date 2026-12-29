// MyComicShop series dialog (includes/catalog_series_dialog.html): the variants of a series, or of
// each series found by a search or listed in a saved page (catalog_mycomicshop_series), one card per
// variant grouped by issue number. Opened by the import box of the edition form (catalog_import.js)
// and by Gestión → Imports (import_batch_list.html) through window.ComiSeriesDialog:
//
//   ComiSeriesDialog.open(lookup, {                     // {tid}, {q} or {page}: catalog_lookup.js
//     fill: { load(ivid, tid, lookup), apply(value) },  // optional: "Import" fills a form
//     onLinked(ivid, existing),                         // optional: a variant was linked
//     returnFocus,                                      // optional: focused once it closes
//   });
//
// With `fill`, each card is a radio: "Import" (or a double click, or Enter) calls fill.load with the
// chosen variant's IVID, its series' TID (null when the page does not say it) and the lookup, sent
// again so the server reads the same results and not the whole series. It resolves to the answer's
// {error, blocked, url} (shown in the dialog) or {value}; the dialog then closes and
// fill.apply(value) runs. Without it, "Import" is hidden and a card only checks its variant. Every
// variant not in Comi yet has a checkbox, unchecked at first (a probable match too: the user may
// know the match is false); "Import selected" makes an import batch of the checked ones
// (manage_import_batch_new, at most `maxBatchRows`, all of one series) and opens its page. A variant
// that is probably an edition Comi already has (same number and letter, no MyComicShop ID yet) can
// be linked to it from its card (confirmed in catalog_link_dialog.js, saved by
// catalog_mycomicshop_link), which saves that ID on it. When MyComicShop blocks Comi, the dialog
// links to the page and takes the copy the user saves of it. Every text from the catalogue goes into
// the page with textContent, never as HTML.
(function () {
  "use strict";

  const catalogLookup = window.ComiCatalogLookup; // catalog_lookup.js
  const seriesDialog = document.getElementById("catalog-series-dialog");
  if (!seriesDialog) return; // the page does not include the dialog

  // seriesUrl, linkUrl, batchUrl, maxBatchRows, sourceName (manage_editions.series_dialog_data).
  const config = JSON.parse(document.getElementById("catalog-series-dialog-data").textContent);
  const seriesTitle = document.getElementById("catalog-series-title");
  const seriesLink = document.getElementById("catalog-series-link");
  const seriesLinkText = document.getElementById("catalog-series-link-text");
  const seriesPublishing = document.getElementById("catalog-series-publishing");
  const seriesStatus = document.getElementById("catalog-series-status");
  const blockedHelp = document.getElementById("catalog-series-blocked");
  const blockedLink = document.getElementById("catalog-series-blocked-link");
  const blockedLinkText = document.getElementById("catalog-series-blocked-link-text");
  const blockedPage = document.getElementById("catalog-series-blocked-page");
  const seriesIssues = document.getElementById("catalog-series-issues");
  const seriesImport = document.getElementById("catalog-series-import");
  const seriesBatch = document.getElementById("catalog-series-batch");
  const seriesBatchText = document.getElementById("catalog-series-batch-text");
  const seriesBatchHint = document.getElementById("catalog-series-batch-hint");
  const seriesDefaultTitle = seriesTitle.textContent;
  const csrfToken = seriesDialog.querySelector("[name=csrfmiddlewaretoken]").value;

  let shownLookup = null; // the lookup whose variants are shown, sent again with every import
  let options = {}; // those of the open() that shows it
  // Bumped by every request the dialog makes and when it closes: an answer that arrives for an older
  // request (or once the dialog is closed) is dropped.
  let seriesRequest = 0;
  // The variants shown, by IVID, each as {variant, series}: a card is rebuilt from it after a link,
  // and importing, linking or batching a variant uses the TID of its own series.
  const shownVariants = new Map();
  const picked = new Set(); // the IVIDs checked for an import batch
  let batchBusy = false; // the batch is being created

  const isShown = () => seriesDialog.classList.contains("show");
  const tidOf = (ivid) => shownVariants.get(Number(ivid)).series.tid;

  function showSeriesStatus(text, isError = false) {
    seriesStatus.textContent = text;
    seriesStatus.classList.toggle("catalog-import__status--error", isError);
    blockedHelp.hidden = true;
  }

  // "Open in MyComicShop", hidden when `url` is not a page of the site.
  function setSiteLink(link, linkText, url) {
    const href = catalogLookup.siteUrl(url);
    link.hidden = !href;
    if (href) link.href = href;
    else link.removeAttribute("href");
    linkText.textContent = interpolate(gettext("Open in %(source)s"), { source: config.sourceName }, true);
  }

  // The error of an answer (`fallback` when it has none) and, when MyComicShop blocked Comi, what to
  // do: open the page in the browser, save it and give it to the dialog.
  function showFailure(answer, fallback) {
    showSeriesStatus((answer && answer.error) || fallback, true);
    if (!answer || !answer.blocked) return;
    setSiteLink(blockedLink, blockedLinkText, answer.url);
    blockedHelp.hidden = false;
    if (isShown()) focusBlockedHelp();
  }

  const focusBlockedHelp = () => (blockedLink.hidden ? blockedPage : blockedLink).focus();

  const seriesRadios = () => [...seriesIssues.querySelectorAll("input[type=radio]")];
  const chosenRadio = () => seriesRadios().find((radio) => radio.checked) || null;

  // The chosen variant, else the first one that can be chosen or checked, else what to do when the
  // site blocked Comi, else Cancel.
  function focusInDialog() {
    const target =
      chosenRadio() ||
      seriesRadios().find((radio) => !radio.disabled) ||
      seriesIssues.querySelector("input[data-pick]");
    if (target) target.focus();
    else if (!blockedHelp.hidden) focusBlockedHelp();
    else seriesDialog.querySelector("[data-bs-dismiss=modal]").focus();
  }

  // Why the checked variants cannot be a batch, "" when they can: it takes one series, with its TID.
  function batchProblem() {
    const tids = new Set([...picked].map(tidOf));
    if (tids.size > 1) return gettext("A batch takes variants of a single series.");
    if (picked.size && ![...tids][0]) {
      return gettext("The page does not give the ID of this series, so its variants cannot be a batch.");
    }
    if (picked.size > config.maxBatchRows) {
      return interpolate(gettext("A batch can have at most %(count)s variants."), { count: config.maxBatchRows }, true);
    }
    return "";
  }

  // "Import selected (N)": disabled with nothing checked, a selection that cannot be a batch (with a
  // hint saying why) or while the batch is being created.
  function updateBatch() {
    const count = picked.size;
    const problem = batchProblem();
    seriesBatchText.textContent = interpolate(gettext("Import selected (%(count)s)"), { count }, true);
    seriesBatchHint.textContent = problem;
    seriesBatchHint.hidden = !problem;
    seriesBatch.disabled = count === 0 || Boolean(problem) || batchBusy;
  }

  function chip(text, extraClass = "") {
    const element = document.createElement("span");
    element.className = `md-assist-chip ${extraClass}`.trim();
    element.textContent = text;
    return element;
  }

  // A probable match of a variant (an edition with the same number and letter, no IVID yet): its
  // thumbnail, a link to it (new tab) and "Link", which stores the variant's IVID on it. Outside the
  // card's label, so neither the link nor the button picks the variant.
  function probableBlock(variant, edition) {
    const block = document.createElement("div");
    block.className = "catalog-series__probable";
    if (edition.thumb_url) {
      const image = document.createElement("img");
      image.className = "catalog-series__probable-thumb";
      image.loading = "lazy";
      image.decoding = "async";
      image.alt = "";
      image.src = edition.thumb_url;
      block.append(image);
    }
    const link = document.createElement("a");
    link.className = "catalog-series__probable-link";
    link.href = edition.url;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = edition.label;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "md-btn md-btn--text catalog-series__probable-button";
    const icon = document.createElement("span");
    icon.className = "material-symbols-outlined";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "link";
    button.append(icon, document.createTextNode(` ${gettext("Link")}`));
    button.title = interpolate(gettext("Mark this MyComicShop cover as %(edition)s"), { edition: edition.label }, true);
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      linkVariant(variant, edition, button);
    });
    block.append(link, button);
    return block;
  }

  // Store the variant's IVID on the probable edition (after the user confirms) and show the card as
  // already in Comi. Errors go to the dialog's status line.
  async function linkVariant(variant, edition, button) {
    if (button.disabled) return;
    const confirmed = await window.ComiLinkDialog.confirm(variant, edition);
    if (!confirmed || !document.contains(button)) {
      if (document.contains(button)) button.focus();
      return;
    }
    const request = seriesRequest; // not bumped: an import or a reload in progress keeps going
    // The series' TID is stored on the edition's publishing when it has none yet.
    const fields = { edition: edition.id, ivid: variant.ivid, tid: tidOf(variant.ivid) };
    button.disabled = true;
    try {
      const { ok, body: answer } = await catalogLookup.post(config.linkUrl, fields, csrfToken);
      if (request !== seriesRequest) return; // the dialog was closed or shows another series
      if (!ok || !answer || !answer.existing) {
        showFailure(answer, gettext("The cover could not be linked. Try again."));
        return;
      }
      showLinked(variant, answer.existing);
      if (options.onLinked) options.onLinked(variant.ivid, answer.existing);
      // The button is gone with the old card: focus goes to the link of the edition it now is.
      const linked = seriesIssues.querySelector(`.catalog-series__card[data-ivid="${variant.ivid}"] .catalog-series__existing`);
      if (linked) linked.focus();
      showSeriesStatus(interpolate(gettext("Linked: %(edition)s is this cover now."), { edition: answer.existing.label }, true));
    } catch (error) {
      if (request === seriesRequest) showSeriesStatus(gettext("The cover could not be linked. Check your connection and try again."), true);
    } finally {
      button.disabled = false;
    }
  }

  // After a link: the variant's card turns into "Already in Comi" (and leaves the batch selection),
  // and the edition is no longer a probable match of any other variant (it has an IVID now).
  function showLinked(variant, existing) {
    picked.delete(variant.ivid);
    shownVariants.forEach(({ variant: other, series }) => {
      const linked = other.ivid === variant.ivid;
      const probable = linked ? [] : (other.probable || []).filter((item) => item.id !== existing.id);
      if (!linked && probable.length === (other.probable || []).length) return;
      const updated = { ...other, probable, existing: linked ? existing : other.existing };
      const card = seriesIssues.querySelector(`.catalog-series__card[data-ivid="${other.ivid}"]`);
      if (!card) return;
      const oldRadio = card.querySelector("input[type=radio]");
      const wasChosen = Boolean(oldRadio && oldRadio.checked);
      const replacement = variantCard(updated, series);
      card.replaceWith(replacement);
      const radio = replacement.querySelector("input[type=radio]");
      if (radio) radio.checked = wasChosen && !radio.disabled;
    });
    seriesImport.disabled = !chosenRadio() || Boolean(seriesImport.dataset.busy);
    updateBatch();
  }

  // The checkbox that puts a variant (not in Comi yet) in the import batch.
  function pickBox(variant) {
    const wrapper = document.createElement("div");
    wrapper.className = "form-check catalog-series__pick";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.className = "form-check-input";
    box.id = `catalog-series-pick-${variant.ivid}`;
    box.value = String(variant.ivid);
    box.dataset.pick = "";
    box.checked = picked.has(variant.ivid);
    const label = document.createElement("label");
    label.className = "form-check-label";
    label.htmlFor = box.id;
    label.textContent = gettext("Add to the batch");
    const which = document.createElement("span");
    which.className = "visually-hidden";
    which.textContent = ` #${variant.label}`;
    label.append(which);
    wrapper.append(box, label);
    return wrapper;
  }

  // A variant's card. Its label holds the cover and the details: with `fill`, it is a radio
  // (disabled when Comi already has the variant); without it, it checks the variant's checkbox.
  // The variants already in Comi link to their edition and have no checkbox; the others show their
  // probable editions with their "Link". `series` is the one the variant is listed in.
  function variantCard(variant, series) {
    shownVariants.set(variant.ivid, { variant, series });
    const fills = Boolean(options.fill);
    const probable = variant.existing ? [] : variant.probable || [];
    const card = document.createElement("div");
    card.className = "catalog-series__card";
    card.dataset.ivid = String(variant.ivid);
    const choice = document.createElement("label");
    choice.className = "catalog-series__choice";
    const pick = variant.existing ? null : pickBox(variant);
    let radio = null;
    if (fills) {
      radio = document.createElement("input");
      radio.type = "radio";
      radio.name = "catalog-series-variant";
      radio.value = String(variant.ivid);
      radio.className = "visually-hidden";
      radio.disabled = Boolean(variant.existing);
    } else if (pick) {
      choice.htmlFor = pick.querySelector("input").id;
    }

    const thumb = document.createElement("span");
    thumb.className = "catalog-series__thumb";
    if (variant.thumb_url) {
      const image = document.createElement("img");
      image.loading = "lazy";
      image.decoding = "async";
      image.referrerPolicy = "no-referrer";
      image.alt = interpolate(gettext("Cover #%(label)s"), { label: variant.label }, true);
      image.src = variant.thumb_url;
      thumb.append(image);
    } else {
      const icon = document.createElement("span");
      icon.className = "material-symbols-outlined";
      icon.setAttribute("aria-hidden", "true");
      icon.textContent = "image";
      thumb.append(icon);
    }

    const name = document.createElement("span");
    name.className = "catalog-series__name";
    name.textContent = variant.variant || variant.label;
    name.title = `#${variant.label}`;

    const facts = document.createElement("span");
    facts.className = "catalog-series__facts";
    facts.textContent = [variant.date, variant.price ? `$${variant.price}` : ""].filter(Boolean).join(" · ");

    const chips = document.createElement("span");
    chips.className = "catalog-series__chips";
    if (variant.existing) chips.append(chip(gettext("Already in Comi"), "md-assist-chip--primary"));
    probable.forEach((edition) => {
      chips.append(chip(interpolate(gettext("Possibly in Comi: %(cover)s"), { cover: edition.cover }, true), "catalog-series__probable-chip"));
    });
    if (variant.ratio) chips.append(chip(variant.ratio));
    if (variant.limited_to) chips.append(chip(interpolate(gettext("Limited to %(count)s"), { count: variant.limited_to }, true)));
    if (variant.printing) chips.append(chip(interpolate(gettext("Printing: %(printing)s"), { printing: variant.printing }, true)));
    if (variant.retailer_exclusive) {
      chips.append(chip(interpolate(gettext("Store: %(name)s"), { name: variant.retailer_exclusive }, true)));
    }
    if (variant.event_exclusive) {
      chips.append(chip(interpolate(gettext("Event: %(name)s"), { name: variant.event_exclusive }, true)));
    }

    if (radio) choice.append(radio);
    choice.append(thumb, name);
    if (facts.textContent) choice.append(facts);
    if (chips.childElementCount) choice.append(chips);
    if (variant.note) {
      const note = document.createElement("span");
      note.className = "catalog-series__note";
      note.textContent = variant.note;
      note.title = variant.note;
      choice.append(note);
    }
    if (radio) {
      // A double click picks the variant and imports it.
      choice.addEventListener("dblclick", () => {
        if (radio.disabled) return;
        radio.checked = true;
        importChosen();
      });
    }
    card.append(choice);
    if (pick) {
      card.append(pick);
      card.classList.toggle("is-picked", picked.has(variant.ivid));
    }

    if (variant.existing) {
      card.classList.add("is-existing");
      const link = document.createElement("a");
      link.className = "catalog-series__existing";
      link.href = variant.existing.url;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = variant.existing.label;
      card.append(link);
    }
    probable.forEach((edition) => card.append(probableBlock(variant, edition)));
    return card;
  }

  const seriesName = (info) => {
    const details = [info.year, info.publisher].filter(Boolean).join(", ");
    return details ? `${info.title} (${details})` : info.title;
  };

  const publishingNote = (info) =>
    info.publishing
      ? interpolate(gettext("Publishing in Comi: %(name)s"), { name: info.publishing.label }, true)
      : gettext("No publishing in Comi matches this series, so the covers it already has without a MyComicShop ID are not detected.");

  // One fieldset per issue number, with a card per variant.
  function issueFields({ series, issues }) {
    return issues.map((issue) => {
      const field = document.createElement("fieldset");
      field.className = "catalog-series__issue";
      const legend = document.createElement("legend");
      legend.className = "md-title-small";
      legend.textContent = `#${issue.number}`;
      const grid = document.createElement("div");
      grid.className = "catalog-series__grid";
      grid.append(...issue.variants.map((variant) => variantCard(variant, series)));
      field.append(legend, grid);
      return field;
    });
  }

  // One series of a search or a saved page: its own heading (what the dialog's header says of the
  // series when it is loaded by TID) and its issues.
  function seriesSection(group, index) {
    const section = document.createElement("section");
    section.className = "catalog-series__group";
    const heading = document.createElement("h3");
    heading.className = "md-title-medium mb-0";
    heading.id = `catalog-series-group-${index}`;
    heading.textContent = seriesName(group.series);
    section.setAttribute("aria-labelledby", heading.id);
    const link = document.createElement("a");
    link.className = "md-btn md-btn--text catalog-series__link";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const icon = document.createElement("span");
    icon.className = "material-symbols-outlined";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = "open_in_new";
    const linkText = document.createElement("span");
    link.append(icon, linkText);
    setSiteLink(link, linkText, group.series.url);
    const publishing = document.createElement("p");
    publishing.className = "catalog-series__publishing mb-2";
    publishing.textContent = publishingNote(group.series);
    section.append(heading, link, publishing, ...issueFields(group));
    return section;
  }

  // The answer for a TID ({series, issues}): the series is the dialog's title.
  function renderSeries(body) {
    seriesTitle.textContent = seriesName(body.series);
    setSiteLink(seriesLink, seriesLinkText, body.series.url);
    seriesPublishing.textContent = publishingNote(body.series);
    seriesPublishing.hidden = false;
    seriesIssues.replaceChildren(...issueFields(body));
  }

  // The answer for a search or a saved page ({query, url, groups}): a section per series.
  function renderGroups(body) {
    seriesTitle.textContent = body.query
      ? interpolate(gettext("Results for “%(query)s”"), { query: body.query }, true)
      : gettext("Covers in the saved page");
    setSiteLink(seriesLink, seriesLinkText, body.url);
    seriesIssues.replaceChildren(...body.groups.map(seriesSection));
  }

  // What the dialog says once the variants are shown.
  function showCount(isSeries) {
    const count = shownVariants.size;
    if (!count) {
      const none = isSeries ? gettext("The catalogue lists no covers for this series.") : gettext("No covers found.");
      showSeriesStatus(none, true);
    } else if ([...shownVariants.values()].every(({ variant }) => variant.existing)) {
      showSeriesStatus(
        isSeries ? gettext("Every cover of this series is already in Comi.") : gettext("Every cover found is already in Comi.")
      );
    } else {
      const text = options.fill
        ? ngettext("%(count)s cover. Choose the one to import.", "%(count)s covers. Choose the one to import.", count)
        : ngettext("%(count)s cover. Select the ones to import.", "%(count)s covers. Select the ones to import.", count);
      showSeriesStatus(interpolate(text, { count }, true));
    }
  }

  // Show the variants found by `lookup` (see the header for it and for `opts`).
  async function open(lookup, opts = {}) {
    const request = ++seriesRequest;
    const reloaded = isShown(); // from the dialog itself, with a saved page
    options = opts;
    shownLookup = lookup;
    shownVariants.clear();
    picked.clear();
    // batchBusy is not reset here: a batch still being created from a previous opening keeps the
    // button disabled until createBatch ends, so the same selection cannot be posted twice.
    seriesTitle.textContent = seriesDefaultTitle;
    seriesLink.hidden = true;
    seriesPublishing.hidden = true;
    seriesIssues.replaceChildren();
    seriesImport.hidden = !options.fill;
    seriesImport.disabled = true;
    updateBatch();
    showSeriesStatus(gettext("Loading…"));
    // The control that had the focus is hidden now: keep the focus in the dialog.
    if (reloaded) focusInDialog();
    else bootstrap.Modal.getOrCreateInstance(seriesDialog).show();
    const failed = gettext("The catalogue could not be read. Try again.");
    try {
      const { ok, body } = await catalogLookup.read(config.seriesUrl, { id: lookup.tid }, lookup, csrfToken);
      if (request !== seriesRequest) return;
      if (!ok || !body || !(body.series || body.groups)) {
        showFailure(body, failed);
        return;
      }
      if (body.groups) renderGroups(body);
      else renderSeries(body);
      showCount(!body.groups);
      updateBatch();
      if (isShown()) focusInDialog();
    } catch (error) {
      if (request === seriesRequest) showSeriesStatus(failed, true);
    }
  }

  // Load the chosen variant through `fill` and, once loaded, close the dialog and apply it.
  async function importChosen() {
    const fill = options.fill;
    const radio = chosenRadio();
    if (!fill || !radio || radio.disabled || seriesImport.dataset.busy) return;
    const request = ++seriesRequest;
    seriesImport.dataset.busy = "true";
    seriesImport.disabled = true;
    showSeriesStatus(gettext("Loading…"));
    const answer = await fill.load(radio.value, tidOf(radio.value), shownLookup);
    delete seriesImport.dataset.busy;
    seriesImport.disabled = !chosenRadio();
    if (request !== seriesRequest) return; // the dialog was closed meanwhile
    if (answer.error) {
      seriesImport.disabled = false;
      showFailure(answer, answer.error);
      return;
    }
    bootstrap.Modal.getOrCreateInstance(seriesDialog).hide();
    await fill.apply(answer.value);
  }

  // Make an import batch of the checked variants and open its page. Errors (an invalid selection,
  // a variant the series no longer lists or an edition already has, MyComicShop failing) go to the
  // dialog's status line.
  async function createBatch() {
    if (seriesBatch.disabled) return;
    const request = seriesRequest; // not bumped: a link in progress keeps going
    const ivids = [...picked];
    const fields = { tid: tidOf(ivids[0]), ivids, q: shownLookup.q, page: shownLookup.page };
    batchBusy = true;
    updateBatch();
    showSeriesStatus(gettext("Creating the import batch…"));
    try {
      const { ok, body: answer } = await catalogLookup.post(config.batchUrl, fields, csrfToken);
      // Only a page of this site is opened ("//host/..." also starts with "/", so compare origins).
      const target = answer && typeof answer.url === "string" ? new URL(answer.url, window.location.origin) : null;
      if (ok && target && target.origin === window.location.origin) {
        // The batch exists now: open it even if the dialog was closed meanwhile (the button stays
        // disabled while the page leaves).
        window.location.assign(target.href);
        return;
      }
      if (request === seriesRequest) {
        showFailure(answer, gettext("The import batch could not be created. Try again."));
      }
    } catch (error) {
      if (request === seriesRequest) {
        showSeriesStatus(gettext("The import batch could not be created. Check your connection and try again."), true);
      }
    }
    batchBusy = false;
    updateBatch();
  }

  seriesIssues.addEventListener("change", (event) => {
    const box = event.target;
    if (box.matches("input[data-pick]")) {
      const ivid = Number(box.value);
      if (box.checked) picked.add(ivid);
      else picked.delete(ivid);
      box.closest(".catalog-series__card").classList.toggle("is-picked", box.checked);
      updateBatch();
      return;
    }
    seriesImport.disabled = !chosenRadio() || Boolean(seriesImport.dataset.busy);
  });
  // Enter on a variant imports it (Space checks it, arrows move between the variants).
  seriesIssues.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || !event.target.matches("input[type=radio]")) return;
    event.preventDefault();
    event.target.checked = true;
    importChosen();
  });
  seriesImport.addEventListener("click", importChosen);
  seriesBatch.addEventListener("click", createBatch);
  catalogLookup.onSavedPage(blockedPage, (lookup) => open(lookup, options));
  seriesDialog.addEventListener("shown.bs.modal", focusInDialog);
  seriesDialog.addEventListener("hidden.bs.modal", () => {
    seriesRequest += 1;
    if (options.returnFocus) options.returnFocus.focus();
  });

  window.ComiSeriesDialog = { open };
})();
