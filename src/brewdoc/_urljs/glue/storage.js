  function utf8Bytes(text) {
    let bytes = 0;
    for (let index = 0; index < text.length; index++) {
      const code = charCodeAt(text, index);
      if (code < 128) bytes++;
      else if (code < 2048) bytes += 2;
      else if (code >= 0xd800 && code <= 0xdbff && index + 1 < text.length &&
               charCodeAt(text, index + 1) >= 0xdc00 && charCodeAt(text, index + 1) <= 0xdfff) {
        bytes += 4;
        index++;
      } else bytes += 3;
    }
    return bytes;
  }

  class Storage {}
  for (const name of ['getItem', 'setItem', 'removeItem', 'clear', 'key'])
    defineProperty(Storage.prototype, name, { configurable: true, writable: true, value(...args) { return this[name](...args); } });
  function installStorage(property, quota) {
    const stored = hostMap();
    const reserved = { __proto__: null, getItem: true, setItem: true, removeItem: true, clear: true, key: true, length: true };
    const keyList = () => {
      const keys = hostList();
      stored.each((text, key) => { keys.push(key); });
      return keys;
    };
    const touch = () => {
      if (!quota.used) { quota.used = true; errors.push({ category: 'ephemeral_storage_only' }); }
    };
    const dataKey = value => {
      if (typeof value === 'symbol') throw new TypeError('storage symbol key unsupported');
      const key = asString(value);
      if (reserved[key]) throw new TypeError('storage API name is reserved');
      return key;
    };
    const setItem = (name, value) => {
      touch();
      const key = dataKey(name);
      const text = asString(value);
      const existing = stored.has(key);
      const proposed = quota.bytes + utf8Bytes(text) - (existing ? utf8Bytes(stored.get(key)) : 0) +
        (existing ? 0 : utf8Bytes(key));
      if ((!existing && quota.keys >= 200) || proposed > STORAGE_LIMIT) {
        pageLimit ||= 'storage';
        throw new RangeError('storage quota exceeded');
      }
      stored.set(key, text);
      if (!existing) quota.keys++;
      quota.bytes = proposed;
    };
    const removeItem = name => {
      touch();
      const key = dataKey(name);
      if (stored.has(key)) {
        quota.bytes -= utf8Bytes(key) + utf8Bytes(stored.get(key));
        quota.keys--;
        stored.delete(key);
      }
    };
    const target = create(Storage.prototype);
    const methods = {
      getItem(name) { touch(); return stored.get(dataKey(name)) ?? null; },
      setItem, removeItem,
      clear() { touch(); stored.each((text, key) => { removeItem(key); }); },
      key(index) {
        touch();
        const value = asNumber(index);
        const position = finiteNumber(value) ? truncate(value) : 0;
        return position >= 0 && position < stored.size ? keyList()[position] : null;
      }
    };
    for (const [name, method] of entries(methods))
      defineProperty(target, name, { value: method, configurable: true });
    defineProperty(target, 'length', { configurable: true, get() { touch(); return stored.size; } });
    const unsupported = () => { touch(); throw new TypeError('storage mutation unsupported'); };
    const storage = new Proxy(target, {
      get(object, name) {
        touch();
        return typeof name === 'symbol' || reserved[name] || !stored.has(name) ? object[name] : stored.get(name);
      },
      set(object, name, value) {
        if (typeof name === 'symbol') object[name] = value;
        else setItem(name, value);
        return true;
      },
      deleteProperty(object, name) { return typeof name === 'symbol' ? delete object[name] : (removeItem(name), true); },
      has(object, name) { touch(); return name in object || stored.has(name); },
      ownKeys() { touch(); return keyList(); },
      getOwnPropertyDescriptor(object, name) {
        touch();
        if (typeof name === 'symbol' || reserved[name]) return ownDescriptor(object, name);
        return stored.has(name) ? { __proto__: null, value: stored.get(name), configurable: true, enumerable: true, writable: true } : undefined;
      },
      defineProperty: unsupported, setPrototypeOf: unsupported, preventExtensions: unsupported
    });
    defineProperty(globalThis, property, { configurable: true, get() { touch(); return storage; } });
  }
