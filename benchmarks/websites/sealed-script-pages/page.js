// Runs in the page: visible lines in document order through open shadow roots, links, marks of frameworks.
(cfg) => {
  const consent = new RegExp(cfg.consent, 'i'), lines = [], links = [];
  let text = '', skip = false, shadow = false, react = false, vue = false, svelte = false;
  const flush = () => { const t = text.replace(/\s+/g, ' ').trim(); if (t) lines.push({t, skip}); text = ''; };
  const walk = (node, out) => {
    if (node.nodeType === 3) { if (node.data.trim()) { if (!text.trim()) skip = out; text += node.data; } else text += ' '; return; }
    if (node.nodeType !== 1) return;
    const tag = node.localName;
    if (['script', 'style', 'noscript', 'template', 'svg', 'iframe', 'object', 'select', 'textarea'].includes(tag)) return;
    if (!react && Object.keys(node).some(k => k.startsWith('__reactFiber$') || k.startsWith('__reactContainer$'))) react = true;
    if (!vue && (node.__vue_app__ || node.__vue__ || [...node.attributes].some(a => a.name.startsWith('data-v-')))) vue = true;
    if (!svelte && [...node.classList].some(c => c.startsWith('svelte-'))) svelte = true;
    if (tag === 'a' && node.href) links.push(String(node.href));
    const css = getComputedStyle(node);
    if (css.display === 'none') return;
    const hidden = css.visibility !== 'visible' || Number(css.opacity) === 0;
    const own = out || node.matches(cfg.areas) || consent.test(node.id + ' ' + (node.getAttribute('class') || ''));
    const block = tag === 'br' || !(css.display.startsWith('inline') || css.display === 'contents');
    if (block) flush();
    if (node.shadowRoot) shadow = true;
    const kids = node.shadowRoot ? node.shadowRoot.childNodes
      : tag === 'slot' && node.assignedNodes().length ? node.assignedNodes() : node.childNodes;
    for (const kid of kids) if (!(hidden && kid.nodeType === 3)) walk(kid, own);
    if (block) flush();
  };
  if (document.body) walk(document.body, false);
  flush();
  const cls = document.querySelector('[ng-version]') ? 'angular' : react ? 'react' : vue ? 'vue' : svelte ? 'svelte' : shadow ? 'web-components' : 'other';
  const password = [...document.querySelectorAll('input[type=password]')].some(e => e.getClientRects().length);
  return {lines, links, cls, password, title: document.title, lang: document.documentElement.lang,
    description: document.querySelector('meta[name=description],meta[property="og:description"]')?.content || ''};
}
