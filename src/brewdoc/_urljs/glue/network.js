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
      setTimer(() => stop(signal, new DOMException('signal timed out', 'TimeoutError')), delay);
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
  function stop(signal, reason = new DOMException('request aborted', 'AbortError')) {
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
    #signal;
    // Libraries look for it on the prototype before they pass a signal on.
    get signal() { return this.#signal; }
    constructor(input, options) {
      options ??= {};
      const from = input instanceof Request ? input : { url: new URL(input, pageDocument.baseURI).href };
      this.url = from.url;
      this.method = upperCase(asString(options.method ?? from.method ?? 'GET'));
      this.headers = new Headers(options.headers ?? from.headers);
      this.#signal = options.signal ?? from.signal ?? new AbortSignal();
      this.body = options.body ?? from.body ?? null;
      if ((options.body ?? null) !== null && !(options.body instanceof ReadableStream) && !this.headers.has('content-type')) {
        const kind = readBody(options.body)[1];
        if (kind) this.headers.set('content-type', kind);
      }
      this.mode = options.mode ?? from.mode ?? 'cors';
      this.credentials = options.credentials ?? from.credentials ?? 'same-origin';
      this.redirect = options.redirect ?? from.redirect ?? 'follow';
    }
    // Frameworks rebuild a request from its bytes before they send it.
    #read(kind) {
      const form = this.body instanceof FormData, letters = form ? readBody(this.body)[0] : '';
      if (letters === null) {  // Such a form is never sent, and an empty one in its place would be.
        note('request_method', '', here());
        errors.push({ category: 'request_options_unsupported' });
        return promiseReject(error('TypeError', 'request_options_unsupported'));
      }
      return new Response(form ? bytesFromBase64(letterBase64(letters)) : this.body, { headers: this.headers })[kind]();
    }
    text() { return this.#read('text'); }
    json() { return this.#read('json'); }
    arrayBuffer() { return this.#read('arrayBuffer'); }
    blob() { return this.#read('blob'); }
    clone() { return new Request(this); }
  }

  let answerOf;  // Makes the answer to a request, see response.js.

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

  // Bodies of POST, only with the option of the user. A body is a text with one letter per byte, so the engine does the work.
  let allowPost = false;
  let round = 0;  // Requests of one round wait at the same time, so none of them follows from an answer to another.
  const letterBase64 = btoa, base64Letters = atob, byteBase64 = saved(Uint8Array.prototype.toBase64);
  const bytesFromBase64 = Uint8Array.fromBase64.bind(Uint8Array);
  const wellFormed = saved(String.prototype.toWellFormed), replaceText = saved(String.prototype.replaceAll);
  const queryText = saved(URLSearchParams.prototype.toString);
  // Null stands for a body above the limit. A text never has more letters than bytes.
  const lettersOf = part => part.length > POST_BODY_LIMIT ? null
    : typeof part === 'string' ? unescape(encodeURL(wellFormed(part))) : base64Letters(byteBase64(part));
  const wireLines = text => replaceText(replaceText(replaceText(text, '\r\n', '\n'), '\r', '\n'), '\n', '\r\n');
  const quoted = text => replaceText(replaceText(replaceText(text, '\n', '%0A'), '\r', '%0D'), '"', '%22');
  const EDGE = '----formboundary';  // In small letters, because the type of a `Blob` has no others.
  function formBody(form) {
    const items = formItems(form), parts = hostList(), usual = 'multipart/form-data; boundary=';
    let edge = EDGE, size = 0;
    for (let index = 0; index < items.length; index++) {
      const value = items[index][1], file = value instanceof File;
      const name = lettersOf(items[index][0]), title = file ? lettersOf(asString(value.name)) : '', content = lettersOf(file ? bytesOf(value) : value);
      if (name === null || title === null || content === null) return [null, usual + EDGE];
      const part = 'Content-Disposition: form-data; name="' + quoted(wireLines(name)) + '"' + (file ? '; filename="' + quoted(title) +
        '"\r\nContent-Type: ' + (value.type || 'application/octet-stream') : '') + '\r\n\r\n' + (file ? content : wireLines(content));
      size += part.length;
      parts.push(part);
      // The boundary gets one zero more than any copy of it in a part.
      for (let at = indexOfText(part, EDGE), end; at >= 0; at = indexOfText(part, EDGE, end)) {
        end = at + EDGE.length;
        while (charCodeAt(part, end) === 48) end++;
        if (end - at >= edge.length) edge = sliceText(part, at, end) + '0';
      }
      // After each part, because one long text may stand in a form many times and fill the memory.
      if (size + (parts.length + 1) * (edge.length + 6) > POST_BODY_LIMIT) return [null, usual + EDGE];
    }
    let text = '';
    for (let index = 0; index < parts.length; index++) text += '--' + edge + '\r\n' + parts[index] + '\r\n';
    return [text + '--' + edge + '--\r\n', usual + edge];
  }
  // The bytes of a body and its usual type.
  function readBody(body) {
    if (body instanceof FormData) return formBody(body);
    const bytes = bytesOf(body);
    if (bytes) return [lettersOf(bytes), body instanceof Blob ? body.type : ''];
    return body instanceof URLSearchParams ? [lettersOf(queryText(body)), 'application/x-www-form-urlencoded;charset=UTF-8']
      : [lettersOf(asString(body)), 'text/plain;charset=UTF-8'];
  }

  function fetch(input, options, xhr = null, base = requestBase()) {
    options ??= {};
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
        resolve(answerOf({ status: 0, url: '', headers: {}, body: null, type: 'opaque' })); return;
      }
      const { body } = options, headers = new Headers(options.headers);
      const request = { __proto__: null, id, ...base, url: address, method: upperCase(asString(options.method || 'GET')),
        headers: plainHeaders(headers), mode: hidden ? 'same-origin' : asString(options.mode || 'cors'),
        credentials: asString(options.credentials || 'same-origin'), redirect: asString(options.redirect || 'follow') };
      request.body_present = body !== undefined && body !== null;
      if (request.method === 'POST') {
        if (allowPost ? body instanceof ReadableStream
          : xhr === null || !request.body_present || typeof body !== 'string' || !searchBodyAllowed(body)) {
          note('request_method', allowPost ? '' : 'POST', here());
          errors.push({ category: 'request_options_unsupported' });
          reject(error('TypeError', 'request_options_unsupported')); return;
        }
        if (!allowPost) {
          request.body = body;
          request.xhr = true;
          request.with_credentials = xhr.with_credentials;
          request.headers_conflict = xhr.headers_conflict;
        } else if (request.body_present) {
          const sent = readBody(body), values = headerValues(headers);
          if (sent[1] && !mapHas(values, 'content-type')) {
            mapSet(values, 'content-type', sent[1]);
            request.headers = plainHeaders(headers);
          }
          // The host refuses a body that it is only told of.
          if (sent[0] !== null && sent[0].length <= POST_BODY_LIMIT) request.body = letterBase64(sent[0]);
        }
      }
      if (allowPost) request.round = round;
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
