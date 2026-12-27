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
