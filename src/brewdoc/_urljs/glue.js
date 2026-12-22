(function () {
  const hostGlobal = globalThis;
  let nextId = 1;
  let clock = 0;  // Page time in milliseconds. It is counted, never measured, so load cannot change the text.
  let frameTime;
  let baseURL = '';
  let baseElement, baseValue = '', originalURL, initialOrigin, hasBase = false;
  let followRefresh;
  let route;
  const requests = [];
  const pending = new Map();
  const timers = new Map();
  const errors = [];
  const parse = JSON.parse.bind(JSON);
  const stringify = JSON.stringify.bind(JSON);
  const NativePromise = Promise;
  const NativeTypeError = TypeError;
  const promiseResolve = Promise.resolve.bind(Promise);
  const promiseReject = NativePromise.reject.bind(NativePromise);
  const promiseThen = Function.call.bind(NativePromise.prototype.then);
  const promiseCatch = Function.call.bind(NativePromise.prototype.catch);
  const promiseFinally = Function.call.bind(NativePromise.prototype.finally);
  const encodeURL = encodeURIComponent;
  const hasOwn = Function.call.bind(Object.prototype.hasOwnProperty);
  const primitive = Symbol.toPrimitive;
  const create = Object.create.bind(Object);
  const setPrototype = Object.setPrototypeOf.bind(Object);
  const entries = Object.entries.bind(Object);
  const isArray = Array.isArray.bind(Array);
  const asObject = Object;
  const asDate = Date;
  const born = asDate.now();
  // A look at a clock takes a moment, at most as long as on a fast computer (15 ns on an Apple M4 Max).
  // More than 10,000 looks in one task are a loop that waits, so time passes for it.
  let looks = 0;
  const readClock = () => clock += ++looks > 10000 ? 0.01 : 0.00001;
  const timeOf = Function.call.bind(Date.prototype.getTime);
  const asString = String;
  const functionSource = Function.call.bind(Function.prototype.toString);
  const executePattern = Function.call.bind(RegExp.prototype.exec);
  let writePattern;
  let contentTargets;
  const asNumber = Number;
  const finiteNumber = Number.isFinite.bind(Number);
  const truncate = Math.trunc.bind(Math);
  const ownKeys = Reflect.ownKeys.bind(Reflect);
  const ownDescriptor = Object.getOwnPropertyDescriptor.bind(Object);
  const prototypeOf = Object.getPrototypeOf.bind(Object);
  const rawKeys = [NEXT, END, START, VALUE, MIME, primitive, PREV, PRIVATE, CLASS_LIST,
    DATASET, STYLE, SHEET, CHANGED, UPGRADE, Symbol.replace, 'nodeType', 'ownerDocument',
    'localName', 'name', 'publicId', 'systemId', 'toString', 'valueOf', 'childNodes',
    'firstChild', 'nextSibling', 'cloneNode', 'textContent', 'data', 'attributes',
    'ownerSVGElement', 'createElement', 'createElementNS', 'ignoreCase', 'voidElements',
    'ownerElement', 'length', 'push', 'join', 'test', 'exec', 'flags', 'source',
    'lastIndex', 'call', 'prototype', 'set', 'Map', 'global', 'multiline', 'dotAll',
    'unicode', 'unicodeSets', 'sticky', 'hasIndices'];
  const setValue = Reflect.set.bind(Reflect);
  const defineProperty = Object.defineProperty.bind(Object);
  const charCodeAt = Function.call.bind(String.prototype.charCodeAt);
  const applyFunction = Reflect.apply.bind(Reflect);
  const construct = Reflect.construct.bind(Reflect);
  const defineValue = Reflect.defineProperty.bind(Reflect);
  const deleteValue = Reflect.deleteProperty.bind(Reflect);
  const changePrototype = Reflect.setPrototypeOf.bind(Reflect);
  const preventExtensions = Reflect.preventExtensions.bind(Reflect);
  const freeze = Object.freeze.bind(Object);
  const descriptors = Object.getOwnPropertyDescriptors.bind(Object);
  const legacyGetter = Object.prototype.__lookupGetter__;
  const legacySetter = Object.prototype.__lookupSetter__;
  const defineGetter = Object.prototype.__defineGetter__;
  const defineSetter = Object.prototype.__defineSetter__;
  Object.assign = function (target, source, ...sources) {
    if (target === null || target === undefined) throw new NativeTypeError('assign target is null');
    const result = asObject(target);
    for (const current of [source, ...sources]) {
      if (current === null || current === undefined) continue;
      const from = asObject(current);
      for (const key of ownKeys(from)) {
        if (ownDescriptor(from, key)?.enumerable && !setValue(result, key, from[key]))
          throw new NativeTypeError('assign target write failed');
      }
    }
    return result;
  };
  const controlJSON = value => {
    const copy = item => {
      if (!item || typeof item !== 'object') return item;
      const cloned = isArray(item) ? [] : create(null);
      for (const [key, child] of entries(item)) cloned[key] = copy(child);
      if (isArray(cloned)) setPrototype(cloned, null);
      return cloned;
    };
    return stringify(copy(value));
  };
  let pageDocument;
  let rawCursor;
  let rawDependencies;
  let pageWindow;
  let snapshot;
  let queryAll;
  let queryOne;
  let pageEvent;
  let dispatchWindow;
  let currentScript;
  let scriptTargets;
  let writeBuffer = '';
  let pendingModules = 0;
  let violation = false;
  let pageLimit = '';
  let inlineStyleUsed = false;
  let parseState = 'idle';
  let parsedView;
  let initialParser;
  let originalWrite;
  let originalEnd;
  let originalResume;
  let originalPause;
  let tokenizerDescriptor;
  let tokenizerHook = false;
  let checkpoint = 16384;
  let pagePromiseUnknown = false;
  let pagePromise;
  let currentPromise;
  let promiseGetter;
  let promiseSetter;
  const seenElements = new WeakSet();
  const scriptNodes = [];
  const error = (name, message) => Object.assign(new Error(message), { name });

  function markPromiseUnknown() {
    if (!pagePromiseUnknown) {
      pagePromiseUnknown = true;
      errors.push({ category: 'promise_completion_unobservable' });
    }
  }

  function captureSnapshotDependencies() {
    const record = (owner, key) => {
      let descriptor;
      for (let target = owner; target && !descriptor; target = prototypeOf(target))
        descriptor = ownDescriptor(target, key);
      const flags = descriptor ? (descriptor.configurable ? 1 : 0) |
        (descriptor.writable ? 2 : 0) | (descriptor.enumerable ? 4 : 0) |
        (hasOwn(descriptor, 'get') ? 16 : 0) : -1;
      return [owner, key, flags, descriptor?.value, descriptor?.get, descriptor?.set];
    };
    const chain = constructor => {
      const result = [];
      for (let owner = constructor; owner; owner = prototypeOf(owner)) {
        const instance = owner.prototype;
        result.push([owner, prototypeOf(owner), record(owner, 'prototype'),
          instance && typeof instance === 'object' ? prototypeOf(instance) : undefined]);
      }
      return result;
    };
    const serializerRecords = [Node$1, Attr$1, Text$1, Comment$2, CDATASection$1,
      ParentNode, DocumentFragment$1, DocumentType$1, Element$1, HTMLTemplateElement,
      TextElement, Document$1].map(constructor => record(constructor.prototype, 'toString'));
    const domRecords = [record(ParentNode.prototype, 'childNodes'),
      record(ParentNode.prototype, 'firstChild'), record(Element$1.prototype, 'cloneNode'),
      record(Element$1.prototype, 'textContent'), record(CharacterData$1.prototype, 'textContent'),
      record(CharacterData$1.prototype, 'data'), record(Attr$1.prototype, 'cloneNode'),
      record(pageDocument, 'createElement'), record(pageDocument, 'createElementNS'),
      record(HTMLStyleElement.prototype, 'textContent')];
    const stableRecords = [record(String.prototype, 'replace'), record(Function.prototype, 'call'),
      record(NodeList.prototype, 'push'), record(NodeList.prototype, 'join')];
    const regexpRecords = ['test', 'exec', 'flags', 'source', 'global', 'ignoreCase',
      'multiline', 'dotAll', 'unicode', 'unicodeSets', 'sticky', 'hasIndices', Symbol.replace]
      .map(key => record(RegExp.prototype, key));
    const cloneRecords = [record(WeakMap.prototype, 'set'), record(hostGlobal, 'Map')];
    const constructors = [...htmlClasses].map(([name, constructor]) =>
      [name, constructor.prototype, chain(constructor)]);
    constructors.push(['@attr', Attr$1.prototype, chain(Attr$1)],
      ['@svg', SVGElement$1.prototype, chain(SVGElement$1)],
      ['@nodelist', NodeList.prototype, chain(NodeList)]);
    const mime = pageDocument[MIME];
    rawDependencies = [serializerRecords, domRecords, stableRecords, regexpRecords,
      cloneRecords, constructors, mime, NodeList.prototype, ca, QUOTE, mime.voidElements,
      wm, record(Object.prototype, 'valueOf'),
      [record(mime, 'ignoreCase'), record(mime, 'voidElements')]];
  }

  function propertyKey(value) {
    if (typeof value === 'string' || typeof value === 'symbol') return value;
    const probe = create(null);
    defineProperty(probe, value, { value: 0 });
    return ownKeys(probe)[0];
  }

  function objectTarget(value, boxed = false) {
    if (value === null || value === undefined ||
        (!boxed && typeof value !== 'object' && typeof value !== 'function'))
      throw new NativeTypeError('reflection target is not an object');
    return boxed ? asObject(value) : value;
  }

  function inspectAccessor(descriptor) {
    if (descriptor && (descriptor.get === promiseGetter || descriptor.get === promiseSetter ||
                       descriptor.set === promiseGetter || descriptor.set === promiseSetter))
      markPromiseUnknown();
    return descriptor;
  }

  function installPromises() {
    pagePromise = function Promise(executor) {
      if (!new.target) throw new NativeTypeError('Promise requires new');
      return construct(NativePromise, [executor], new.target);
    };
    const target = create(NativePromise.prototype);
    for (const name of ownKeys(NativePromise.prototype)) {
      const descriptor = ownDescriptor(NativePromise.prototype, name);
      if (name === 'constructor') descriptor.value = pagePromise;
      defineProperty(target, name, descriptor);
    }
    const prototype = new Proxy(target, {
      set(object, name, value, receiver) { markPromiseUnknown(); return setValue(object, name, value, receiver); },
      defineProperty(object, name, descriptor) { markPromiseUnknown(); return defineValue(object, name, descriptor); },
      deleteProperty(object, name) { markPromiseUnknown(); return deleteValue(object, name); },
      setPrototypeOf(object, parent) { markPromiseUnknown(); return changePrototype(object, parent); },
      preventExtensions(object) { markPromiseUnknown(); return preventExtensions(object); }
    });
    defineProperty(pagePromise, 'prototype', { value: prototype });
    setPrototype(pagePromise, NativePromise);
    currentPromise = pagePromise;
    promiseGetter = () => currentPromise;
    promiseSetter = value => {
      if (value !== currentPromise) markPromiseUnknown();
      currentPromise = value;
    };
    defineProperty(globalThis, 'Promise', { configurable: true, enumerable: false,
      get: promiseGetter, set: promiseSetter });

    const readDescriptor = (target, key, boxed) => {
      const object = objectTarget(target, boxed);
      const name = propertyKey(key);
      if (name === 'Promise') markPromiseUnknown();
      return inspectAccessor(ownDescriptor(object, name));
    };
    const defineDescriptor = (target, key, descriptor, reflective) => {
      const object = objectTarget(target);
      const name = propertyKey(key);
      if (name === 'Promise') markPromiseUnknown();
      return reflective ? defineValue(object, name, descriptor) : defineProperty(object, name, descriptor);
    };
    const lookup = (target, key, method) => {
      const object = objectTarget(target, true);
      const name = propertyKey(key);
      if (name === 'Promise') markPromiseUnknown();
      const capability = applyFunction(method, object, [name]);
      if (capability === promiseGetter || capability === promiseSetter) markPromiseUnknown();
      return capability;
    };
    const defineLegacy = (target, key, callback, method) => {
      const object = objectTarget(target, true);
      if (typeof callback !== 'function') throw new NativeTypeError('accessor is not callable');
      const name = propertyKey(key);
      if (name === 'Promise') markPromiseUnknown();
      return applyFunction(method, object, [name, callback]);
    };
    const guards = [
      [Object, 'getOwnPropertyDescriptor', function (target, key) { return readDescriptor(target, key, true); }],
      [Reflect, 'getOwnPropertyDescriptor', function (target, key) { return readDescriptor(target, key, false); }],
      [Object, 'getOwnPropertyDescriptors', function (target) {
        const result = descriptors(objectTarget(target, true));
        for (const name of ownKeys(result)) {
          if (name === 'Promise') markPromiseUnknown();
          inspectAccessor(result[name]);
        }
        return result;
      }],
      [Object, 'defineProperty', function (target, key, descriptor) { return defineDescriptor(target, key, descriptor, false); }],
      [Reflect, 'defineProperty', function (target, key, descriptor) { return defineDescriptor(target, key, descriptor, true); }],
      [Object.prototype, '__lookupGetter__', function (key) { 'use strict'; return lookup(this, key, legacyGetter); }],
      [Object.prototype, '__lookupSetter__', function (key) { 'use strict'; return lookup(this, key, legacySetter); }],
      [Object.prototype, '__defineGetter__', function (key, callback) { 'use strict'; return defineLegacy(this, key, callback, defineGetter); }],
      [Object.prototype, '__defineSetter__', function (key, callback) { 'use strict'; return defineLegacy(this, key, callback, defineSetter); }]
    ];
    for (const [object, name, value] of guards)
      defineProperty(object, name, { ...ownDescriptor(object, name), value, writable: false, configurable: false });
  }

  // Keep a built-in as it is, but let page code reuse its names on its own objects, as a browser does.
  // Libraries read an accessor whose getter has `originalValue` as plain data.
  function protect(owner) {
    for (const key of ownKeys(owner)) {
      const { configurable, enumerable, writable, value } = ownDescriptor(owner, key);
      // The snapshot guard compares `toString` of the DOM classes as plain data.
      if (!configurable || !writable || key === 'toString' && owner instanceof DOMEventTarget) continue;
      const get = () => value;
      defineProperty(get, 'originalValue', { value });
      const set = function (next) {
        defineValue(this, key, { value: next, configurable: true, enumerable: true, writable: true });
      };
      defineProperty(owner, key, { configurable: false, enumerable, get: freeze(get), set: freeze(set) });
    }
    freeze(owner);
  }
  function protectChain(owner) {
    for (; owner && owner !== asObject.prototype; owner = prototypeOf(owner)) protect(owner);
  }

  function releaseParser() {
    if (tokenizerHook) {
      if (tokenizerDescriptor)
        defineProperty(initialParser.tokenizer, 'shouldContinue', tokenizerDescriptor);
      else delete initialParser.tokenizer.shouldContinue;
    }
    tokenizerHook = false;
    initialParser = originalWrite = originalEnd = originalResume = originalPause = tokenizerDescriptor = undefined;
  }

  function failParsing(reason) {
    parseState = 'failed';
    parsedView = undefined;
    releaseParser();
    throw reason;
  }

  globalThis.__smallParseStart = source => {
    if (parseState !== 'idle') failParsing(new Error('initial parser already started'));
    parseState = 'failed';
    const prototype = Parser$1.prototype;
    const writeDescriptor = ownDescriptor(prototype, 'write');
    const endDescriptor = ownDescriptor(prototype, 'end');
    originalWrite = writeDescriptor.value;
    originalEnd = endDescriptor.value;
    originalResume = prototype.resume;
    originalPause = prototype.pause;
    let input;
    let writeChanged = false;
    let endChanged = false;
    try {
      try {
        defineProperty(prototype, 'write', { ...writeDescriptor, value: function (markup) {
          if (initialParser) throw new Error('initial parser duplicate write');
          initialParser = this;
          input = markup;
        } });
        writeChanged = true;
        defineProperty(prototype, 'end', { ...endDescriptor, value: function () {
          if (this !== initialParser) throw new Error('initial parser mismatch');
        } });
        endChanged = true;
        parsedView = parseHTML(source);
      } finally {
        try {
          if (endChanged) defineProperty(prototype, 'end', endDescriptor);
        } finally {
          if (writeChanged) defineProperty(prototype, 'write', writeDescriptor);
        }
      }
      if (initialParser) {
        const tokenizer = initialParser.tokenizer;
        const shouldContinue = tokenizer.shouldContinue.bind(tokenizer);
        tokenizerDescriptor = ownDescriptor(tokenizer, 'shouldContinue');
        defineProperty(tokenizer, 'shouldContinue', { configurable: true, value() {
          if (!shouldContinue()) return false;
          if (tokenizer.index >= checkpoint) {
            originalPause.call(initialParser);
            return false;
          }
          return true;
        } });
        tokenizerHook = true;
        originalWrite.call(initialParser, input);
      }
      parseState = initialParser && !initialParser.tokenizer.running ? 'paused' : 'drained';
      return parseState === 'paused' ? 1 : 0;
    } catch (reason) { failParsing(reason); }
  };
  globalThis.__smallParseResume = () => {
    if (parseState !== 'paused') failParsing(new Error('initial parser has no paused work'));
    parseState = 'failed';
    checkpoint = initialParser.tokenizer.index + 16384;
    try {
      originalResume.call(initialParser);
      parseState = initialParser.tokenizer.running ? 'drained' : 'paused';
      return parseState === 'paused' ? 1 : 0;
    } catch (reason) { failParsing(reason); }
  };
  function completeDocument(document) {
    // LinkeDOM otherwise creates head and body inside the first element of a fragment.
    const root = document.documentElement;
    if (!root) return;
    const explicit = root.localName === 'html';
    const first = root.firstElementChild;
    if (explicit && (first?.localName === 'body' ||
        (first?.localName === 'head' && first.nextElementSibling?.localName === 'body'))) return;
    const nodes = [...(explicit ? root : document).childNodes];
    const html = explicit ? root : document.appendChild(document.createElement('html'));
    const head = nodes.find(node => node.localName === 'head') || document.createElement('head');
    const body = nodes.find(node => node.localName === 'body') || document.createElement('body');
    html.append(head, body);
    let inHead = true;
    for (const node of nodes) {
      if (node.nodeType === 10 || node === head) continue;
      if (node === body) { inHead = false; continue; }
      if (inHead && node.nodeType === 1)
        inHead = ['base', 'link', 'meta', 'title', 'style', 'script', 'template'].includes(node.localName);
      if (node.nodeType === 3 && node.textContent.trim()) inHead = false;
      (inHead ? head : body).appendChild(node);
    }
  }

  globalThis.__smallParseEnd = () => {
    if (parseState !== 'drained') failParsing(new Error('initial parser is not drained'));
    parseState = 'failed';
    try {
      if (initialParser) originalEnd.call(initialParser);
      releaseParser();
      completeDocument(parsedView.document);
      parseState = 'ready';
      return 1;
    } catch (reason) { failParsing(reason); }
  };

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
    const stored = new Map();
    const reserved = new Set(['getItem', 'setItem', 'removeItem', 'clear', 'key', 'length']);
    const touch = () => {
      if (!quota.used) { quota.used = true; errors.push({ category: 'ephemeral_storage_only' }); }
    };
    const dataKey = value => {
      if (typeof value === 'symbol') throw new TypeError('storage symbol key unsupported');
      const key = asString(value);
      if (reserved.has(key)) throw new TypeError('storage API name is reserved');
      return key;
    };
    const setItem = (name, value) => {
      touch();
      const key = dataKey(name);
      const text = asString(value);
      const existing = stored.has(key);
      const proposed = quota.bytes + utf8Bytes(text) - (existing ? utf8Bytes(stored.get(key)) : 0) +
        (existing ? 0 : utf8Bytes(key));
      if ((!existing && quota.keys >= 200) || proposed > 65536) {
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
      clear() { touch(); for (const key of stored.keys()) removeItem(key); },
      key(index) {
        touch();
        const value = asNumber(index);
        const position = finiteNumber(value) ? truncate(value) : 0;
        return [...stored.keys()][position] ?? null;
      }
    };
    for (const [name, method] of entries(methods))
      defineProperty(target, name, { value: method, configurable: true });
    defineProperty(target, 'length', { configurable: true, get() { touch(); return stored.size; } });
    const unsupported = () => { touch(); throw new TypeError('storage mutation unsupported'); };
    const storage = new Proxy(target, {
      get(object, name) {
        touch();
        if (typeof name === 'symbol') throw new TypeError('storage symbol key unsupported');
        return reserved.has(name) ? object[name] : stored.get(name);
      },
      set(object, name, value) { setItem(name, value); return true; },
      deleteProperty(object, name) { removeItem(name); return true; },
      has(object, name) { touch(); return reserved.has(name) || stored.has(dataKey(name)); },
      ownKeys() { touch(); return [...stored.keys()]; },
      getOwnPropertyDescriptor(object, name) {
        touch();
        if (typeof name === 'symbol') throw new TypeError('storage symbol key unsupported');
        if (reserved.has(name)) return ownDescriptor(object, name);
        return stored.has(name) ? { value: stored.get(name), configurable: true, enumerable: true, writable: true } : undefined;
      },
      defineProperty: unsupported, setPrototypeOf: unsupported, preventExtensions: unsupported
    });
    defineProperty(globalThis, property, { configurable: true, get() { touch(); return storage; } });
  }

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

  // LinkeDOM supplies HTMLBaseElement but does not register it or reflect its href.
  class DocumentBase extends HTMLBaseElement {
    constructor(...args) { super(...args); hasBase = true; }
    set href(value) { this.setAttribute('href', asString(value)); }
    get href() {
      const raw = this.getAttribute('href');
      return raw ? anchorURL(raw, route.href).href : route.href;
    }
  }
  registerHTMLClass('base', DocumentBase);
  // LinkeDOM leaves table cells without their class, so a span set by a script would be lost.
  for (const [name, attribute, least, most] of [['colSpan', 'colspan', 1, 1000], ['rowSpan', 'rowspan', 0, 65534]])
    defineProperty(HTMLTableCellElement.prototype, name, {
      configurable: true, enumerable: true, set(value) { this.setAttribute(attribute, asString(value)); },
      get() {
        const value = parseInt(this.getAttribute(attribute), 10);
        return value >= least ? Math.min(value, most) : 1;
      }
    });
  registerHTMLClass('td', HTMLTableCellElement);
  registerHTMLClass('th', HTMLTableCellElement);
  // LinkeDOM keeps empty members on Node.prototype. Libraries call them on any node, so pass each call to the
  // built-in class of that node; a class of the page may override a member and call this one from there.
  const nodeClasses = new Set();
  for (const kind of [...htmlClasses.values(), SVGElement$1, Document$1, DocumentFragment$1, DocumentType$1, Attr$1,
    Text$1, Comment$2, CDATASection$1])
    for (let owner = kind.prototype; owner !== Node$1.prototype; owner = prototypeOf(owner)) nodeClasses.add(owner);
  for (const name of ['childNodes', 'firstChild', 'lastChild', 'nextSibling', 'previousSibling', 'textContent',
    'nodeValue', 'nodeName', 'parentElement', 'isConnected', 'appendChild', 'insertBefore', 'removeChild',
    'replaceChild', 'cloneNode', 'contains', 'normalize']) {
    const base = ownDescriptor(Node$1.prototype, name);
    const members = new Map([...nodeClasses].map(owner => [owner, ownDescriptor(owner, name)]));
    const memberOf = members.get.bind(members);
    const member = node => {
      for (let owner = prototypeOf(node); owner; owner = prototypeOf(owner)) {
        const own = memberOf(owner);
        if (own) return own;
      }
      return base;
    };
    defineProperty(Node$1.prototype, name, base.get
      ? { get() { return applyFunction(member(this).get, this, []); },
          set: base.set && function (value) { applyFunction(member(this).set, this, [value]); } }
      : { value(...args) { return applyFunction(member(this).value, this, args); } });
  }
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
    const [, scheme, authority = '', pathname, search = '', hash = ''] =
      /^([a-z][a-z0-9+.-]*:)(\/\/[^/?#]*)?([^?#]*)(\?[^#]*)?(#.*)?$/is.exec(trimText(text)) ?? [];
    if (!scheme || /^https?:$/i.test(scheme)) return null;
    const protocol = scheme.toLowerCase(), host = authority.slice(2);
    return { protocol, authority, host, hostname: host.replace(/:\d*$/, ''), port: /:(\d+)$/.exec(host)?.[1] ?? '',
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

  class Headers {
    #values = new Map();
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
      this.method = String(options.method ?? from.method ?? 'GET').toUpperCase();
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
      return new Response({ status: this.status, url: this.url, headers: Object.fromEntries(this.headers),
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
    const id = nextId++;
    return new NativePromise((resolve, reject) => {
      if (options.signal?.aborted) { reject(options.signal.reason); return; }
      const hidden = options.mode === 'no-cors';
      // No script may read such an answer from another site, so no text depends on it and nothing is sent.
      if (hidden && foreignOrigin(input)) {
        resolve(new Response({ status: 0, url: '', headers: {}, body: '', redirected: false })); return;
      }
      const request = { id, ...base, url: asString(input), method: String(options.method || 'GET').toUpperCase(),
        headers: Object.fromEntries(new Headers(options.headers)), mode: hidden ? 'same-origin' : options.mode || 'cors',
        credentials: options.credentials || 'same-origin', redirect: options.redirect || 'follow' };
      request.body_present = options.body !== undefined && options.body !== null;
      if (request.method === 'POST') {
        if (xhr === null || !request.body_present || typeof options.body !== 'string' || !searchBodyAllowed(options.body)) {
          errors.push({ category: 'request_options_unsupported' });
          reject(error('TypeError', 'request_options_unsupported')); return;
        }
        request.body = options.body;
        request.xhr = true;
        request.with_credentials = xhr.with_credentials;
        request.headers_conflict = xhr.headers_conflict;
      }
      pending.set(id, { resolve, reject });
      options.signal?.addEventListener('abort', () => {
        const state = pending.get(id);
        if (!state) return;
        pending.delete(id);
        state.reject(options.signal.reason);
      }, { once: true });
      requests.push(request);
    });
  }

  function setTimer(callback, delay = 0, repeat = false, args = [], frame = false) {
    if (typeof callback !== 'function') throw new TypeError('string timers unsupported');
    if (timers.size >= 200) { pageLimit ||= 'timers'; throw new RangeError('timer count exceeded'); }
    const id = nextId++;
    const milliseconds = Math.max(0, Math.min(2147483647, Number(delay) || 0));
    const targets = [];
    if (writePattern && !repeat && !frame && !currentScript?.hasAttribute('src')) {
      const source = functionSource(callback);
      if (currentScript && scriptTargets && hasOwn(scriptTargets, source))
        targets.push(scriptTargets[source]);
      writePattern.lastIndex = 0;
      let match;
      while (targets.length < contentTargets.size && (match = executePattern(writePattern, source))) {
        if (!match[1] || (match[4] === 'innerHTML' && !match[5])) continue;
        const selector = match[1] === 'getElementById' ? '#' + match[3] : match[3];
        if (contentTargets.has(selector) && !targets.includes(selector)) targets.push(selector);
      }
    }
    timers.set(id, { callback, args, delay: milliseconds, due: clock + milliseconds, repeat, frame, targets });
    return id;
  }

  // Text and bytes. Only UTF-8 is known, as every response reaches the page as UTF-8 text.
  class TextEncoder {
    get encoding() { return 'utf-8'; }
    encode(text = '') {
      return Uint8Array.from(unescape(encodeURL(asString(text).toWellFormed())), letter => letter.charCodeAt(0));
    }
  }
  class TextDecoder {
    #left = 0; #code = 0; #low = 0x80; #high = 0xbf; #started = false;
    constructor(label = 'utf-8', { fatal = false, ignoreBOM = false } = {}) {
      if (!/^\s*(?:utf-?8|unicode-1-1-utf-8)\s*$/i.test(label)) throw new RangeError('only UTF-8 supported');
      this.encoding = 'utf-8';
      this.fatal = !!fatal;
      this.ignoreBOM = !!ignoreBOM;
    }
    decode(input = new Uint8Array(), { stream = false } = {}) {
      const bytes = ArrayBuffer.isView(input) ? new Uint8Array(input.buffer, input.byteOffset, input.byteLength)
        : new Uint8Array(input);
      const parts = [];
      const add = code => {
        if (this.#started || code !== 0xfeff || this.ignoreBOM) parts.push(String.fromCodePoint(code));
        this.#started = true;
      };
      const reset = () => { this.#left = 0; this.#low = 0x80; this.#high = 0xbf; };
      const bad = () => {
        reset();
        if (this.fatal) { this.#started = false; throw new NativeTypeError('invalid UTF-8 text'); }
        add(0xfffd);
      };
      for (let index = 0; index < bytes.length; index++) {
        const byte = bytes[index];
        if (this.#left) {
          if (byte < this.#low || byte > this.#high) { bad(); index--; continue; }
          this.#low = 0x80;
          this.#high = 0xbf;
          this.#code = this.#code << 6 | byte & 0x3f;
          if (!--this.#left) add(this.#code);
        } else if (byte < 0x80) add(byte);
        else if (byte < 0xc2 || byte > 0xf4) bad();
        else {
          // The first byte sets the length; four of them also narrow the second byte.
          this.#left = byte < 0xe0 ? 1 : byte < 0xf0 ? 2 : 3;
          this.#code = byte & 0x3f >> this.#left;
          this.#low = { 0xe0: 0xa0, 0xf0: 0x90 }[byte] ?? 0x80;
          this.#high = { 0xed: 0x9f, 0xf4: 0x8f }[byte] ?? 0xbf;
        }
      }
      if (!stream) {
        if (this.#left) bad();
        this.#started = false;
      }
      return parts.join('');
    }
  }

  function structuredClone(value) {
    const seen = new Map();
    const copy = item => {
      if (typeof item === 'function' || typeof item === 'symbol' || item instanceof DOMEventTarget)
        throw error('DataCloneError', 'value cannot be cloned');
      if (item === null || typeof item !== 'object') return item;
      if (seen.has(item)) return seen.get(item);
      const keep = result => { seen.set(item, result); return result; };
      if (item instanceof asDate) return keep(new asDate(timeOf(item)));
      if (item instanceof RegExp) return keep(new RegExp(item.source, item.flags));
      if (item instanceof ArrayBuffer) return keep(item.slice(0));
      if (ArrayBuffer.isView(item))
        return keep(new item.constructor(copy(item.buffer), item.byteOffset, item.length ?? item.byteLength));
      if (item instanceof Error) return keep(error(item.name, item.message));
      if (item instanceof Map) {
        const result = keep(new Map());
        for (const [key, child] of item) result.set(copy(key), copy(child));
        return result;
      }
      if (item instanceof Set) {
        const result = keep(new Set());
        for (const child of item) result.add(copy(child));
        return result;
      }
      const result = keep(isArray(item) ? new Array(item.length) : {});
      for (const [key, child] of entries(item))
        defineProperty(result, key, { value: copy(child), configurable: true, enumerable: true, writable: true });
      return result;
    };
    return copy(value);
  }

  // Deliver messages as jobs, so that a framework working in many small steps does not use up its 200 timers.
  class MessagePort extends DOMEventTarget {
    #peer = null; #waiting = []; #handler = null;
    static connect(one, two) { one.#peer = two; two.#peer = one; }
    get onmessage() { return this.#handler; }
    set onmessage(value) { this.#handler = typeof value === 'function' ? value : null; this.start(); }
    postMessage(data) {
      const event = new pageEvent('message');
      event.data = structuredClone(data);
      const peer = this.#peer;
      if (peer?.#waiting) peer.#waiting.push(event);
      else peer?.#deliver(event);
    }
    start() {
      const waiting = this.#waiting ?? [];
      this.#waiting = null;
      for (const event of waiting) this.#deliver(event);
    }
    close() { if (this.#peer) this.#peer.#peer = null; this.#peer = null; }
    #deliver(event) {
      promiseThen(promiseResolve(), () => {
        try { this.dispatchEvent(event); this.#handler?.(event); } catch (reason) { errors.push(String(reason)); }
      });
    }
  }
  class MessageChannel {
    port1 = new MessagePort();
    port2 = new MessagePort();
    constructor() { MessagePort.connect(this.port1, this.port2); }
  }

  // Styles are never applied, so a sheet only keeps its rules.
  class CSSStyleSheet {
    cssRules = [];
    insertRule(rule, index = 0) { this.cssRules.splice(index, 0, { cssText: String(rule) }); return index; }
    deleteRule(index) { this.cssRules.splice(index, 1); }
    replaceSync() { this.cssRules = []; }
    replace() { this.replaceSync(); return promiseResolve(this); }
  }
  // No layout exists, so no size ever changes.
  class ResizeObserver {
    constructor(callback) { if (typeof callback !== 'function') throw new NativeTypeError('observer callback required'); }
    observe() {}
    unobserve() {}
    disconnect() {}
  }

  // Without a layout every connected, visible target counts as in view, once per element. A feed that watches each new
  // last row would still load up to the request limit and lose the page, so later rounds stop and the receipt says so.
  const reported = new WeakSet();
  let watched = [], viewRounds = 0;
  function reportViews() {
    const batch = watched.filter(([, target]) => target.isConnected && !concealed(target));
    watched = [];
    if (batch.length && ++viewRounds > 5) {
      if (viewRounds === 6) errors.push({ category: 'scroll_loading_limited' });
      return;
    }
    const lists = new Map();
    for (const [observer, target] of batch) {
      reported.add(target);
      const area = target.getBoundingClientRect();
      if (!lists.has(observer)) lists.set(observer, []);
      lists.get(observer).push({ target, isIntersecting: true, intersectionRatio: 1, time: clock, rootBounds: null,
        boundingClientRect: area, intersectionRect: area });
    }
    for (const [observer, list] of lists) {
      try { observer.callback(list, observer); } catch (reason) { errors.push(String(reason)); }
    }
  }
  class IntersectionObserver {
    constructor(callback, { root = null, rootMargin = '0px', threshold = 0 } = {}) {
      if (typeof callback !== 'function') throw new NativeTypeError('observer callback required');
      this.callback = callback;
      this.root = root;
      this.rootMargin = rootMargin;
      this.thresholds = [threshold].flat();
    }
    observe(target) {
      if (reported.has(target)) return;
      if (!watched.length) setTimer(reportViews);
      watched.push([this, target]);
    }
    unobserve(target) { watched = watched.filter(([observer, node]) => observer !== this || node !== target); }
    disconnect() { watched = watched.filter(([observer]) => observer !== this); }
    takeRecords() { return []; }
  }

  // A repeatable sequence, so that the same page gives the same output. Never use it for a secret.
  let randomState = 0x2545f491;
  const randomByte = () => {
    randomState ^= randomState << 13;
    randomState ^= randomState >>> 17;
    randomState ^= randomState << 5;
    return randomState & 255;
  };
  const crypto = {
    getRandomValues(target) {
      const bytes = new Uint8Array(target.buffer, target.byteOffset, target.byteLength);
      if (bytes.length > 65536) throw error('QuotaExceededError', 'too many random bytes');
      for (let index = 0; index < bytes.length; index++) bytes[index] = randomByte();
      return target;
    },
    randomUUID() {
      return '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, digit =>
        (digit ^ randomByte() & 15 >> digit / 4).toString(16));
    }
  };

  // English formats in UTC. Any other language, time zone or option throws, because a guess could change what a number
  // or a date says.
  const formatKind = (name, choices, build) => {
    const kind = function (locales, options) {
      if (!new.target) return new kind(locales, options);
      const locale = isArray(locales) ? locales[0] : locales;
      if (locale !== undefined && !/^en(?:-US)?$/i.test(locale)) throw new RangeError('only English formats supported');
      const given = {};
      for (const [key, value] of entries(options ?? {})) {
        if (value === undefined) continue;
        if (!choices[key]?.includes(value)) throw new RangeError('format option unsupported');
        given[key] = value;
      }
      this.resolvedOptions = () => ({ locale: 'en-US', numberingSystem: 'latn', calendar: 'gregory', timeZone: 'UTC', ...given });
      build(this, given);
    };
    defineProperty(kind, 'name', { value: name });
    return kind;
  };
  const digitCounts = Array.from({ length: 21 }, (_, count) => count);
  const NumberFormat = formatKind('NumberFormat', { style: ['decimal'], notation: ['standard'], useGrouping: [true, false],
    minimumFractionDigits: digitCounts, maximumFractionDigits: digitCounts }, (own, given) => {
    const least = given.minimumFractionDigits ?? 0;
    const most = given.maximumFractionDigits ?? Math.max(least, 3);
    if (least > most) throw new RangeError('fraction digits contradict each other');
    own.format = value => {
      const number = typeof value === 'bigint' ? value : asNumber(value);
      const sign = number < 0 || Object.is(number, -0) ? '-' : '';
      // Round the shortest decimal text half up, as ICU does; toFixed rounds the binary value.
      const text = /^(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(asString(number).replace(/^-/, ''));
      if (!text) return Number.isNaN(number) ? 'NaN' : sign + '\u221e';
      const [, whole, part = '', exponent = 0] = text;
      const extra = BigInt(part.length - exponent - most);
      let digits = BigInt(whole + part);
      if (extra > 0n) digits = (digits + 10n ** extra / 2n) / 10n ** extra;
      else digits *= 10n ** -extra;
      const all = asString(digits).padStart(most + 1, '0');
      const integer = all.slice(0, all.length - most), fraction = all.slice(all.length - most);
      const kept = fraction.slice(0, least) + fraction.slice(least).replace(/0+$/, '');
      return sign + (given.useGrouping === false ? integer : integer.replace(/\B(?=(\d{3})+$)/g, ',')) + (kept && '.' + kept);
    };
  });
  const monthNames = 'January February March April May June July August September October November December'.split(' ');
  const dayNames = 'Sunday Monday Tuesday Wednesday Thursday Friday Saturday'.split(' ');
  const width = ['numeric', '2-digit'];
  const DateTimeFormat = formatKind('DateTimeFormat', { weekday: ['short', 'long'], year: width, day: width, hour: width,
    month: [...width, 'short', 'long'], minute: width, second: width, hour12: [true, false], hourCycle: ['h12', 'h23'],
    timeZone: ['UTC'], timeZoneName: ['short'], dateStyle: ['short', 'medium', 'long', 'full'],
    timeStyle: ['short', 'medium'] }, (own, given) => {
    const { dateStyle, timeStyle } = given;
    let fields = { ...given };
    if (dateStyle) Object.assign(fields, { year: dateStyle === 'short' ? '2-digit' : 'numeric', day: 'numeric',
      month: { short: 'numeric', medium: 'short' }[dateStyle] ?? 'long', weekday: dateStyle === 'full' ? 'long' : undefined });
    if (timeStyle) Object.assign(fields, { hour: 'numeric', minute: 'numeric', second: timeStyle === 'medium' ? 'numeric' : undefined });
    if (!['weekday', 'year', 'month', 'day', 'hour', 'minute', 'second'].some(name => fields[name]))
      fields = { ...fields, year: 'numeric', month: 'numeric', day: 'numeric' };
    if ((fields.weekday || fields.year) && fields.day && !fields.month ||
        fields.weekday && !fields.day && (fields.month || fields.year) ||
        fields.minute && !fields.hour || fields.second && !fields.minute)
      throw new RangeError('date field combination unsupported');
    const two = value => asString(value).padStart(2, '0');
    const sized = (name, value) => fields[name] && (fields[name] === '2-digit' ? two(value % 100) : asString(value));
    const cut = (name, text) => fields[name] === 'short' ? text.slice(0, 3) : text;
    own.format = (value = born + readClock()) => {
      const date = new asDate(value);
      const [hour, words] = [date.getUTCHours(), ['short', 'long'].includes(fields.month)];
      if (Number.isNaN(hour)) throw new RangeError('invalid date');
      const year = sized('year', date.getUTCFullYear()), day = sized('day', date.getUTCDate());
      const month = words ? cut('month', monthNames[date.getUTCMonth()]) : sized('month', date.getUTCMonth() + 1);
      const calendar = words ? [[month, day].filter(Boolean).join(' '), year].filter(Boolean).join(day ? ', ' : ' ')
        : [month, day, year].filter(Boolean).join('/');
      const weekday = fields.weekday && cut('weekday', dayNames[date.getUTCDay()]);
      const half = !(fields.hour12 === false || fields.hour12 === undefined && fields.hourCycle === 'h23');
      const shown = half ? hour % 12 || 12 : hour;
      const clockTime = fields.hour && [fields.hour === '2-digit' || !half ? two(shown) : shown,
        fields.minute && two(date.getUTCMinutes()), fields.second && two(date.getUTCSeconds())].filter(Boolean).join(':') +
        (half ? hour < 12 ? ' AM' : ' PM' : '');
      const time = [clockTime, fields.timeZoneName && 'UTC'].filter(Boolean).join(' ');
      const close = !calendar && !fields.timeZoneName && (half || fields.minute);  // `Wed 12:05 AM`, but `Wed, 00`
      return [[weekday, calendar].filter(Boolean).join(', '), time].filter(Boolean)
        .join(fields.month === 'long' ? ' at ' : close ? ' ' : ', ');
    };
  });
  const Collator = formatKind('Collator', { numeric: [true, false], sensitivity: ['base', 'variant'], usage: ['sort', 'search'] },
    (own, given) => {
      const plain = text => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
      const order = (one, two) => one < two ? -1 : +(one > two);
      const runs = text => given.numeric ? text.match(/\d+|\D+/g) ?? [] : [text];
      own.compare = (one, two) => {
        [one, two] = [asString(one), asString(two)];
        const [left, right] = [runs(plain(one)), runs(plain(two))];
        for (let index = 0; index < left.length && index < right.length; index++) {
          const numbers = given.numeric && /^\d/.test(left[index]) && /^\d/.test(right[index]);
          const found = numbers ? order(BigInt(left[index]), BigInt(right[index])) : order(left[index], right[index]);
          if (found) return found;
        }
        const rest = order(left.length, right.length);
        if (rest || given.sensitivity === 'base') return rest;
        // Accents count before case, and small letters come first.
        return order(one.normalize('NFD').toLowerCase(), two.normalize('NFD').toLowerCase()) || order(two, one);
      };
    });

  // Charts draw into this; nothing of a canvas reaches the output.
  const drawings = new WeakMap();
  const drawing = canvas => {
    const context = { canvas };
    for (const name of ['arc', 'arcTo', 'beginPath', 'bezierCurveTo', 'clearRect', 'clip', 'closePath', 'drawImage',
      'ellipse', 'fill', 'fillRect', 'fillText', 'lineTo', 'moveTo', 'putImageData', 'quadraticCurveTo', 'rect',
      'resetTransform', 'restore', 'rotate', 'roundRect', 'save', 'scale', 'setLineDash', 'setTransform', 'stroke',
      'strokeRect', 'strokeText', 'transform', 'translate']) context[name] = () => {};
    for (const name of ['createLinearGradient', 'createRadialGradient', 'createConicGradient', 'createPattern'])
      context[name] = () => ({ addColorStop() {}, setTransform() {} });
    const image = (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) });
    return Object.assign(context, {
      createImageData: image, getImageData: (left, top, width, height) => image(width, height), getLineDash: () => [],
      isPointInPath: () => false, isPointInStroke: () => false,
      measureText: () => ({ width: 0, actualBoundingBoxAscent: 0, actualBoundingBoxDescent: 0,
        actualBoundingBoxLeft: 0, actualBoundingBoxRight: 0, fontBoundingBoxAscent: 0, fontBoundingBoxDescent: 0 })
    });
  };

  // Names that stopped sampled pages. No name here applies styles, computes a layout or asks the host for anything.
  function installNames(view) {
    const expose = (name, value) => defineProperty(hostGlobal, name, { value, configurable: true, writable: true });
    // LinkeDOM offers these classes only as members of window.
    for (const name of [...ownKeys(globalExports), 'DOMParser', 'Image'])
      if (!(name in hostGlobal)) expose(name, view[name]);
    expose('Intl', { NumberFormat, DateTimeFormat, Collator });
    const plainNumber = Number.prototype.toLocaleString;
    Number.prototype.toLocaleString = function (locales, options) {
      // The engine ignores both arguments. Keep its plain digits where the English format does not apply.
      try { return new NumberFormat(locales, options).format(this); } catch { return applyFunction(plainNumber, this, []); }
    };
    // LinkeDOM gives every SVG element one class, so no element is an instance of this one.
    expose('SVGAElement', class SVGAElement {});
    for (const [name, value] of entries({ TextEncoder, TextDecoder, structuredClone, AbortSignal, AbortController, Request,
      MessageChannel, MessagePort, Storage, CSSStyleSheet, IntersectionObserver, ResizeObserver,
      crypto })) expose(name, value);
    pageDocument.adoptedStyleSheets = [];
    pseudos['popover-open'] = () => false;  // The selector library throws on this name.
    const implementation = {
      hasFeature: () => true,
      createHTMLDocument(title) {
        const made = new DOMParser().parseFromString('...', 'text/html');
        if (title !== undefined) made.title = asString(title);
        return made;
      }
    };
    defineProperty(Document$1.prototype, 'implementation', { configurable: true, enumerable: true, get: () => implementation });
    const zero = { configurable: true, enumerable: true, get: () => 0 };
    for (const name of ['scrollX', 'scrollY', 'pageXOffset', 'pageYOffset']) defineProperty(hostGlobal, name, zero);
    for (const name of ['offsetWidth', 'offsetHeight', 'offsetTop', 'offsetLeft', 'clientWidth', 'clientHeight',
      'clientTop', 'clientLeft', 'scrollWidth', 'scrollHeight']) defineProperty(Element$1.prototype, name, zero);
    for (const name of ['scrollTop', 'scrollLeft']) defineProperty(Element$1.prototype, name, { ...zero, set() {} });
    for (const name of ['scroll', 'scrollTo', 'scrollBy']) {
      expose(name, () => {});
      Element$1.prototype[name] = () => {};
    }
    Element$1.prototype.scrollIntoView = () => {};
    Element$1.prototype.getClientRects = () => [];
    HTMLCanvasElement.prototype.getContext = function (type) {
      if (type !== '2d') return null;
      if (!drawings.has(this)) drawings.set(this, drawing(this));
      return drawings.get(this);
    };
  }

  globalThis.__smallBoot = (url, locationJSON, targetsJSON, pattern) => {
    if (parseState !== 'ready') failParsing(new Error('initial parser view is not ready'));
    const view = parsedView;
    parsedView = undefined;
    const storageQuota = { bytes: 0, keys: 0, used: false };
    installStorage('localStorage', storageQuota);
    installStorage('sessionStorage', storageQuota);
    globalThis.window = globalThis.self = view;
    globalThis.document = view.document;
    Object.defineProperty(view.document, 'currentScript', { get: () => currentScript ?? null });
    Object.defineProperty(view.document, 'cookie', { get: () => '', set() {} });
    const silent = () => {};
    globalThis.console = { log: silent, info: silent, warn: silent, error: silent, debug: silent };
    globalThis.URL = URL;
    globalThis.URLSearchParams = URLSearchParams;
    pageDocument = view.document;
    pageWindow = view;
    const htmlConstructor = view.HTMLElement;
    const htmlInstance = Function.call.bind(Function.prototype[Symbol.hasInstance]);
    const innerText = ownDescriptor(Element$1.prototype, 'innerText');
    const createFragment = Function.call.bind(pageDocument.createDocumentFragment);
    const createText = Function.call.bind(pageDocument.createTextNode);
    const createElement = Function.call.bind(pageDocument.createElement);
    const appendChild = Function.call.bind(ParentNode.prototype.appendChild);
    const replaceChildren = Function.call.bind(ParentNode.prototype.replaceChildren);
    const sliceText = Function.call.bind(String.prototype.slice);
    defineProperty(htmlConstructor.prototype, 'innerText', {
      configurable: true, enumerable: innerText.enumerable, get: innerText.get,
      set(value) {
        if (!htmlInstance(htmlConstructor, this)) throw new NativeTypeError('innerText requires an HTML element');
        if (typeof value === 'symbol') throw new NativeTypeError('innerText symbol unsupported');
        const text = value === null ? '' : asString(value);
        const document = this.ownerDocument;
        const fragment = createFragment(document);
        let start = 0;
        for (let index = 0; index < text.length; index++) {
          const code = charCodeAt(text, index);
          if (code !== 10 && code !== 13) continue;
          if (index > start) appendChild(fragment, createText(document, sliceText(text, start, index)));
          appendChild(fragment, createElement(document, 'br'));
          if (code === 13 && charCodeAt(text, index + 1) === 10) index++;
          start = index + 1;
        }
        if (start < text.length) appendChild(fragment, createText(document, sliceText(text, start)));
        replaceChildren(this, fragment);
      }
    });
    const descendants = Function.call.bind(ParentNode.prototype.querySelectorAll);
    const documentDescendants = Function.call.bind(view.Document.prototype.querySelectorAll);
    const namedElements = Function.call.bind(ParentNode.prototype.getElementsByTagName);
    ParentNode.prototype.getElementsByTagName = function (name) {
      if (name !== '*') return namedElements(this, name);
      return this.nodeType === 9 ? documentDescendants(this, '*') : descendants(this, '*');
    };
    snapshot = pageDocument.toString.bind(pageDocument);
    queryAll = pageDocument.querySelectorAll.bind(pageDocument);
    queryOne = pageDocument.querySelector.bind(pageDocument);
    // The parent already corroborated each initial loading label against its section.
    contentTargets = new Map();
    for (const selector of targetsJSON ? parse(targetsJSON) : []) {
      const node = queryOne(selector);
      if (node) contentTargets.set(selector, { node, label: node.textContent.trim() });
    }
    if (contentTargets.size) writePattern = new RegExp(pattern, 'g');
    pageEvent = view.Event;
    dispatchWindow = view.dispatchEvent.bind(view);
    for (const key of ['HTMLElement', 'customElements', 'Event', 'CustomEvent', 'EventTarget', 'Node', 'MutationObserver',
                       'Document', 'Element', 'addEventListener', 'removeEventListener', 'dispatchEvent'])
      globalThis[key] = view[key];
    let windowName = '';
    defineProperty(hostGlobal, 'name', {
      configurable: true, enumerable: true, get() { return windowName; }, set(value) { windowName = `${value}`; }
    });
    Object.defineProperty(document, 'readyState', { value: 'loading', writable: true });
    defineProperty(pageDocument, 'hidden', { value: false });
    defineProperty(pageDocument, 'visibilityState', { value: 'visible' });
    // Keep handler assignments in listener order even when a page replaces the callback.
    for (const [target, type] of [[pageDocument, 'readystatechange'], [pageWindow, 'load'], [pageWindow, 'hashchange']]) {
      let handler = null;
      const invoke = event => handler.call(target, event);
      defineProperty(target, 'on' + type, {
        configurable: true, enumerable: true, get: () => handler,
        set(value) {
          const next = typeof value === 'function' ? value : null;
          if (!handler && next) target.addEventListener(type, invoke);
          if (handler && !next) target.removeEventListener(type, invoke);
          handler = next;
        }
      });
    }
    installHistory(parse(locationJSON));
    const anchorPrototype = view.HTMLAnchorElement.prototype;
    const href = Object.getOwnPropertyDescriptor(anchorPrototype, 'href');
    const readHref = element => stringAttribute.get(element, 'href').trim();
    Object.defineProperty(anchorPrototype, 'href', {
      configurable: true, get() { const raw = readHref(this); return raw ? anchorURL(raw).href : ''; }, set: href.set
    });
    for (const component of ['protocol', 'host', 'hostname', 'port', 'pathname', 'search', 'hash'])
      Object.defineProperty(anchorPrototype, component, { configurable: true, get() { return anchorURL(readHref(this))[component]; } });
    globalThis.getComputedStyle = element => {
      if (!element || element.nodeType !== 1) throw new TypeError('inline style requires an element');
      if (!inlineStyleUsed) { inlineStyleUsed = true; errors.push({ category: 'inline_style_only' }); }
      const read = element.style.getPropertyValue.bind(element.style);
      return new Proxy(Object.freeze({ getPropertyValue: name => read(String(name)) || '' }), {
        get(target, name) {
          if (name === 'getPropertyValue') return target.getPropertyValue;
          if (typeof name !== 'string') return undefined;
          return read(name === 'cssFloat' ? 'float' : name.replace(/[A-Z]/g, letter => '-' + letter.toLowerCase())) || '';
        }, set() { return false; }
      });
    };
    // A beacon has no answer, so none is sent and the page goes on.
    globalThis.navigator = { userAgent: 'brewdoc QuickJS-ng', language: 'en-US', cookieEnabled: false, sendBeacon: () => true };
    globalThis.innerWidth = 1024;
    if (pageDocument.documentElement)
      defineProperty(pageDocument.documentElement, 'clientWidth', { get: () => hostGlobal.innerWidth });
    globalThis.matchMedia = query => {
      const media = asString(query).trim().toLowerCase();
      const width = /^(?:(?:screen|all)\s+and\s*)?\(\s*(min|max)-width\s*:\s*([0-9]{1,6})px\s*\)$/.exec(media);
      const result = new view.EventTarget();
      result.media = media;
      defineProperty(result, 'matches', { get() {
        if (!width) return media === '' || media === 'screen' || media === 'all';
        return width[1] === 'min' ? hostGlobal.innerWidth >= +width[2] : hostGlobal.innerWidth <= +width[2];
      } });
      result.addListener = listener => result.addEventListener('change', listener);
      result.removeListener = listener => result.removeEventListener('change', listener);
      return result;
    };
    pageDocument.write = (...parts) => {
      if (!currentScript) throw new Error('document.write outside initial classic script unsupported');
      writeBuffer += parts.join('');
      if (writeBuffer.length > 8 * 1048576) { violation = true; throw new RangeError('document.write byte bound'); }
    };
    pageDocument.writeln = (...parts) => pageDocument.write(...parts, '\n');
    globalThis.fetch = (input, options) => fetch(input, options);
    globalThis.Headers = Headers;
    globalThis.Response = Response;
    globalThis.queueMicrotask = callback => promiseThen(promiseResolve(), callback);
    globalThis.setTimeout = (callback, delay, ...args) => setTimer(callback, delay, false, args);
    globalThis.setInterval = (callback, delay, ...args) => setTimer(callback, delay, true, args);
    globalThis.clearTimeout = id => timers.delete(id);
    globalThis.clearInterval = globalThis.clearTimeout;
    // Frames are due at once so one always runs on the next pump pass, which never waits for them.
    globalThis.requestAnimationFrame = callback => setTimer(callback, 0, false, [clock], true);
    globalThis.cancelAnimationFrame = globalThis.clearTimeout;
    const pageDate = function Date(...args) {
      const given = args.length ? args : [born + readClock()];
      return new.target ? construct(asDate, given, new.target) : asString(new asDate(born + readClock()));
    };
    defineProperty(pageDate, 'prototype', { value: asDate.prototype });
    defineProperty(asDate.prototype, 'constructor', { value: pageDate });
    for (const [name, value] of entries({ now: () => truncate(born + readClock()), parse: asDate.parse, UTC: asDate.UTC }))
      defineProperty(pageDate, name, { configurable: true, writable: true, value });
    defineProperty(hostGlobal, 'Date', { configurable: true, writable: true, value: pageDate });
    defineProperty(hostGlobal, 'performance', { configurable: true, writable: true, value: { now: readClock, timeOrigin: born } });
    globalThis.requestIdleCallback = callback => {
      if (typeof callback !== 'function') throw new NativeTypeError('idle callback required');
      return setTimer(() => {
        const end = clock + 50;
        callback({ didTimeout: false, timeRemaining: () => Math.max(0, end - readClock()) });
      });
    };
    globalThis.cancelIdleCallback = globalThis.clearTimeout;
    globalThis.XMLHttpRequest = class extends EventTarget {
      #headersConflict = false;
      #url;
      #base;
      constructor() {
        super(); this.readyState = 0; this.status = 0; this.responseType = ''; this.headers = {};
        this.responseText = ''; this.response = ''; this.responseURL = ''; this.timeout = 0;
        this.withCredentials = false;
      }
      emit(type) {
        const event = new pageEvent(type);
        try {
          this.dispatchEvent(event);
          if (typeof this['on' + type] === 'function') this['on' + type](event);
        } catch (reason) { errors.push(String(reason)); }
      }
      change(state) { this.readyState = state; this.emit('readystatechange'); }
      open(method, url, asynchronous = true) {
        if (!asynchronous) throw new TypeError('synchronous XHR unsupported');
        this.method = method;
        this.#url = asString(url);
        this.#base = requestBase();
        this.change(1);
      }
      setRequestHeader(name, value) {
        if (this.readyState !== 1) throw new Error('XHR not opened');
        if (entries(this.headers).some(([key]) => key.toLowerCase() === String(name).toLowerCase()))
          this.#headersConflict = true;
        this.headers[name] = value;
      }
      getResponseHeader(name) { return this.responseHeaders?.get(name) ?? null; }
      getAllResponseHeaders() {
        return this.responseHeaders ? [...this.responseHeaders.entries()].map(([name, value]) => name + ': ' + value + '\r\n').join('') : '';
      }
      send(body = null) {
        if (this.readyState !== 1) throw new TypeError('XHR not opened');
        const post = String(this.method).toUpperCase() === 'POST';
        const credentials = this.withCredentials;
        if (post && (typeof body !== 'string' || credentials !== false)) {
          errors.push({ category: 'request_options_unsupported' });
          throw new TypeError('request_options_unsupported');
        }
        if (!post && body !== null) throw new TypeError('only opened bodyless XHR supported');
        if (post && entries(this.headers).some(([, value]) => typeof value !== 'string')) {
          errors.push({ category: 'request_headers_unsupported' });
          throw new TypeError('request_headers_unsupported');
        }
        if (!['', 'text', 'json'].includes(this.responseType)) throw new TypeError('XHR responseType unsupported');
        this.controller = new AbortController();
        const timeout = this.timeout > 0 ? setTimeout(() => { this.timedOut = true; this.abort(); }, this.timeout) : null;
        const responseText = promiseThen(
          fetch(this.#url, { method: this.method, headers: this.headers, signal: this.controller.signal,
            ...(post ? { body } : {}) }, post ? { with_credentials: credentials,
              headers_conflict: this.#headersConflict } : null, this.#base), response => {
            this.status = response.status; this.responseURL = response.url;
            this.responseHeaders = response.headers; this.change(2);
            return response.text();
          });
        const loaded = promiseThen(responseText, text => {
            this.change(3); this.responseText = text;
            this.response = this.responseType === 'json' ? parse(text) : text;
            this.change(4); this.emit('load'); this.emit('loadend');
          });
        promiseFinally(promiseCatch(loaded, reason => {
            this.status = 0; this.change(4);
            this.emit(this.timedOut ? 'timeout' : reason.name === 'AbortError' ? 'abort' : 'error');
            this.emit('loadend');
          }), () => clearTimeout(timeout));
      }
      abort() { this.controller?.abort(); }
    };
    installNames(view);
    installPromises();
    const kinds = [Object, Array, Map, Set, WeakSet, NativePromise, Function];
    for (const owner of [...kinds.map(kind => kind.prototype), ...kinds, Promise, JSON, DocumentBase.prototype])
      protect(owner);
    for (const iterable of [[], new Map(), new Set(), ''])
      protectChain(prototypeOf(iterable[Symbol.iterator]()));
    for (const name of ['Node', 'Element', 'Document', 'HTMLElement', 'HTMLScriptElement', 'HTMLAnchorElement',
      'Text', 'Comment', 'DocumentType']) {
      protectChain(view[name]?.prototype);
    }
    captureSnapshotDependencies();
    parseState = 'bound';
  };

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
    try { node.dispatchEvent(new pageEvent(type)); } catch (reason) { errors.push(String(reason)); }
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
    try { timer.callback(...args); } catch (reason) { errors.push(String(reason)); }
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
  globalThis.__smallTrackModule = value => {
    pendingModules++;
    promiseThen(promiseResolve(value), () => { pendingModules--; }, reason => {
      pendingModules--; errors.push(String(reason));
    });
  };
  globalThis.__smallModules = () => pendingModules;
  const readyState = state => {
    pageDocument.readyState = state;
    try { pageDocument.dispatchEvent(new pageEvent('readystatechange')); }
    catch (reason) { errors.push(String(reason)); }
  };
  globalThis.__smallReady = () => {
    readyState('interactive');
    try { pageDocument.dispatchEvent(new pageEvent('DOMContentLoaded', { bubbles: true })); }
    catch (reason) { errors.push(String(reason)); }
  };
  globalThis.__smallLoaded = () => {
    readyState('complete');
    try { dispatchWindow(new pageEvent('load')); } catch (reason) { errors.push(String(reason)); }
  };
})();
