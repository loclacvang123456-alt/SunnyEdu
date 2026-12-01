const UNDERLINE_RE = /<u>([\s\S]*?)<\/u>/gi;

/**
 * Safely append text containing <u>...</u> tags into a DOM container.
 * Uses only TextNodes and <u> elements (no innerHTML), so it is XSS-safe.
 */
export function appendRichText(container, text) {
  const source = String(text ?? '');
  let lastIndex = 0;
  UNDERLINE_RE.lastIndex = 0;
  let match;
  while ((match = UNDERLINE_RE.exec(source)) !== null) {
    if (match.index > lastIndex) {
      container.append(document.createTextNode(source.slice(lastIndex, match.index)));
    }
    const u = document.createElement('u');
    u.textContent = match[1];
    u.style.textUnderlineOffset = '2px';
    container.append(u);
    lastIndex = UNDERLINE_RE.lastIndex;
  }
  if (lastIndex < source.length) {
    container.append(document.createTextNode(source.slice(lastIndex)));
  }
  return container;
}

export function setRichText(container, text) {
  container.textContent = '';
  return appendRichText(container, text);
}

export function stripRichText(text) {
  return String(text ?? '').replace(/<\/?u>/gi, '');
}
