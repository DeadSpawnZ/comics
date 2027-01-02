// Filter fields with suggestions: <input list="..." data-submit-on-suggestion> submits its form when a
// suggestion of the datalist is picked. Typed text still needs Enter, even if it equals a suggestion.
(function () {
  "use strict";

  // Browsers report a picked suggestion as a replacement, or as an input event without a type.
  const isPick = (event) => !event.inputType || event.inputType === "insertReplacementText";

  document.querySelectorAll("input[list][data-submit-on-suggestion]").forEach((input) => {
    input.addEventListener("input", (event) => {
      if (isPick(event) && [...input.list.options].some((option) => option.value === input.value)) input.form.requestSubmit();
    });
  });
})();
