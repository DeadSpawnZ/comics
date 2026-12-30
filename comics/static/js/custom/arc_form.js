(function () {
  "use strict";

  const data = JSON.parse(document.getElementById("arc-form-data").textContent);

  window.ComiIssuePicker.orderedIssueList({
    issuesUrl: data.issuesUrl,
    publishingSelect: document.getElementById("arc-publishing"),
    issueSelect: document.getElementById("arc-issue"),
    addButton: document.getElementById("arc-add"),
    preview: document.getElementById("arc-preview"),
    list: document.getElementById("arc-list"),
    empty: document.getElementById("arc-empty"),
    hidden: document.getElementById("arc-input"),
    initial: data.issues,
  });
})();
