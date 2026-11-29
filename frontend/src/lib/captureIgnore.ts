/** An element carrying this attribute stays out of a captured picture (thumbnail, export). */
export const CAPTURE_IGNORE_ATTR = "data-capture-ignore";

export const keepInCapture = (n: Node): boolean =>
  !(n instanceof HTMLElement && n.hasAttribute(CAPTURE_IGNORE_ATTR));
