  const urlParts = new WeakMap();
  const urlQueries = new WeakMap();
  const queryOwners = new WeakMap();
  const formEncode = text => encodeURL(text).replace(/%20/g, '+')
    .replace(/[!'()~]/g, letter => '%' + letter.charCodeAt(0).toString(16).toUpperCase());
  const formDecode = text => { try { return decodeURIComponent(text.replace(/\+/g, ' ')); } catch { return text; } };
  class URLSearchParams {
    #list = [];
    constructor(init = '') {
      if (init && typeof init === 'object')
        for (const [key, value] of Symbol.iterator in init ? init : entries(init)) this.#list.push([String(key), String(value)]);
      else for (const pair of String(init).replace(/^\?/, '').split('&')) {
        const at = pair.indexOf('=');
        if (pair) this.#list.push(at < 0 ? [formDecode(pair), ''] : [formDecode(pair.slice(0, at)), formDecode(pair.slice(at + 1))]);
      }
    }
    #changed() { queryOwners.get(this)?.(this.toString()); }
    get(name) { return this.#list.find(([key]) => key === String(name))?.[1] ?? null; }
    getAll(name) { return this.#list.filter(([key]) => key === String(name)).map(([, value]) => value); }
    has(name, value) { return this.#list.some(pair => this.#matches(pair, name, value)); }
    #matches([key, own], name, value) { return key === String(name) && (value === undefined || own === String(value)); }
    append(name, value) { this.#list.push([String(name), String(value)]); this.#changed(); }
    delete(name, value) { this.#list = this.#list.filter(pair => !this.#matches(pair, name, value)); this.#changed(); }
    set(name, value) {
      const index = this.#list.findIndex(([key]) => key === String(name));
      this.#list = this.#list.filter(([key]) => key !== String(name));
      this.#list.splice(index < 0 ? this.#list.length : index, 0, [String(name), String(value)]);
      this.#changed();
    }
    sort() { this.#list.sort(([one], [two]) => one < two ? -1 : +(one > two)); this.#changed(); }
    get size() { return this.#list.length; }
    forEach(callback, self) { for (const [key, value] of this.#list) callback.call(self, value, key, this); }
    keys() { return this.#list.map(([key]) => key).values(); }
    values() { return this.#list.map(([, value]) => value).values(); }
    entries() { return this.#list.map(([key, value]) => [key, value]).values(); }
    [Symbol.iterator]() { return this.entries(); }
    toString() { return this.#list.map(([key, value]) => formEncode(key) + '=' + formEncode(value)).join('&'); }
  }
  // Frameworks mark their own addresses with other schemes. These are plain data; the host refuses to request them.
  const foreignURL = text => {
    const found = executePattern(/^([a-z][a-z0-9+.-]*:)(\/\/[^/?#]*)?([^?#]*)(\?[^#]*)?(#.*)?$/is, trimText(text));
    if (!found || matches(/^https?:$/i, found[1])) return null;
    const protocol = lowerCase(found[1]), authority = found[2] ?? '', host = sliceText(authority, 2);
    const pathname = found[3], search = found[4] ?? '', hash = found[5] ?? '';
    const named = executePattern(/^(.*?)(?::(\d*))?$/s, host);
    return { __proto__: null, protocol, authority, host, hostname: named[1], port: named[2] ?? '',
      pathname, search, hash, href: protocol + authority + pathname + search + hash };
  };
  class URL {
    constructor(url, base) {
      const foreign = foreignURL(String(url));
      if (!foreign && base === undefined && !/^https?:\/\//i.test(String(url)))
        throw new TypeError('URL without base must be absolute');
      urlParts.set(this, foreign ?? anchorURL(url, base === undefined ? undefined : new URL(base).href));
    }
    get origin() { return urlParts.get(this).authority === undefined ? this.protocol + '//' + this.host : 'null'; }
    get searchParams() {
      if (!urlQueries.has(this)) {
        const query = new URLSearchParams(this.search);
        queryOwners.set(query, text => { this.search = text; urlQueries.set(this, query); });
        urlQueries.set(this, query);
      }
      return urlQueries.get(this);
    }
    toString() { return this.href; }
    toJSON() { return this.href; }
  }
  // Only href, pathname, search and hash are writable; other components stay read-only.
  for (const name of ['href', 'protocol', 'host', 'hostname', 'port', 'pathname', 'search', 'hash']) {
    const prefix = { pathname: '/', search: '?', hash: '#' }[name];
    defineProperty(URL.prototype, name, {
      configurable: true, enumerable: true, get() { return urlParts.get(this)[name]; },
      set: name === 'href' || prefix ? function (value) {
        const parts = { ...urlParts.get(this), [name]: String(value) };
        if (prefix && parts[name] && !parts[name].startsWith(prefix)) parts[name] = prefix + parts[name];
        const text = name === 'href' ? parts.href
          : parts.protocol + (parts.authority ?? '//' + parts.host) + parts.pathname + parts.search + parts.hash;
        urlParts.set(this, foreignURL(text) ?? anchorURL(text));
        urlQueries.delete(this);
      } : undefined
    });
  }
