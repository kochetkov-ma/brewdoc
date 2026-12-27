  globalThis.__smallBase = readBase;
  globalThis.__smallBoundBase = () => baseValue;
  globalThis.__smallPolicy = () => {
    for (const node of queryAll('meta[http-equiv]'))
      if (node.getAttribute('http-equiv').toLowerCase() === 'content-security-policy') return 1;
    return 0;
  };
  globalThis.__smallSetBase = url => { baseURL = url; };
  globalThis.__smallRoute = () => route.href;
  globalThis.__smallPending = () => pending.size;
  globalThis.__smallViolation = () => violation ? 'hard' : pageLimit;
  // This runs on every pump pass, and following the links costs a third of a selector search.
  const newElements = (name, wanted) => {
    const found = [];
    for (let node = pageDocument[NEXT]; node; node = node[NEXT]) {
      if (node.nodeType !== 1 || lowerCase(node.localName) !== name || seenElements.has(node) || !wanted(node)) continue;
      seenElements.add(node);
      found.push(node);
    }
    return found;
  };
  const report = (node, type) => {
    try { node.dispatchEvent(new pageEvent(type)); } catch (reason) { fail(reason); }
  };
  // Code that inserts a style or a preload waits for its event. BrewDoc never requests one, so call each one loaded.
  globalThis.__smallStyles = () => {
    const links = newElements('link', node => rawAttribute(node, 'href') &&
      executePattern(/(?:^|\s)(?:stylesheet|preload|modulepreload)(?:\s|$)/i, rawAttribute(node, 'rel') || ''));
    for (const node of links) report(node, 'load');
    return links.length;
  };
  globalThis.__smallScripts = () => {
    const found = [];
    for (const node of newElements('script', () => true)) {
      const index = scriptNodes.push(node) - 1;
      found.push({index, type: node.type || '', src: node.getAttribute('src'), nomodule: node.hasAttribute('nomodule'),
        text: node.textContent, async: node.hasAttribute('async'), defer: node.hasAttribute('defer')});
    }
    return controlJSON(found);
  };
  globalThis.__smallScriptDone = (index, success) => {
    if (scriptNodes[index]) report(scriptNodes[index], success ? 'load' : 'error');
  };
  globalThis.__smallRequests = () => {
    const active = requests.splice(0).filter(request => pending.has(request.id));
    return controlJSON(active);
  };
  globalThis.__smallComplete = serialized => {
    const record = parse(serialized);
    const state = pending.get(record.id);
    pending.delete(record.id);
    if (!state) return;
    if (record.error) state.reject(error(record.name || 'TypeError', record.error));
    else state.resolve(new Response(record));
  };
  function hiddenByStyle(style) {
    if (!style) return false;
    // Match htmltext._display_state without allocating an array of all inline declarations.
    const declaration = /(?:^|;)\s*(display|visibility)\s*:\s*([a-z-]+)\s*(!\s*important\s*)?(?=;|$)/gi;
    const effective = create(null);
    let match;
    while ((match = executePattern(declaration, style))) {
      const name = match[1].toLowerCase();
      const value = match[2].toLowerCase();
      if (!match[3] && effective[name]?.important) continue;
      const supported = name === 'display'
        ? /^(none|block|inline|inline-block|flex|grid|table|table-row|table-cell|list-item)$/
        : /^(hidden|visible|collapse)$/;
      if (executePattern(supported, value))
        effective[name] = { important: !!match[3], hidden: value === 'none' || value === 'hidden' || value === 'collapse' };
    }
    return effective.display?.hidden || effective.visibility?.hidden;
  }
  function concealed(node) {
    for (let parent = node; parent; parent = parent.parentElement)
      if (parent.hasAttribute('hidden') || hiddenByStyle(parent.getAttribute('style'))) return true;
    return false;
  }
  function needsContent(selector) {
    const { node, label } = contentTargets.get(selector);
    if (node !== queryOne(selector) || node.firstElementChild) return false;
    const text = node.textContent.trim();
    if (text && text !== label && !/^loading\s*(?:…|\.{3})$/i.test(text)) return false;
    for (let parent = node; parent; parent = parent.parentElement)
      if (parent.getAttribute('aria-hidden')?.trim().toLowerCase() === 'true') return false;
    return !concealed(node);
  }
  // The main area shows only headings, buttons and a loading label, or an empty block that waits to be filled.
  globalThis.__smallWaiting = () => {
    const areas = queryAll('main,article');
    const area = areas.length === 1 ? areas[0] : pageDocument.body;
    const around = area === pageDocument.body ? /^(?:aside|footer|header|nav)$/ : /^nav$/;
    let waiting = false;
    for (let node = area?.[NEXT]; node && node !== area[END]; node = node[NEXT]) {
      if (node.nodeType === 1) {
        const name = lowerCase(node.localName);
        if (/^(?:button|h[1-6]|noscript|script|style|template)$/.test(name) || around.test(name) ||
            rawAttribute(node, 'hidden') !== null || hiddenByStyle(rawAttribute(node, 'style'))) node = node[END];
        else if (/^(?:article|div|dl|ol|p|section|table|tbody|ul)$|-/.test(name) && !childrenOf(node).length &&
          (rawAttribute(node, 'id') || rawAttribute(node, 'class'))) waiting = true;
      } else if (node.nodeType === 3 && trimText(node[VALUE])) {
        if (!/^(?:loading|please wait)(?:[^.\u2026]{0,40}(?:\u2026|\.{3}))?$/i.test(trimText(node[VALUE]))) return 0;
        waiting = true;
      }
    }
    return +(waiting && !concealed(area));
  };
  // Characters that the page shows now, without menus, footers and side notes. Reading `body` would add a missing head.
  globalThis.__smallShown = () => {
    let size = 0;
    for (let node = pageDocument[NEXT]; node && node !== pageDocument[END]; node = node[NEXT]) {
      if (node.nodeType === 3) size += trimText(node[VALUE]).length;
      else if (node.nodeType === 1 && (rawAttribute(node, 'hidden') !== null || hiddenByStyle(rawAttribute(node, 'style')) ||
        executePattern(/^(?:aside|footer|head|nav|noscript|script|style|template)$/, lowerCase(node.localName)))) node = node[END];
    }
    return size;
  };
  globalThis.__smallTimers = checkContent => {
    const waiting = create(null);
    return controlJSON([...timers].map(([id, { due, repeat, frame, targets }]) => ({
      id, due, repeat, frame, content: !!checkContent && targets.some(key => waiting[key] ??= needsContent(key))
    })));
  };
  globalThis.__smallRunTimer = id => {
    const timer = timers.get(id);
    if (!timer) return;
    if (timer.repeat) timer.due = clock + Math.max(1, timer.delay);
    else timers.delete(id);
    // One pump pass is one frame: its frames share the earliest request time, keeping output deterministic.
    const args = timer.frame ? [frameTime ??= timer.args[0]] : timer.args;
    try { timer.callback(...args); } catch (reason) { fail(reason); }
  };
  globalThis.__smallTask = () => { looks = 0; };
  globalThis.__smallClock = microseconds => { frameTime = undefined; return clock += microseconds / 1000; };
  globalThis.__smallErrors = () => {
    const descriptor = ownDescriptor(hostGlobal, 'Promise');
    if (!descriptor || descriptor.get !== promiseGetter || descriptor.set !== promiseSetter ||
        descriptor.configurable !== true || descriptor.enumerable !== false || currentPromise !== pagePromise)
      markPromiseUnknown();
    return controlJSON(errors);
  };
  // Put every open shadow tree in place of its host's children, with those children in its slots, as a browser
  // shows them. Only links change, so no page callback runs; the snapshot guard checks the result.
  const childrenOf = node => {
    const nodes = [];
    for (let next = node[NEXT]; next !== node[END]; next = getEnd(next)[NEXT])
      if (next.nodeType !== 2) nodes.push(next);
    return nodes;
  };
  const place = (parent, nodes) => {
    let last = parent;
    while (last[NEXT].nodeType === 2) last = last[NEXT];
    for (const node of nodes) { knownAdjacent(last, node); last = getEnd(node); }
    knownAdjacent(last, parent[END]);
  };
  function showShadow(host) {
    const { mode, shadowRoot } = shadowRootOf(shadowRoots, host) ?? {};
    if (mode !== 'open') return;
    const light = childrenOf(host).filter(node => node.nodeType === 1 || node.nodeType === 3);
    const slots = [];
    let text = '';
    for (let node = shadowRoot[NEXT]; node !== shadowRoot[END]; node = node[NEXT]) {
      const name = node.nodeType === 1 && node.localName;
      // Styles of a shadow tree apply only there, so they must not reach the page.
      if (name === 'style' || name === 'link') {
        knownAdjacent(node[PREV], getEnd(node)[NEXT]);
        node = getEnd(node);
      } else if (name === 'slot') slots.push(node);
      else if (node.nodeType === 3) text += node[VALUE];
      // A nested component shows its own root, and an image shows its text.
      else if (name && shadowRootOf(shadowRoots, node)?.mode === 'open') text += 'x';
      else if (name === 'img') text += rawAttribute(node, 'alt') || '';
    }
    if (!slots.length && !trimText(text)) return;
    place(host, childrenOf(shadowRoot));
    const filled = new Set();
    for (const slot of slots) {
      const name = rawAttribute(slot, 'name') || '';
      const own = light.filter(node => (node.nodeType === 1 && rawAttribute(node, 'slot') || '') === name);
      if (!filled.has(name) && own.length) place(slot, own);
      filled.add(name);
    }
  }
  globalThis.__smallShadow = () => {
    // Follow the links while they change, because a shadow tree can hold further hosts.
    for (let node = pageDocument[NEXT]; node !== pageDocument[END]; node = node[NEXT])
      if (node.nodeType === 1) {
        showShadow(node);
        if (node.localName === 'meta') followRefresh(node);
      }
  };
  globalThis.__smallRawRoot = () => { rawCursor = pageDocument; return rawCursor; };
  globalThis.__smallRawCurrent = () => rawCursor;
  globalThis.__smallRawAdvance = next => { rawCursor = next; };
  globalThis.__smallRawKey = index => rawKeys[index];
  globalThis.__smallRawDependency = index => rawDependencies[index];
  globalThis.__smallSnapshot = () => {
    if (parseState !== 'bound') failParsing(new Error('initial parser view is not bound'));
    return snapshot();
  };
  globalThis.__smallStartScript = (index, aliases) => {
    currentScript = scriptNodes[index];
    scriptTargets = aliases ? parse(aliases) : null;
    if (scriptTargets) {
      for (const [source, selector] of entries(scriptTargets))
        if (contentTargets.get(selector)?.node !== queryOne(selector)) delete scriptTargets[source];
    }
  };
  globalThis.__smallEndScript = () => {
    if (writeBuffer) currentScript.insertAdjacentHTML('afterend', writeBuffer);
    writeBuffer = ''; currentScript = null; scriptTargets = null;
  };
  globalThis.__smallAbortScript = () => { writeBuffer = ''; currentScript = null; scriptTargets = null; };
  const readyState = state => {
    pageDocument.readyState = state;
    try { pageDocument.dispatchEvent(new pageEvent('readystatechange')); }
    catch (reason) { fail(reason); }
  };
  globalThis.__smallReady = () => {
    readyState('interactive');
    try { pageDocument.dispatchEvent(new pageEvent('DOMContentLoaded', { bubbles: true })); }
    catch (reason) { fail(reason); }
  };
  globalThis.__smallLoaded = () => {
    readyState('complete');
    try { dispatchWindow(new pageEvent('load')); } catch (reason) { fail(reason); }
  };
