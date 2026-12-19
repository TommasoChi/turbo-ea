const FOCUSABLE = 'input:not([type="hidden"]), textarea, [role="combobox"], button, [tabindex]';
const LAST_SEGMENT = /(\.[^.[\]]+|\[\d+\])$/;

function anchorOf(path: string): HTMLElement | null {
  // Compared as text: a path is server data and never goes into a selector.
  for (const el of document.querySelectorAll<HTMLElement>("[data-problem-path]")) {
    if (el.getAttribute("data-problem-path") === path) return el;
  }
  return null;
}

/**
 * Scroll to the field a problem's path names and focus it. A path with no field of its own
 * (`conditions.members[0].value` of a row the page words as one) falls back to the closest part around it,
 * and a path nothing answers to lands on the page heading.
 */
export function focusField(path: string) {
  for (let at = path; at; ) {
    const el = anchorOf(at);
    if (el) {
      const target = el.matches(FOCUSABLE) ? el : (el.querySelector<HTMLElement>(FOCUSABLE) ?? el);
      target.scrollIntoView?.({ block: "center" });
      target.focus();
      return;
    }
    const parent = at.replace(LAST_SEGMENT, "");
    at = parent === at ? "" : parent;
  }
  document.querySelector<HTMLElement>("[data-problem-fallback]")?.focus();
}
