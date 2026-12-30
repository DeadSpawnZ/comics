// Shared widget to pick issues: an ordered issue list (publishing -> issue -> preview -> add,
// reorder, remove). Used by the edition and reading arc forms. Publishing selects are searchable via
// combobox.js. An issue is what the server sends (comics.views.utils.issue_payloads):
// {id, label, cover, date}, where cover (an image URL) and date (already formatted) may be missing.
window.ComiIssuePicker = (function () {
  "use strict";

  async function fetchIssues(issuesUrl, publishingId) {
    const response = await fetch(`${issuesUrl}?publishing=${encodeURIComponent(publishingId)}`, {
      headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error(`Issue list request failed (${response.status})`);
    return (await response.json()).results;
  }

  function iconButton(icon, label, onClick, disabled) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "md-icon-btn";
    button.disabled = disabled;
    if (disabled) button.classList.add("is-disabled");
    button.setAttribute("aria-label", label);
    button.title = label;
    button.innerHTML = `<span class="material-symbols-outlined" aria-hidden="true">${icon}</span>`;
    button.addEventListener("click", onClick);
    return button;
  }

  const optionalText = (value) => (typeof value === "string" ? value : "");
  const toItem = ({ id, label, cover, date }) => ({
    id: Number(id),
    label,
    cover: optionalText(cover),
    date: optionalText(date),
  });

  function textSpan(className, text) {
    const span = document.createElement("span");
    span.className = className;
    span.textContent = text;
    return span;
  }

  // Cover (or a generic icon), title and date of an issue. Its values may come from a stored draft,
  // so they are only ever set as DOM properties.
  function issueEntry(item) {
    const thumb = document.createElement("span");
    thumb.className = "issue-entry__thumb";
    if (item.cover) {
      const img = document.createElement("img");
      img.loading = "lazy";
      img.alt = "";
      img.src = item.cover;
      thumb.append(img);
    } else {
      const icon = textSpan("material-symbols-outlined", "image");
      icon.setAttribute("aria-hidden", "true");
      thumb.append(icon);
    }
    const text = document.createElement("span");
    text.className = "issue-entry__text";
    text.append(textSpan("issue-entry__title", item.label));
    if (item.date) text.append(textSpan("issue-entry__date", item.date));
    const entry = document.createElement("span");
    entry.className = "issue-entry";
    entry.append(thumb, text);
    return entry;
  }

  // Ordered list of issues kept in sync with a hidden input (JSON array of ids). `preview` is the
  // element that shows the issue chosen in the select before it is added.
  // Returns {items(), setItems(items)} to read or replace the list.
  function orderedIssueList({ issuesUrl, publishingSelect, issueSelect, addButton, preview, list, empty, hidden, initial }) {
    let items = initial.map(toItem);
    let offered = new Map(); // id -> issue of the chosen publishing
    let lastRequest = 0;

    function renderAddState() {
      const id = Number(issueSelect.value);
      addButton.disabled = !id || items.some((item) => item.id === id);
    }

    // To call whenever the issue chosen in the select may have changed.
    function renderChoice() {
      const issue = offered.get(Number(issueSelect.value));
      preview.replaceChildren(...(issue ? [issueEntry(issue)] : []));
      preview.hidden = !issue;
      renderAddState();
    }

    // After an edit by the user. Setting a hidden input fires no event of its own, and the form has
    // to know it changed (form_draft.js saves on "change").
    function commit() {
      render();
      hidden.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function move(index, delta) {
      const [item] = items.splice(index, 1);
      items.splice(index + delta, 0, item);
      commit();
    }

    function render() {
      list.replaceChildren();
      items.forEach((item, index) => {
        const li = document.createElement("li");
        li.className = "collected-list__item";
        const actions = document.createElement("span");
        actions.className = "collected-list__actions";
        actions.append(
          iconButton("arrow_upward", interpolate(gettext("Move %(name)s up"), { name: item.label }, true), () => move(index, -1), index === 0),
          iconButton("arrow_downward", interpolate(gettext("Move %(name)s down"), { name: item.label }, true), () => move(index, 1), index === items.length - 1),
          iconButton("close", interpolate(gettext("Remove %(name)s"), { name: item.label }, true), () => {
            items.splice(index, 1);
            commit();
          }, false)
        );
        li.append(textSpan("collected-list__order", index + 1), issueEntry(item), actions);
        list.append(li);
      });
      empty.hidden = items.length > 0;
      hidden.value = JSON.stringify(items.map((item) => item.id));
      renderAddState();
    }

    publishingSelect.addEventListener("change", async () => {
      const request = ++lastRequest;
      offered = new Map();
      issueSelect.replaceChildren(new Option(publishingSelect.value ? gettext("Loading…") : gettext("Choose a publishing first"), ""));
      issueSelect.disabled = true;
      renderChoice();
      if (!publishingSelect.value) return;
      let issues = null;
      try {
        issues = await fetchIssues(issuesUrl, publishingSelect.value);
      } catch (error) {
        console.error(error);
      }
      if (request !== lastRequest) return; // the publishing changed again while loading
      if (!issues) {
        issueSelect.replaceChildren(new Option(gettext("The issues could not be loaded"), ""));
        return;
      }
      offered = new Map(issues.map((issue) => [issue.id, toItem(issue)]));
      issueSelect.replaceChildren(
        new Option(issues.length ? gettext("Choose an issue…") : gettext("This publishing has no issues"), ""),
        ...issues.map((issue) => new Option(issue.label, issue.id))
      );
      issueSelect.disabled = issues.length === 0;
      renderChoice();
    });
    issueSelect.addEventListener("change", renderChoice);
    addButton.addEventListener("click", () => {
      const issue = offered.get(Number(issueSelect.value));
      if (!issue) return;
      items.push(issue);
      commit();
    });

    render();
    return {
      items: () => items.map((item) => ({ ...item })),
      setItems(next) {
        items = next
          .filter((item) => item && Number.isInteger(Number(item.id)) && typeof item.label === "string")
          .map(toItem);
        render();
      },
    };
  }

  return { fetchIssues, orderedIssueList };
})();
