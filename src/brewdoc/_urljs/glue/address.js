  const isEscape = (text, index) => charCodeAt(text, index) === 37 && matches(/^%[0-9a-f]{2}$/i, sliceText(text, index, index + 3));
  // Addresses as in the URL standard, https://url.spec.whatwg.org. Its tables of IDNA are replaced by Unicode properties
  // of the engine, and a host with a character that they do not settle is refused instead of guessed.
  const usualPorts = { __proto__: null, 'http:': '80', 'https:': '443', 'ws:': '80', 'wss:': '443', 'ftp:': '21', 'file:': '' };
  const normalizeText = saved(String.prototype.normalize);
  const upperCase = saved(String.prototype.toUpperCase), inBase = saved(Number.prototype.toString);
  const letterOf = String.fromCodePoint, codeAt = saved(String.prototype.codePointAt), wholeNumber = parseInt;
  const isSpecial = protocol => usualPorts[protocol] !== undefined;
  const invalidURL = () => new NativeTypeError('Invalid URL');
  const encodeSets = { __proto__: null, control: /[^\x20-\x7e]/u, fragment: /[^\x21-\x7e]|["<>`]/u, query: /[^\x21-\x7e]|["#<>]/u,
    specialQuery: /[^\x21-\x7e]|["#<>']/u, path: /[^\x21-\x7e]|["#<>?^`{}]/u, user: /[^\x21-\x7e]|["#<>?^`{}\/:;=@[\\\]|]/u };
  function percentEncode(text, wanted) {
    if (!matches(wanted, text)) return text;
    let done = '';
    for (let index = 0, letter; index < text.length; index += letter.length) {
      const code = codeAt(text, index);
      letter = letterOf(code);
      done += !matches(wanted, letter) ? letter : code < 128 ? '%' + (code < 16 ? '0' : '') + upperCase(inBase(code, 16))
        : code >= 0xd800 && code <= 0xdfff ? '%EF%BF%BD' : encodeURL(letter);
    }
    return done;
  }
  function listOf(text, mark) {
    const parts = hostList();
    for (let at = 0, next; at >= 0; at = next < 0 ? -1 : next + mark.length) {
      next = indexOfText(text, mark, at);
      parts.push(sliceText(text, at, next < 0 ? undefined : next));
    }
    return parts;
  }

  // Punycode of RFC 3492.
  function punycode(label) {
    let done = '', length = 0, handled = 0, next = 128, delta = 0, bias = 72;
    const codes = hostList();
    for (let index = 0, code; index < label.length; index += code > 0xffff ? 2 : 1) {
      code = codeAt(label, index);
      codes.push(code);
      if (code < 128) { done += letterOf(code); handled++; }
    }
    if (handled === codes.length) return label;
    length = handled;
    if (length) done += '-';
    while (handled < codes.length) {
      let nearest = 0x110000;
      for (let index = 0; index < codes.length; index++) if (codes[index] >= next && codes[index] < nearest) nearest = codes[index];
      delta += (nearest - next) * (handled + 1);
      next = nearest;
      for (let index = 0; index < codes.length; index++) {
        if (codes[index] < next) delta++;
        if (codes[index] !== next) continue;
        let rest = delta;
        for (let step = 36; ; step += 36) {
          const least = step <= bias ? 1 : step >= bias + 26 ? 26 : step - bias;
          const digit = rest < least ? rest : least + (rest - least) % (36 - least);
          done += letterOf(digit < 26 ? digit + 97 : digit + 22);
          if (rest < least) break;
          rest = truncate((rest - least) / (36 - least));
        }
        delta = truncate(delta / (handled === length ? 700 : 2));
        delta += truncate(delta / (handled + 1));
        for (bias = 0; delta > 455; bias += 36) delta = truncate(delta / 35);
        bias += truncate(36 * delta / (delta + 38));
        delta = 0;
        handled++;
      }
      delta++;
      next++;
    }
    return 'xn--' + done;
  }
  function asciiHost(host) {
    let mapped = '';
    for (let index = 0, code; index < host.length; index += code > 0xffff ? 2 : 1) {
      code = codeAt(host, index);
      if (!matches(/[\u00ad\u034f\u180b-\u180d\u180f\u200b\u2060\u2064\ufe00-\ufe0f\ufeff\u{e0100}-\u{e01ef}]/u, letterOf(code)))
        mapped += lowerCase(normalizeText(lowerCase(letterOf(code)), 'NFKC'));
    }
    const labels = listOf(normalizeText(mapped, 'NFC'), '.');
    let done = '';
    for (let index = 0; index < labels.length; index++) {
      const parts = listOf(labels[index], '\u3002');
      for (let at = 0; at < parts.length; at++) {
        if (matches(/[\p{C}\p{Z}\ufffd]|^\p{M}|^xn--.*[^a-z0-9-]/u, parts[at])) throw invalidURL();
        done += (index || at ? '.' : '') + punycode(parts[at]);
      }
    }
    return done;
  }
  function decodeHost(host) {
    if (!matches(/%[0-9a-f]{2}/i, host)) return host;
    let encoded = '';
    for (let index = 0, letter; index < host.length; index += letter.length) {
      letter = isEscape(host, index) ? sliceText(host, index, index + 3) : letterOf(codeAt(host, index));
      encoded += letter.length === 3 ? letter : percentEncode(letter, /[^\x21-\x7e]|%/u);
    }
    try { return decodeURIComponent(encoded); } catch { throw invalidURL(); }
  }
  // The host of an IPv4 address in any of its spellings, or null for a name.
  function numberHost(host) {
    const parts = listOf(host, '.');
    if (parts.length > 1 && parts[parts.length - 1] === '') parts.length--;
    if (!matches(/^(?:\d+|0x[0-9a-f]*)$/, parts[parts.length - 1])) return null;
    if (parts.length > 4) throw invalidURL();
    let address = 0;
    for (let index = 0; index < parts.length; index++) {
      const part = parts[index], base = startsWith(part, '0x') ? 16 : part.length > 1 && startsWith(part, '0') ? 8 : 10;
      if (!matches({ __proto__: null, 8: /^[0-7]+$/, 10: /^\d+$/, 16: /^0x[0-9a-f]*$/ }[base], part)) throw invalidURL();
      const number = part === '0x' ? 0 : wholeNumber(base === 16 ? sliceText(part, 2) : part, base), last = index === parts.length - 1;
      if (number >= (last ? 256 ** (5 - parts.length) : 256)) throw invalidURL();
      address += last ? number : number * 256 ** (3 - index);
    }
    return truncate(address / 16777216) + '.' + truncate(address / 65536) % 256 + '.' + truncate(address / 256) % 256 + '.' + address % 256;
  }
  function sixHost(text) {
    const halves = listOf(text, '::'), pieces = hostList();
    if (halves.length > 2) throw invalidURL();
    let gap = -1;
    for (let half = 0; half < halves.length; half++) {
      if (half) gap = pieces.length;
      const parts = halves[half] === '' && halves.length === 2 ? hostList() : listOf(halves[half], ':');
      for (let index = 0; index < parts.length; index++) {
        const four = half === halves.length - 1 && index === parts.length - 1 &&
          executePattern(/^(\d|[1-9]\d|1\d\d|2[0-4]\d|25[0-5])\.(\d|[1-9]\d|1\d\d|2[0-4]\d|25[0-5])\.(\d|[1-9]\d|1\d\d|2[0-4]\d|25[0-5])\.(\d|[1-9]\d|1\d\d|2[0-4]\d|25[0-5])$/, parts[index]);
        if (four) {
          pieces.push(asNumber(four[1]) * 256 + asNumber(four[2]));
          pieces.push(asNumber(four[3]) * 256 + asNumber(four[4]));
        } else if (matches(/^[0-9a-f]{1,4}$/i, parts[index])) pieces.push(wholeNumber(parts[index], 16));
        else throw invalidURL();
      }
    }
    if (gap < 0 ? pieces.length !== 8 : pieces.length > 7) throw invalidURL();
    const all = hostList();
    for (let index = 0; index < pieces.length || index === gap; index++) {
      if (index === gap) { for (let left = 8 - pieces.length; left; left--) all.push(0); gap = -1; }
      if (index < pieces.length) all.push(pieces[index]);
    }
    let best = -1, longest = 1;
    for (let from = 0; from < 8; from++) {
      let size = 0;
      while (from + size < 8 && all[from + size] === 0) size++;
      if (size > longest) { best = from; longest = size; }
    }
    let done = '';
    for (let index = 0; index < 8; index++) {
      if (index === best) { done += index ? ':' : '::'; index += longest - 1; } else done += inBase(all[index], 16) + (index < 7 ? ':' : '');
    }
    return '[' + done + ']';
  }
  function parseHost(text, protocol) {
    if (startsWith(text, '[')) {
      if (sliceText(text, -1) !== ']') throw invalidURL();
      return sixHost(sliceText(text, 1, -1));
    }
    if (!isSpecial(protocol)) {
      if (matches(/[\0\t\n\r #/:<>?@[\\\]^|]/, text)) throw invalidURL();
      return percentEncode(text, encodeSets.control);
    }
    const decoded = decodeHost(text), host = matches(/[^\0-\x7f]/, decoded) ? asciiHost(decoded) : lowerCase(decoded);
    if (matches(/[\0-\x20#%/:<>?@[\\\]^|\x7f]/, host) || matches(/(?:^|\.)xn--[^.]*[^a-z0-9.-]/i, decoded) || !host && protocol !== 'file:') throw invalidURL();
    if (protocol === 'file:') return host === 'localhost' ? '' : host;
    return numberHost(host) ?? host;
  }
  const portOf = (text, protocol) => {
    if (!matches(/^\d*$/, text) || asNumber(text) > 65535) throw invalidURL();
    return text && asString(asNumber(text)) !== usualPorts[protocol] ? asString(asNumber(text)) : '';
  };
  // Add the parts that follow from the others. `host` is null without an authority, and `?` or `#` alone stay in `href`.
  function finishURL({ protocol, username = '', password = '', hostname, port = '', pathname, search = '', hash = '', opaque = false }) {
    const host = hostname === null ? null : hostname + (port && ':' + port);
    const user = username || password ? username + (password && ':' + password) + '@' : '';
    let origin = 'null';
    if (protocol === 'blob:') { try { const inner = parseURL(pathname); if (matches(/^https?:$/, inner.protocol)) origin = inner.origin; } catch { /* No page made it. */ } }
    else if (isSpecial(protocol) && protocol !== 'file:') origin = protocol + '//' + host;
    return { __proto__: null, protocol, username, password, hostname, port, host, pathname, search, hash, opaque, origin,
      href: protocol + (host === null ? startsWith(pathname, '//') ? '/.' : '' : '//' + user + host) + pathname + search + hash };
  }
  function pathOf(text, special, from) {
    const parts = hostList(), given = listOf(text, '/');
    for (let index = 0; from && index < from.length; index++) parts.push(from[index]);
    for (let index = 0; index < given.length; index++) {
      const pieces = special ? listOf(given[index], '\\') : hostList();
      if (!special) pieces.push(given[index]);
      for (let at = 0; at < pieces.length; at++) {
        const last = index === given.length - 1 && at === pieces.length - 1;
        if (matches(/^(?:\.|%2e){2}$/i, pieces[at])) { if (parts.length) parts.length--; if (last) parts.push(''); }
        else if (matches(/^(?:\.|%2e)$/i, pieces[at])) { if (last) parts.push(''); }
        else parts.push(percentEncode(pieces[at], encodeSets.path));
      }
    }
    let path = '';
    for (let index = 0; index < parts.length; index++) path += '/' + parts[index];
    return path;
  }
  function parseURL(value, base = null) {
    const given = asString(value);
    let from = 0, to = given.length, text = '';
    while (from < to && charCodeAt(given, from) <= 32) from++;
    while (to > from && charCodeAt(given, to - 1) <= 32) to--;
    text = sliceText(given, from, to);
    if (matches(/[\t\n\r]/, text)) {
      const kept = text;
      text = '';
      for (let index = 0; index < kept.length; index++) if (!matches(/[\t\n\r]/, kept[index])) text += kept[index];
    }
    const hashAt = indexOfText(text, '#');
    const hash = hashAt < 0 ? '' : '#' + percentEncode(sliceText(text, hashAt + 1), encodeSets.fragment);
    if (hashAt >= 0) text = sliceText(text, 0, hashAt);
    const scheme = executePattern(/^[a-z][a-z0-9+.-]*:/i, text)?.[0];
    let protocol = scheme && lowerCase(scheme), rest = scheme ? sliceText(text, scheme.length) : text;
    const isSlash = (index, special) => rest[index] === '/' || special && rest[index] === '\\';
    if (!scheme) {
      if (!base) throw invalidURL();
      if (base.opaque) {
        if (text || hashAt < 0) throw invalidURL();
        return finishURL({ ...base, hash });
      }
      protocol = base.protocol;
    }
    const special = isSpecial(protocol);
    const relative = !scheme || special && base?.protocol === protocol && !(isSlash(0, true) && isSlash(1, true));
    if (scheme && !special && !isSlash(0)) {
      const at = indexOfText(rest, '?');
      let path = percentEncode(at < 0 ? rest : sliceText(rest, 0, at), encodeSets.control);
      if ((at >= 0 || hash) && sliceText(path, -1) === ' ') path = sliceText(path, 0, -1) + '%20';
      const search = at < 0 ? '' : '?' + percentEncode(sliceText(rest, at + 1), encodeSets.query);
      return finishURL({ protocol, hostname: null, pathname: path, search, hash, opaque: true });
    }
    let authority = isSlash(0, special) && isSlash(1, special);
    if (scheme && special && !relative && protocol !== 'file:') {
      let slashes = 0;
      while (isSlash(slashes, true)) slashes++;
      rest = '//' + sliceText(rest, slashes);
      authority = true;
    }
    const queryAt = indexOfText(rest, '?');
    const search = queryAt < 0 ? '' : '?' + percentEncode(sliceText(rest, queryAt + 1), special ? encodeSets.specialQuery : encodeSets.query);
    if (queryAt >= 0) rest = sliceText(rest, 0, queryAt);
    if (!authority) {
      const own = relative && base ? { username: base.username, password: base.password, hostname: base.hostname, port: base.port }
        : { hostname: protocol === 'file:' ? '' : null };
      if (!rest) {
        if (!relative || !base) return finishURL({ protocol, ...own, pathname: special ? '/' : '', search, hash });
        return finishURL({ protocol, ...own, pathname: base.pathname, search: queryAt < 0 ? base.search : search, hash });
      }
      if (isSlash(0, special) || !relative || !base) return finishURL({ protocol, ...own, pathname: pathOf(isSlash(0, special) ? sliceText(rest, 1) : rest, special), search, hash });
      const folder = listOf(base.pathname, '/'), kept = hostList();
      for (let index = 1; index < folder.length - 1; index++) kept.push(folder[index]);
      return finishURL({ protocol, ...own, pathname: pathOf(rest, special, kept), search, hash });
    }
    let end = 2;
    while (end < rest.length && !isSlash(end, special)) end++;
    const all = sliceText(rest, 2, end), at = lastIndexOfText(all, '@');
    const user = at < 0 ? '' : sliceText(all, 0, at), colon = indexOfText(user, ':');
    const place = executePattern(/^(\[[^\]]*\]|[^:]*)(?::([^]*))?$/, sliceText(all, at + 1));
    const hostText = place?.[1], portText = place?.[2] ?? '';
    if (!place || !hostText && (at >= 0 || portText) || protocol === 'file:' && (at >= 0 || portText)) throw invalidURL();
    const port = portOf(portText, protocol);
    return finishURL({ protocol, username: percentEncode(colon < 0 ? user : sliceText(user, 0, colon), encodeSets.user),
      password: colon < 0 ? '' : percentEncode(sliceText(user, colon + 1), encodeSets.user), hostname: parseHost(hostText, protocol), port,
      pathname: end < rest.length ? pathOf(sliceText(rest, end + 1), special) : special ? '/' : '', search, hash });
  }
  // One part of an address is written. As in browsers, a value that does not fit changes nothing.
  function changeURL(url, name, value) {
    const text = asString(value), special = isSpecial(url.protocol);
    const fixed = url.opaque || !url.hostname || url.protocol === 'file:';
    try {
      switch (name) {
        case 'protocol': {
          const protocol = lowerCase(executePattern(/^([a-z][a-z0-9+.-]*)(?::|$)/i, text)?.[1] ?? '') + ':';
          if (protocol === ':' || isSpecial(protocol) !== special || protocol === 'file:' || url.protocol === 'file:') return url;
          return finishURL({ ...url, protocol, port: portOf(url.port, protocol) });
        }
        case 'username': case 'password': return fixed ? url : finishURL({ ...url, [name]: percentEncode(text, encodeSets.user) });
        case 'port': {
          const digits = executePattern(/^\d*/, text)[0];
          return fixed || text && !digits ? url : finishURL({ ...url, port: portOf(digits, url.protocol) });
        }
        case 'host': case 'hostname': {
          if (url.opaque) return url;
          const found = executePattern(special ? /^(\[[^\]]*\]|[^:/\\?#]*)(?::(\d*))?/ : /^(\[[^\]]*\]|[^:/?#]*)(?::(\d*))?/, text), host = found[1], port = found[2];
          if (name === 'hostname' && port !== undefined || !host && (special || url.username || url.password || url.port)) return url;
          return finishURL({ ...url, hostname: parseHost(host, url.protocol), port: port ? portOf(port, url.protocol) : url.port });
        }
        case 'pathname':
          return url.opaque ? url : finishURL({ ...url, pathname: !text && !special ? '' : pathOf(sliceText(text, matches(special ? /^[/\\]/ : /^\//, text) ? 1 : 0), special) });
        case 'search': {
          const query = startsWith(text, '?') ? sliceText(text, 1) : text;
          return finishURL({ ...url, search: text && '?' + percentEncode(query, special ? encodeSets.specialQuery : encodeSets.query) });
        }
        default: return finishURL({ ...url, hash: text && '#' + percentEncode(startsWith(text, '#') ? sliceText(text, 1) : text, encodeSets.fragment) });
      }
    } catch { return url; }
  }
  const urlFields = ['protocol', 'username', 'password', 'host', 'hostname', 'port', 'pathname', 'search', 'hash'];
  const shownPart = (url, name) => url[name] === null || (name === 'search' || name === 'hash') && url[name].length === 1 ? '' : url[name];
  const anchorURL = (value, baseText) => parseURL(value, parseURL(baseText ?? pageDocument.baseURI));
  // Frameworks mark their own addresses with other schemes. These are plain data; the host refuses to request them.
  const foreignURL = text => {
    try {
      const found = parseURL(text);
      return matches(/^https?:$/, found.protocol) ? null : found;
    } catch { return null; }
  };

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
