/* Keeps the side menu (Gestión, My comics, Collectables) where it was when one of its links opens
   another page. On wide screens the menu column is sticky and scrolls on its own; on narrow screens
   the menu is a bar that scrolls sideways. Each link loads a new page, which would show the menu
   from its start again, so the offsets are kept in sessionStorage on click and restored on load.
   When nothing was kept (the page was opened from elsewhere), the current link is brought into view. */
(function () {
  "use strict";

  const KEY = "comi:side-nav-scroll";

  function readSaved() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(KEY));
      sessionStorage.removeItem(KEY);
      return saved && typeof saved === "object" ? saved : null;
    } catch (error) {
      return null; // storage disabled or a value that is not ours
    }
  }

  // Read (and cleared) on every page, also those without a side menu that a side link opens (e.g. the
  // review queue), so the offsets of one page are never restored on a later one.
  const saved = readSaved();
  const column = document.querySelector(".md-side-column");
  if (!column) {
    return;
  }
  // The horizontal bar of narrow screens (the top list of the menu).
  const bar = column.querySelector(".md-side-nav > ul");

  // Scrolls `box` just enough to show `item`, without moving the window (unlike scrollIntoView).
  function reveal(box, item) {
    const boxRect = box.getBoundingClientRect();
    const itemRect = item.getBoundingClientRect();
    if (itemRect.bottom > boxRect.bottom) {
      box.scrollTop += itemRect.bottom - boxRect.bottom;
    } else if (itemRect.top < boxRect.top) {
      box.scrollTop -= boxRect.top - itemRect.top;
    }
    if (itemRect.right > boxRect.right) {
      box.scrollLeft += itemRect.right - boxRect.right;
    } else if (itemRect.left < boxRect.left) {
      box.scrollLeft -= boxRect.left - itemRect.left;
    }
  }

  if (saved) {
    column.scrollTop = Number(saved.top) || 0;
    if (bar) {
      bar.scrollLeft = Number(saved.left) || 0;
    }
  } else {
    const current = column.querySelector('.md-side-nav__link[aria-current="page"]');
    if (current) {
      reveal(column, current);
      if (bar) {
        reveal(bar, current);
      }
    }
  }

  column.addEventListener("click", function (event) {
    if (!event.target.closest("a.md-side-nav__link")) {
      return;
    }
    // A click that opens a new tab or window leaves this page where it is: nothing to carry over.
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
      return;
    }
    try {
      sessionStorage.setItem(KEY, JSON.stringify({ top: column.scrollTop, left: bar ? bar.scrollLeft : 0 }));
    } catch (error) {
      // Without storage the next page simply shows the current link (see above).
    }
  });
})();
