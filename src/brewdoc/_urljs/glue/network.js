  const sortNames = saved(Array.prototype.sort);
  let headerValues;
  // What the host reads: plain text by name, whatever the page has changed.
  const plainHeaders = headers => {
    const plain = create(null), values = headerValues(headers), names = hostList();
    mapEach(values, (value, name) => { names.push(name); });
    sortNames(names);
    for (let index = 0; index < names.length; index++) plain[asString(names[index])] = asString(mapGet(values, names[index]));
    return plain;
  };
  class Headers {
    #values = new Map();
    static { headerValues = headers => headers.#values; }
    constructor(source) {
      const pairs = source ?? {};
      for (const [name, value] of Symbol.iterator in pairs ? pairs : entries(pairs)) this.append(name, value);
    }
    append(name, value) { this.set(name, this.has(name) ? this.get(name) + ', ' + String(value) : value); }
    delete(name) { this.#values.delete(String(name).toLowerCase()); }
    get(name) { return this.#values.get(String(name).toLowerCase()) ?? null; }
    has(name) { return this.#values.has(String(name).toLowerCase()); }
    set(name, value) { this.#values.set(String(name).toLowerCase(), String(value)); }
    forEach(callback, self) { for (const [name, value] of this) callback.call(self, value, name, this); }
    keys() { return [...this].map(([name]) => name).values(); }
    values() { return [...this].map(([, value]) => value).values(); }
    entries() { return [...this.#values].sort(([one], [two]) => one < two ? -1 : 1).values(); }
    [Symbol.iterator]() { return this.entries(); }
  }

  class AbortSignal extends DOMEventTarget {
    aborted = false;
    reason = undefined;
    onabort = null;
    throwIfAborted() { if (this.aborted) throw this.reason; }
    static abort(reason) { const signal = new AbortSignal(); stop(signal, reason); return signal; }
    static timeout(delay) {
      const signal = new AbortSignal();
      setTimer(() => stop(signal, error('TimeoutError', 'signal timed out')), delay);
      return signal;
    }
    static any(signals) {
      const result = new AbortSignal();
      for (const signal of signals) {
        if (signal.aborted) stop(result, signal.reason);
        else signal.addEventListener('abort', () => stop(result, signal.reason), { once: true });
      }
      return result;
    }
  }
  function stop(signal, reason = error('AbortError', 'request aborted')) {
    if (signal.aborted) return;
    signal.aborted = true;
    signal.reason = reason;
    const event = new pageEvent('abort');
    signal.dispatchEvent(event);
    signal.onabort?.(event);
  }
  class AbortController {
    signal = new AbortSignal();
    abort(reason) { stop(this.signal, reason); }
  }

  class Request {
    constructor(input, options = {}) {
      const from = input instanceof Request ? input : { url: new URL(input, pageDocument.baseURI).href };
      this.url = from.url;
      this.method = upperCase(asString(options.method ?? from.method ?? 'GET'));
      this.headers = new Headers(options.headers ?? from.headers);
      this.signal = options.signal ?? from.signal ?? new AbortSignal();
      this.body = options.body ?? from.body ?? null;
      this.mode = options.mode ?? from.mode ?? 'cors';
      this.credentials = options.credentials ?? from.credentials ?? 'same-origin';
      this.redirect = options.redirect ?? from.redirect ?? 'follow';
    }
    clone() { return new Request(this); }
  }

  class Response {
    constructor(record) {
      this.status = record.status;
      this.ok = this.status >= 200 && this.status < 300;
      this.url = record.url;
      this.redirected = record.redirected;
      this.headers = new Headers(record.headers);
      this.bodyUsed = false;
      this.payload = record.body;
    }
    text() {
      if (this.bodyUsed) return promiseReject(new TypeError('body already consumed'));
      this.bodyUsed = true;
      return promiseResolve(this.payload);
    }
    json() { return promiseThen(this.text(), text => parse(text)); }
    clone() {
      if (this.bodyUsed) throw new TypeError('body already consumed');
      return new Response({ status: this.status, url: this.url, headers: plainHeaders(this.headers),
        body: this.payload, redirected: this.redirected });
    }
  }

  // Only the search page may send a body, so only there is an oversized one a violation; elsewhere it just stays here.
  function overBound(message) {
    if (initialOrigin !== 'https://hn.algolia.com') return false;
    violation = true;
    throw new RangeError(message);
  }

  function searchBodyAllowed(body) {
    for (let index = 0; index < body.length; index++) {
      const code = charCodeAt(body, index);
      if (code >= 0xd800 && code <= 0xdbff) {
        const next = charCodeAt(body, ++index);
        if (!(next >= 0xdc00 && next <= 0xdfff)) return false;
      } else if (code >= 0xdc00 && code <= 0xdfff) return false;
    }
    if (utf8Bytes(body) > 16384) return overBound('search body byte bound');
    let value;
    try { value = parse(body); } catch { return true; }
    const pending = [[value, 0]];
    let count = 0;
    while (pending.length) {
      const [item, depth] = pending.pop();
      if (depth > 4) return overBound('search body depth bound');
      if (isArray(item)) {
        count += item.length;
        if (count > 256) return overBound('search array entry bound');
        for (const child of item) pending.push([child, depth + 1]);
      } else if (item !== null && typeof item === 'object') {
        for (const [, child] of entries(item)) pending.push([child, depth + 1]);
      }
    }
    return true;
  }

  function fetch(input, options = {}, xhr = null, base = requestBase()) {
    if (input instanceof Request) { options = new Request(input, options); input = options.url; }
    const written = asString(input);
    let address = written;
    // The host reads plain addresses itself. Others get the form in which a browser sends them.
    if (matches(/[^!-~]|[\\@]/, written)) try {
      const url = anchorURL(written, base.route_url ?? anchorURL(base.base_href, originalURL).href);
      if (url.username || url.password) return promiseReject(new NativeTypeError('address with a password'));
      address = url.href;
    } catch { /* The host refuses it and says so. */ }
    const id = nextId++;
    return new NativePromise((resolve, reject) => {
      if (options.signal?.aborted) { reject(options.signal.reason); return; }
      const hidden = options.mode === 'no-cors';
      // No script may read such an answer from another site, so no text depends on it and nothing is sent.
      if (hidden && foreignOrigin(input)) {
        resolve(new Response({ status: 0, url: '', headers: {}, body: '', redirected: false })); return;
      }
      const { body } = options;
      const request = { __proto__: null, id, ...base, url: address, method: upperCase(asString(options.method || 'GET')),
        headers: plainHeaders(new Headers(options.headers)), mode: hidden ? 'same-origin' : asString(options.mode || 'cors'),
        credentials: asString(options.credentials || 'same-origin'), redirect: asString(options.redirect || 'follow') };
      request.body_present = body !== undefined && body !== null;
      if (request.method === 'POST') {
        if (xhr === null || !request.body_present || typeof body !== 'string' || !searchBodyAllowed(body)) {
          note('request_method', 'POST', here());
          errors.push({ category: 'request_options_unsupported' });
          reject(error('TypeError', 'request_options_unsupported')); return;
        }
        request.body = body;
        request.xhr = true;
        request.with_credentials = xhr.with_credentials;
        request.headers_conflict = xhr.headers_conflict;
      }
      pending.set(id, { resolve, reject, found: here() });
      options.signal?.addEventListener('abort', () => {
        const state = pending.get(id);
        if (!state) return;
        pending.delete(id);
        state.reject(options.signal.reason);
      }, { once: true });
      requests.push(request);
    });
  }
