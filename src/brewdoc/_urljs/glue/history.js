  const rawAttribute = Function.call.bind(Element$1.prototype.getAttribute);
  const shadowRootOf = Function.call.bind(WeakMap.prototype.get);
  const trimText = Function.call.bind(String.prototype.trim);
  const lowerCase = Function.call.bind(String.prototype.toLowerCase);
  function readBase() {
    if (!hasBase) return '';
    const node = queryOne('base[href]');
    const raw = node && rawAttribute(node, 'href') || '';
    if (node !== baseElement || raw !== baseValue) {
      // The snapshot resolves a nonempty href against the HTTP URL. Never guess a later relative base.
      if (raw && route.href !== originalURL && !/^(?:\/|https?:\/\/)/i.test(raw)) {
        violation = true;
        throw new NativeTypeError('ambiguous relative document base');
      }
      baseURL = raw ? anchorURL(raw, originalURL).href : '';
      baseElement = node;
      baseValue = raw;
    }
    return raw;
  }
  function foreignOrigin(value) {
    try {
      const { protocol, host } = anchorURL(value, pageDocument.baseURI);
      return protocol + '//' + host !== initialOrigin;
    } catch { return false; }
  }
  function requestBase() {
    const raw = readBase();
    return baseURL ? { base_href: raw } : { route_url: route.href };
  }
  function installHistory(initial) {
    route = initial;
    originalURL = initial.href;
    initialOrigin = initial.origin;
    baseElement = queryOne('base[href]');
    baseValue = baseElement && rawAttribute(baseElement, 'href') || '';
    let length = 1, state = null;
    // A page that leaves for another document keeps running here, because redirects by script are not followed.
    let left = false;
    const leave = target => {
      const text = asString(target);
      if (foreignURL(text)) return;
      let next;
      try { next = anchorURL(text, pageDocument.baseURI); } catch { /* A damaged address leaves the page too. */ }
      if (next?.hash && ['protocol', 'host', 'pathname', 'search'].every(part => next[part] === route[part]))
        location.hash = next.hash;
      else if (!left) {
        left = true;
        errors.push({ category: 'page_redirect_not_followed' });
      }
    };
    const location = {
      assign: leave,
      replace: leave,
      reload() { leave(route.href.split('#', 1)[0]); },
      origin: initial.origin,
      toString() { return route.href; },
      get hash() { return route.hash === '#' ? '' : route.hash; },
      set hash(value) {
        const raw = asString(value).replace(/[^\x21-\x7e]|["<>`]/gu, encodeURL);
        const next = raw && !raw.startsWith('#') ? '#' + raw : raw;
        if (next === route.hash) return;
        const oldURL = route.href, newURL = oldURL.split('#', 1)[0] + next;
        if (utf8Bytes(newURL) > 8192 || /%(?![0-9a-f]{2})/i.test(next)) throw new NativeTypeError('invalid hash');
        setTimer(() => {
          const event = new pageEvent('hashchange');
          event.oldURL = oldURL;
          event.newURL = newURL;
          dispatchWindow(event);
        });
        route = { ...route, href: newURL, hash: next };
      }
    };
    defineProperty(location, 'href', { enumerable: true, get: () => route.href, set: leave });
    for (const key of ['protocol', 'hostname', 'host', 'port', 'pathname', 'search'])
      defineProperty(location, key, { enumerable: true, get: () => route[key], set() { location.reload(); } });
    Object.freeze(location);
    for (const owner of [hostGlobal, pageDocument]) defineProperty(owner, 'location', { get: () => location, set: leave });
    // A click by script opens a link as a reader's click does, unless the page handles it or the link opens elsewhere.
    HTMLElement.prototype.click = function () {
      const event = new pageEvent('click', { bubbles: true, cancelable: true });
      event.button = 0;
      const link = this.closest('a[href]');
      if (this.dispatchEvent(event) && link && rawAttribute(link, 'download') === null &&
          /^(?:_self|_parent|_top)?$/i.test(rawAttribute(link, 'target') ?? '')) leave(rawAttribute(link, 'href'));
    };
    const knownRefresh = new Set(queryAll('meta[http-equiv]').map(meta => rawAttribute(meta, 'content')));
    followRefresh = meta => {
      const content = rawAttribute(meta, 'content');
      if (lowerCase(rawAttribute(meta, 'http-equiv') ?? '') !== 'refresh' || knownRefresh.has(content)) return;
      const target = /^\s*0*[0-5](?:\.[\d.]*)?(?:\s*[;,]\s*|\s+)(?:url\s*=\s*)?["']?([^"']+)/i.exec(content ?? '')?.[1];
      if (target) leave(target);
    };
    defineProperty(pageDocument, 'URL', { get: () => route.href });
    defineProperty(pageDocument, 'baseURI', { get() { readBase(); return baseURL || route.href; } });
    function change(data, url, push) {
      const saved = copyState(data);
      const next = url == null || url === '' ? route : anchorURL(url, pageDocument.baseURI);
      if (next.protocol + '//' + next.host !== initial.origin || utf8Bytes(next.href) > 8192 || /\s/.test(next.href))
        throw error('SecurityError', 'invalid history URL');
      route = next;
      state = saved;
      if (push) length++;
    }
    // Routers wrap these methods. The route itself stays in this closure, so a page changes only its own object.
    defineProperty(hostGlobal, 'history', { value: {
      scrollRestoration: 'auto',
      get length() { return length; },
      get state() { return state; },
      pushState(data, unused, url) { change(data, url, true); },
      replaceState(data, unused, url) { change(data, url, false); }
    } });
  }
