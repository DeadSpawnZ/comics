// Gestión piece forms (comics and collectables): the participants are private to each user, so the
// participant list is reloaded when the collector changes. The select is a combobox (combobox.js),
// which picks up the new options by itself.
(function () {
  "use strict";

  const url = document.currentScript.dataset.participantsUrl;
  const collector = document.getElementById("id_collector");
  const participant = document.getElementById("id_participant");
  const failure = document.createElement("div"); // the combobox never shows the text of an empty option
  failure.className = "invalid-feedback d-block";
  failure.setAttribute("role", "alert");
  participant.parentElement.append(failure);

  let latestRequest = 0; // increases with each change, to drop stale responses

  async function loadParticipants() {
    const request = ++latestRequest;
    let participants = [];
    let error = "";
    if (collector.value) {
      try {
        const response = await fetch(`${url}?${new URLSearchParams({ collector: collector.value })}`, {
          headers: { Accept: "application/json" },
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        participants = (await response.json()).results;
      } catch {
        error = gettext("The participants could not be loaded");
      }
    }
    if (request !== latestRequest) return; // the collector changed again meanwhile
    const selected = participant.value;
    participant.replaceChildren(
      new Option("---------", ""),
      ...participants.map((item) => new Option(item.label, item.id, false, String(item.id) === selected))
    );
    failure.textContent = error;
  }

  collector.addEventListener("change", loadParticipants);
})();
