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
  // LinkeDOM has the class of each tag but uses only some, so `div instanceof HTMLDivElement` would be false.
  for (const [name, tags] of entries({ Area: 'area', Audio: 'audio', BR: 'br', Body: 'body', DList: 'dl', Data: 'data',
    DataList: 'datalist', Details: 'details', Div: 'div', Embed: 'embed', FieldSet: 'fieldset', Font: 'font', Form: 'form',
    HR: 'hr', Head: 'head', Heading: 'h1 h2 h3 h4 h5 h6', Html: 'html', LI: 'li', Label: 'label', Legend: 'legend',
    Map: 'map', Menu: 'menu', Meter: 'meter', Mod: 'del ins', OList: 'ol', Object: 'object', OptGroup: 'optgroup',
    Output: 'output', Paragraph: 'p', Param: 'param', Picture: 'picture', Pre: 'pre listing xmp', Progress: 'progress',
    Quote: 'blockquote q', Span: 'span', Table: 'table', TableCaption: 'caption', TableCell: 'td th', TableRow: 'tr',
    Track: 'track', UList: 'ul', Video: 'video' })) registerHTMLClass(tags.split(' '), HTMLClasses[`HTML${name}Element`]);
  for (const [name, tags] of [['HTMLTableSectionElement', ['tbody', 'thead', 'tfoot']], ['HTMLTableColElement', ['col', 'colgroup']],
    ['HTMLDialogElement', ['dialog']]]) {
    const kind = { [name]: class extends HTMLElement {} }[name];
    registerHTMLClass(tags, kind);
    globalExports[name] = kind;
  }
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
  // Sanitizers take these getters from the prototype, but LinkeDOM keeps the values as own data of each node.
  for (const name of ['nodeType', 'ownerDocument'])
    defineProperty(Node$1.prototype, name, { configurable: true, enumerable: true,
      get() { return ownValue(this, name) ?? null; }, set(value) { setOwn(this, name, value); } });
  for (const [name, value] of entries({ ENTITY_REFERENCE_NODE: 5, ENTITY_NODE: 6, PROCESSING_INSTRUCTION_NODE: 7, NOTATION_NODE: 12,
    DOCUMENT_POSITION_DISCONNECTED: 1, DOCUMENT_POSITION_PRECEDING: 2, DOCUMENT_POSITION_FOLLOWING: 4, DOCUMENT_POSITION_CONTAINS: 8,
    DOCUMENT_POSITION_CONTAINED_BY: 16, DOCUMENT_POSITION_IMPLEMENTATION_SPECIFIC: 32 }))
    for (const owner of [Node$1, Node$1.prototype]) defineProperty(owner, name, { value, enumerable: true });
  // LinkeDOM compares only the depth of two nodes, so a deeper node always came later.
  setMethod(Node$1.prototype, 'compareDocumentPosition', function (other) {
    if (this === other) return 0;
    const above = node => {
      const chain = hostList();
      for (; node; node = node.parentNode) chain.push(node);
      return chain;
    };
    const mine = above(this), theirs = above(other);
    let one = mine.length - 1, two = theirs.length - 1;
    if (mine[one] !== theirs[two]) return 35;
    while (one >= 0 && two >= 0 && mine[one] === theirs[two]) { one--; two--; }
    if (one < 0) return 20;
    if (two < 0) return 10;
    let next = mine[one];
    while (next && next !== theirs[two]) next = childAfter(next);
    return next ? 4 : 2;
  });
  // A form field is checked for `required` and for a message of the page. No user types here, so no other rule can fail.
  const messages = new WeakMap();
  const isMissing = field => field.hasAttribute('required') && !field.disabled && !(/^(?:checkbox|radio)$/i.test(field.type)
    ? field.checked ?? field.hasAttribute('checked') : field.value);
  class ValidityState {
    #field;
    constructor(field) { this.#field = field; }
    get customError() { return !!weakGet(messages, this.#field); }
    get valueMissing() { return isMissing(this.#field); }
    get valid() { return !this.customError && !this.valueMissing; }
    static { for (const name of ['badInput', 'patternMismatch', 'rangeOverflow', 'rangeUnderflow', 'stepMismatch', 'tooLong', 'tooShort',
      'typeMismatch']) defineProperty(this.prototype, name, { configurable: true, enumerable: true, get: () => false }); }
  }
  globalExports.ValidityState = ValidityState;
  function checkValidity() {
    if (this.localName === 'form') {
      let valid = true;
      for (const field of this.querySelectorAll('input,select,textarea,button')) valid = applyFunction(checkValidity, field, []) && valid;
      return valid;
    }
    const { valid } = this.validity;
    if (!valid) this.dispatchEvent(new pageEvent('invalid', { cancelable: true }));
    return valid;
  }
  for (const kind of [HTMLInputElement, HTMLSelectElement, HTMLTextAreaElement, HTMLButtonElement]) {
    defineProperty(kind.prototype, 'validity', { configurable: true, enumerable: true, get() { return new ValidityState(this); } });
    defineProperty(kind.prototype, 'willValidate', { configurable: true, enumerable: true, get() { return !this.disabled; } });
    defineProperty(kind.prototype, 'validationMessage', { configurable: true, enumerable: true, get() {
      return weakGet(messages, this) || (isMissing(this) ? 'Please fill out this field.' : ''); } });
    setMethod(kind.prototype, 'setCustomValidity', function (message) { weakSet(messages, this, asString(message)); });
  }
  for (const kind of [HTMLInputElement, HTMLSelectElement, HTMLTextAreaElement, HTMLButtonElement, HTMLClasses.HTMLFormElement])
    for (const name of ['checkValidity', 'reportValidity']) setMethod(kind.prototype, name, checkValidity);
  // core-js gives class lists the iterator of arrays. So they answer by index too, and markup never asks an iterator.
  const eachToken = saved(Set.prototype.forEach);
  const tokenText = list => {
    let text = '';
    eachToken(list, token => { text += (text && ' ') + token; });
    return text;
  };
  const tokenAt = (list, wanted) => {
    let index = 0, found = null;
    eachToken(list, token => { if (index++ === wanted) found = token; });
    return found;
  };
  defineProperty(DOMTokenList.prototype, 'value', { configurable: true, enumerable: true, get() { return tokenText(this); },
    set(value) { this[OWNER_ELEMENT].className = value; } });
  setMethod(DOMTokenList.prototype, 'toString', function () { return tokenText(this); });
  setMethod(DOMTokenList.prototype, 'item', function (index) { return tokenAt(this, asNumber(index)); });
  for (let index = 0; index < 64; index++)
    defineProperty(DOMTokenList.prototype, index, { configurable: true, get() { return tokenAt(this, index) ?? undefined; } });
  const plainAttribute = saved(Element$1.prototype.getAttribute);
  setMethod(SVGElement$1.prototype, 'getAttribute', function (name) {
    return name === 'class' ? tokenText(this.classList) : plainAttribute(this, name);
  });
