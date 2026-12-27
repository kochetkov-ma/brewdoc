  function anchorURL(value, baseText) {
    const raw = asString(value);
    if (raw.length > 8192 || encodeURL(raw).replace(/%[0-9a-f]{2}/gi, '_').length > 8192 ||
        /[\u0000-\u0020\u007f\\]/.test(raw) || /%(?![0-9a-f]{2})/i.test(raw))
      throw new TypeError('anchor URL form unsupported');
    const absolute = text => {
      const match = /^(https?):\/\/(\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::([0-9]{1,5}))?(\/[^?#]*)?(\?[^#]*)?(#.*)?$/i.exec(text);
      if (!match || asNumber(match[3] || 0) > 65535) throw new TypeError('anchor URL authority unsupported');
      const protocol = match[1].toLowerCase() + ':';
      const hostname = match[2].toLowerCase();
      const port = match[3] && !((protocol === 'https:' && asNumber(match[3]) === 443) ||
        (protocol === 'http:' && asNumber(match[3]) === 80)) ? asString(asNumber(match[3])) : '';
      return { protocol, hostname, port, host: hostname + (port ? ':' + port : ''),
        pathname: match[4] || '/', search: match[5] || '', hash: match[6] || '' };
    };
    let parsed;
    if (/^https?:\/\//i.test(raw)) parsed = absolute(raw);
    else {
      const base = absolute(baseText ?? pageDocument.baseURI);
      if (raw.startsWith('//')) parsed = absolute(base.protocol + raw);
      else {
        if (/^[a-z][a-z0-9+.-]*:/i.test(raw)) throw new TypeError('anchor URL scheme unsupported');
        const relative = /^([^?#]*)(\?[^#]*)?(#.*)?$/.exec(raw);
        const pathname = relative[1] ? (relative[1].startsWith('/') ? relative[1] :
          base.pathname.slice(0, base.pathname.lastIndexOf('/') + 1) + relative[1]) : base.pathname;
        parsed = { ...base, pathname, search: relative[2] || (relative[1] ? '' : base.search), hash: relative[3] || '' };
      }
    }
    if (/(?:^|\/)(?:%2e|\.%2e|%2e\.|%2e%2e)(?:\/|$)/i.test(parsed.pathname))
      throw new TypeError('encoded anchor path segments unsupported');
    const parts = [];
    for (const part of parsed.pathname.split('/')) {
      if (part === '..') { if (parts.length > 1) parts.pop(); }
      else if (part !== '.') parts.push(part);
    }
    if (/\/(?:\.|\.\.)$/.test(parsed.pathname)) parts.push('');
    parsed.pathname = parts.join('/') || '/';
    parsed.href = parsed.protocol + '//' + parsed.host + parsed.pathname + parsed.search + parsed.hash;
    return parsed;
  }

  function copyState(value) {
    // Restrict entries to bounded trees of plain data to avoid getters and lossy coercion.
    const seen = new Set();
    const invalid = () => { throw error('DataCloneError', 'unsupported history state'); };
    let remaining = 1024, bytes = 0;
    function copy(item, depth) {
      if (--remaining < 0 || depth > 16) invalid();
      if (item === null || item === undefined || typeof item === 'boolean' || finiteNumber(item)) return item;
      if (typeof item === 'string') {
        if ((bytes += utf8Bytes(item)) > 65536) invalid();
        return item;
      }
      if (typeof item !== 'object' || seen.has(item)) invalid();
      seen.add(item);
      const array = isArray(item);
      const prototype = prototypeOf(item);
      if (prototype === asDate.prototype) return new asDate(timeOf(item));
      if (!array && prototype !== asObject.prototype && prototype !== null) invalid();
      const result = array ? [] : {};
      for (const key of ownKeys(item)) {
        if (array && key === 'length') continue;
        if (typeof key !== 'string' || (bytes += utf8Bytes(key)) > 65536 ||
            (array && key !== asString(result.length))) invalid();
        const field = ownDescriptor(item, key);
        if (!field?.enumerable || !hasOwn(field, 'value')) invalid();
        defineProperty(result, key, { value: copy(field.value, depth + 1),
          enumerable: true, writable: true, configurable: true });
      }
      if (array && result.length !== item.length) invalid();
      return result;
    }
    return copy(value, 0);
  }
