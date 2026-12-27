  const isEscape = (text, index) => charCodeAt(text, index) === 37 && matches(/^%[0-9a-f]{2}$/i, sliceText(text, index, index + 3));
  const escapedLength = text => {
    let length = 0;
    for (let index = 0; index < text.length; index += isEscape(text, index) ? 3 : 1) length++;
    return length;
  };
  function anchorURL(value, baseText) {
    const raw = asString(value);
    if (raw.length > 8192 || escapedLength(encodeURL(raw)) > 8192 ||
        matches(/[\u0000-\u0020\u007f\\]/, raw) || matches(/%(?![0-9a-f]{2})/i, raw))
      throw new TypeError('anchor URL form unsupported');
    const absolute = text => {
      const match = executePattern(/^(https?):\/\/(\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#]*)?(\?[^#]*)?(#.*)?$/i, text);
      if (!match || asNumber(match[3] || 0) > 65535) throw new TypeError('anchor URL authority unsupported');
      const protocol = lowerCase(match[1]) + ':';
      const hostname = lowerCase(match[2]);
      const port = match[3] && !((protocol === 'https:' && asNumber(match[3]) === 443) ||
        (protocol === 'http:' && asNumber(match[3]) === 80)) ? asString(asNumber(match[3])) : '';
      return { __proto__: null, protocol, hostname, port, host: hostname + (port ? ':' + port : ''),
        pathname: match[4] || '/', search: match[5] || '', hash: match[6] || '' };
    };
    let parsed;
    if (matches(/^https?:\/\//i, raw)) parsed = absolute(raw);
    else {
      const base = absolute(baseText ?? pageDocument.baseURI);
      if (startsWith(raw, '//')) parsed = absolute(base.protocol + raw);
      else {
        if (matches(/^[a-z][a-z0-9+.-]*:/i, raw)) throw new TypeError('anchor URL scheme unsupported');
        const relative = executePattern(/^([^?#]*)(\?[^#]*)?(#.*)?$/, raw);
        const pathname = relative[1] ? (startsWith(relative[1], '/') ? relative[1] :
          sliceText(base.pathname, 0, lastIndexOfText(base.pathname, '/') + 1) + relative[1]) : base.pathname;
        parsed = { __proto__: null, ...base, pathname, search: relative[2] || (relative[1] ? '' : base.search), hash: relative[3] || '' };
      }
    }
    if (matches(/(?:^|\/)(?:%2e|\.%2e|%2e\.|%2e%2e)(?:\/|$)/i, parsed.pathname))
      throw new TypeError('encoded anchor path segments unsupported');
    const parts = hostList();
    for (let at = 0, next; at >= 0; at = next < 0 ? -1 : next + 1) {
      next = indexOfText(parsed.pathname, '/', at);
      const part = sliceText(parsed.pathname, at, next < 0 ? undefined : next);
      if (part === '..') { if (parts.length > 1) parts.length--; }
      else if (part !== '.') parts.push(part);
    }
    if (matches(/\/(?:\.|\.\.)$/, parsed.pathname)) parts.push('');
    let pathname = parts.length ? parts[0] : '';
    for (let index = 1; index < parts.length; index++) pathname += '/' + parts[index];
    parsed.pathname = pathname || '/';
    parsed.href = parsed.protocol + '//' + parsed.host + parsed.pathname + parsed.search + parsed.hash;
    return parsed;
  }

  function copyState(value) {
    // Restrict entries to bounded trees of plain data to avoid getters and lossy coercion.
    const seen = new WeakSet();
    const invalid = () => { throw error('DataCloneError', 'unsupported history state'); };
    let remaining = 1024, bytes = 0;
    function copy(item, depth) {
      if (--remaining < 0 || depth > 16) invalid();
      if (item === null || item === undefined || typeof item === 'boolean' || finiteNumber(item)) return item;
      if (typeof item === 'string') {
        if ((bytes += utf8Bytes(item)) > 65536) invalid();
        return item;
      }
      if (typeof item !== 'object' || wasSeen(seen, item)) invalid();
      markSeen(seen, item);
      const array = isArray(item);
      const prototype = prototypeOf(item);
      if (prototype === asDate.prototype) return new asDate(timeOf(item));
      if (!array && prototype !== asObject.prototype && prototype !== null) invalid();
      const result = array ? [] : {};
      const keys = ownKeys(item);
      for (let index = 0; index < keys.length; index++) {
        const key = keys[index];
        if (array && key === 'length') continue;
        if (typeof key !== 'string' || (bytes += utf8Bytes(key)) > 65536 ||
            (array && key !== asString(result.length))) invalid();
        const field = ownDescriptor(item, key);
        if (!field?.enumerable || !hasOwn(field, 'value')) invalid();
        setOwn(result, key, copy(field.value, depth + 1));
      }
      if (array && result.length !== item.length) invalid();
      return result;
    }
    return copy(value, 0);
  }
