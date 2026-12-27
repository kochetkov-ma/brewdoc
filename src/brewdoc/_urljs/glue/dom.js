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
  // Events run on saved references, so a changed built-in cannot stop them or add errors to the record.
  const listenersOf = target => {
    let found = weakGet(wm, target);
    if (!found) weakSet(wm, target, found = new Map());
    return found;
  };
  function addListener(type, listener, options) {
    const known = listenersOf(this ?? hostGlobal);
    if (!mapHas(known, type)) mapSet(known, type, new Map());
    mapSet(mapGet(known, type), listener, options);
  }
  function removeListener(type, listener) {
    const known = listenersOf(this ?? hostGlobal), listeners = mapGet(known, type);
    if (listeners && mapDelete(listeners, listener) && !mapSize(listeners)) mapDelete(known, type);
  }
  function sendEvent(event) {
    const target = this ?? hostGlobal, path = hostList();
    event.eventPhase = 1;
    for (let node = target; node; node = event.bubbles && node !== hostGlobal && node._getParent?.()) path.push(node);
    const shown = [];  // `composedPath` reads this.
    for (let index = 0; index < path.length; index++) setOwn(shown, index, { currentTarget: path[index], target });
    event._path = shown;
    for (let index = 0, stopped = false; index < path.length && !stopped; index++) {
      const node = path[index], listeners = mapGet(listenersOf(node), event.type);
      if (!listeners) continue;
      event.eventPhase = node === target ? 2 : 3;
      event.currentTarget = node;
      event.target = target;
      let ended = false;
      mapEach(listeners, (options, listener) => {
        if (ended) return;
        if (options?.once) mapDelete(listeners, listener);
        if (typeof listener === 'function') applyFunction(listener, target, [event]);
        else listener.handleEvent(event);
        ended = event._stopImmediatePropagationFlag;
      });
      delete event.currentTarget;
      delete event.target;
      stopped = event.cancelBubble;
    }
    event._path = [];
    event.eventPhase = 0;
    return !event.defaultPrevented;
  }
  for (const [name, value] of entries({ addEventListener: addListener, removeEventListener: removeListener, dispatchEvent: sendEvent }))
    defineProperty(DOMEventTarget.prototype, name, { value, configurable: true, writable: true });
