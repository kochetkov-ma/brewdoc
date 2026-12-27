  // Lists of children that stay current. Each keeps its size and its last place, so loops over 20,000 nodes stay linear.
  const LIVE = Symbol('live');
  const NodeWeakRef = WeakRef, readRef = saved(WeakRef.prototype.deref);
  let building = 0;  // The parser and `cloneNode` link children without a call that a list could see.
  const childAfter = node => {
    const next = getEnd(node)[NEXT];
    return next && next.nodeType !== -1 ? next : null;
  };
  const childBefore = node => {
    const previous = node[PREV];
    if (!previous || previous.nodeType === 2 || previous === node.parentNode) return null;
    return previous.nodeType === -1 ? previous[START] : previous;
  };
  const firstOf = parent => {
    let node = parent[END] && parent[NEXT];
    while (node && node.nodeType === 2) node = node[NEXT];
    return node && node.nodeType !== -1 ? node : null;
  };
  const lastOf = parent => {
    const previous = parent[END]?.[PREV];
    if (!previous || previous === parent || previous.nodeType === 2) return null;
    return previous.nodeType === -1 ? previous[START] : previous;
  };
  class ChildList {
    constructor(parent, elements) { this.parent = parent; this.elements = elements; this.unsure = false; this.forget(); }
    forget() { this.size = this.at = -1; this.node = null; }
    fresh() {
      if (this.unsure || building) { this.forget(); this.unsure = building > 0; }
      return this;
    }
    fit(node, step) {
      while (node && this.elements && node.nodeType !== 1) node = step(node);
      return node;
    }
    count() {
      if (this.size < 0) {
        this.size = 0;
        for (let node = this.fit(firstOf(this.parent), childAfter); node; node = this.fit(childAfter(node), childAfter)) this.size++;
      }
      return this.size;
    }
    read(index) {
      const last = this.count() - 1;
      if (index > last) return undefined;
      const way = this.node ? greatest(index - this.at, this.at - index) : last + 1;
      if (last - index < least(way, index)) { this.at = last; this.node = this.fit(lastOf(this.parent), childBefore); }
      else if (index < way) { this.at = 0; this.node = this.fit(firstOf(this.parent), childAfter); }
      for (; this.at < index; this.at++) this.node = this.fit(childAfter(this.node), childAfter);
      for (; this.at > index; this.at--) this.node = this.fit(childBefore(this.node), childBefore);
      return this.node;
    }
    added(count, before) {
      if (this.size >= 0) this.size += count;
      if (this.node && before) {
        if (this.node === before) this.at += count;
        else this.node = null;
      }
    }
    removed(node) {
      if (this.elements && node.nodeType !== 1) return;
      if (this.size >= 0) this.size--;
      if (this.node === node) this.node = this.fit(childAfter(node), childAfter);
      else if (this.node && this.fit(childBefore(this.node), childBefore) === node) this.at--;
      else if (this.fit(childAfter(node), childAfter)) this.node = null;
    }
    get(target, key) {
      if (key === 'length') return this.fresh().count();
      const index = placeOf(key);
      return index < 0 ? target[key] : this.fresh().read(index);
    }
    has(target, key) {
      const index = placeOf(key);
      return index < 0 ? key in target : index < this.fresh().count();
    }
    ownKeys(target) {
      const keys = [], size = this.fresh().count();
      for (let index = 0; index < size; index++) setOwn(keys, index, asString(index));
      const own = ownKeys(target);
      for (let index = 0; index < own.length; index++) setOwn(keys, keys.length, own[index]);
      return keys;
    }
    getOwnPropertyDescriptor(target, key) {
      const index = placeOf(key);
      if (index < 0) return ownDescriptor(target, key);
      const value = this.fresh().read(index);
      return value && { value, writable: false, enumerable: true, configurable: true };
    }
  }
  const placeOf = key => {
    if (typeof key !== 'string' || !(charCodeAt(key, 0) <= 57)) return -1;
    const index = asNumber(key);
    return index >= 0 && asString(index) === key && truncate(index) === index ? index : -1;
  };
  const listStates = new WeakMap();
  // LinkeDOM itself calls array methods on these lists. Unlike an array, the list grows and shrinks during `forEach`.
  class LiveNodes extends NodeList {
    item(index) { return this[index >>> 0] ?? null; }
    forEach(visit, self) { for (let index = 0; index < this.length; index++) applyFunction(visit, self, [this[index], index, this]); }
    includes(node) {
      const { parent, elements } = weakGet(listStates, this);
      return !!node && node.parentNode === parent && (!elements || node.nodeType === 1);
    }
  }
  const childList = (parent, elements) => {
    const held = parent[LIVE] ??= { __proto__: null, all: null, elements: null };
    const name = elements ? 'elements' : 'all';
    if (!held[name]) {
      const state = new ChildList(parent, elements), view = new Proxy(create(LiveNodes.prototype), state);
      weakSet(listStates, view, state);
      held[name] = { __proto__: null, state, view };
    }
    return held[name].view;
  };
  for (const [name, elements] of [['childNodes', false], ['children', true]])
    defineProperty(ParentNode.prototype, name, { configurable: true, enumerable: true, get() { return childList(this, elements); } });
  // The list of attributes stays current too: React empties an element with `while (list.length)` on one list.
  class NamedNodeMap {
    get length() { return weakGet(listStates, this).count(); }
    item(index) { return this[index >>> 0] ?? null; }
    getNamedItem(name) { return weakGet(listStates, this).parent.getAttributeNode(name); }
    setNamedItem(attribute) { return weakGet(listStates, this).parent.setAttributeNode(attribute) ?? null; }
    removeNamedItem(name) {
      const found = this.getNamedItem(name);
      if (!found) throw error('NotFoundError', 'no such attribute');
      weakGet(listStates, this).parent.removeAttributeNode(found);
      return found;
    }
    getNamedItemNS(space, name) { return this.getNamedItem(name); }
    setNamedItemNS(attribute) { return this.setNamedItem(attribute); }
    removeNamedItemNS(space, name) { return this.removeNamedItem(name); }
    *[Symbol.iterator]() { for (let index = 0; index < this.length; index++) yield this[index]; }
  }
  class AttributeList extends ChildList {
    fresh() { return this; }
    count() {
      let size = 0;
      for (let node = this.parent[NEXT]; node?.nodeType === 2; node = node[NEXT]) size++;
      return size;
    }
    read(index) {
      let node = this.parent[NEXT];
      for (; node?.nodeType === 2 && index > 0; index--) node = node[NEXT];
      return node?.nodeType === 2 ? node : undefined;
    }
    get(target, key) {
      if (key === 'length') return this.count();
      const index = placeOf(key);
      if (index >= 0) return this.read(index);
      return key in target || typeof key !== 'string' ? target[key] : this.parent.getAttributeNode(key) ?? undefined;
    }
  }
  const attributeLists = new WeakMap();
  let upgraded = null;  // LinkeDOM takes the attributes off an element that it upgrades and puts them back from its copy.
  defineProperty(Element$1.prototype, 'attributes', { configurable: true, enumerable: true, get() {
    let view = weakGet(attributeLists, this);
    if (!view) {
      const state = new AttributeList(this);
      view = new Proxy(create(NamedNodeMap.prototype), state);
      weakSet(listStates, view, state);
      weakSet(attributeLists, this, view);
    }
    if (upgraded !== this) return view;
    upgraded = null;
    return [...view];
  } });
  const { upgrade } = CustomElementRegistry.prototype;
  defineProperty(CustomElementRegistry.prototype, 'upgrade', { configurable: true, writable: true, value(element) {
    upgraded = element;
    try { applyFunction(upgrade, this, [element]); } finally { upgraded = null; }
  } });
  const setMethod = (owner, name, value) => defineProperty(owner, name, { value, configurable: true, writable: true });
  // The markup of a template stands between its links, but as in browsers it belongs to `content` alone.
  const isTemplate = node => node.nodeType === 1 && node.localName === 'template';
  const childIn = parent => isTemplate(parent) ? null : firstOf(parent), lastIn = parent => isTemplate(parent) ? null : lastOf(parent);
  for (const [name, empty] of entries({ childNodes: () => new NodeList(), children: () => new NodeList(), firstChild: () => null, lastChild: () => null,
    firstElementChild: () => null, lastElementChild: () => null }))
    defineProperty(HTMLTemplateElement.prototype, name, { configurable: true, enumerable: true, get: empty });
  defineProperty(HTMLTemplateElement.prototype, 'content', { configurable: true, enumerable: true, get() {
    const content = this[CONTENT];
    if (!firstOf(content)) for (let node = firstOf(this); node; node = childAfter(node)) content.appendChild(node.cloneNode(true));
    return content;
  } });
  for (const { prototype } of [Element$1, DocumentFragment$1]) for (let owner = prototype; owner; owner = prototypeOf(owner)) {
    const field = ownDescriptor(owner, 'textContent');
    if (!field) continue;
    defineProperty(prototype, 'textContent', { ...field, configurable: true, get() {
      let text = '';
      for (let node = isTemplate(this) ? null : this[NEXT]; node && node !== this[END]; node = node[NEXT])
        if (node.nodeType === 3 || node.nodeType === 4) text += node[VALUE];
        else if (isTemplate(node)) node = node[END];
      return text;
    } });
    break;
  }
  // The finders of LinkeDOM, without the inside of templates.
  const below = (parent, fits, one) => {
    const found = new NodeList();
    for (let node = parent[NEXT]; node !== parent[END]; node = node[NEXT]) {
      if (node.nodeType !== 1) continue;
      if (fits(node)) { if (one) return node; found.push(node); }
      if (isTemplate(node)) node = node[END];
    }
    return one ? null : found;
  };
  setMethod(ParentNode.prototype, 'getElementsByTagName', function (name) {
    const exact = asString(name), lower = lowerCase(exact);
    return below(this, node => exact === '*' || node.localName === exact || node.localName === lower);
  });
  setMethod(ParentNode.prototype, 'getElementsByClassName', function (names) {
    const all = asString(names).split(/\s+/).filter(Boolean);
    return below(this, node => {
      const held = all.length && rawAttribute(node, 'class');
      return !!held && all.every(name => (' ' + held.replace(/\s/g, ' ') + ' ').includes(' ' + name + ' '));
    });
  });
  setMethod(NonElementParentNode.prototype, 'getElementById', function (id) {
    const name = asString(id);
    return name ? below(this, node => rawAttribute(node, 'id') === name, true) : null;
  });
  const eachList = (parent, visit) => {
    const held = parent[LIVE];
    if (held?.all) visit(held.all.state);
    if (held?.elements) visit(held.elements.state);
  };
  // Every removal passes here, before any callback of the page can look at the lists.
  const iterators = hostList();
  const beforeRemoval = node => {
    const parent = node.parentNode;
    if (!parent) return;
    if (parent[LIVE]) eachList(parent, list => { list.removed(node); });
    if (iterators.length) NodeIterator.leave(node);
  };
  for (const owner of [Element$1, CharacterData$1, DocumentType$1])
    setMethod(owner.prototype, 'remove', function () {
      if (slotsWatched && this.parentNode && weakGet(shadowRoots, this.parentNode)) slotsChanged(this.parentNode);
      beforeRemoval(this);
      linking(() => remove(this[PREV], this, getEnd(this)[NEXT]));
      if (reactive && this.nodeType === 1) react([this], triggerDisconnected);
    });
  const linkBefore = ParentNode.prototype.insertBefore;
  setMethod(ParentNode.prototype, 'insertBefore', function (node, before = null) {
    if (node === before) return node;
    if (node.nodeType === 1 && node !== this && node.parentNode) node.remove();
    const nodes = reactive && (node.nodeType === 11 ? childNodesOf(node) : node.nodeType === 1 && [node]);
    if ((this[LIVE] || node.nodeType === 11 && node[LIVE]) && node !== this) {
      let count = 1, elements = +(node.nodeType === 1);
      if (node.nodeType === 11) {
        count = elements = 0;
        for (let child = firstOf(node); child; child = childAfter(child)) { count++; elements += child.nodeType === 1; }
        eachList(node, list => { list.forget(); });
      } else if (node.parentNode) node.remove();
      const place = before && before.nodeType !== -1 ? before : null;
      eachList(this, list => { list.added(list.elements ? elements : count, place); });
    }
    linking(() => applyFunction(linkBefore, this, [node, before]));
    if (nodes) react(nodes, joined);
    if (inView.length) lookAgain();
    if (slotsWatched && weakGet(shadowRoots, this)) slotsChanged(this);
    return node;
  });
  const built = work => { building++; try { return work(); } finally { building--; } };
  const copyNode = Element$1.prototype.cloneNode;
  setMethod(Element$1.prototype, 'cloneNode', function (deep = false) { return built(() => applyFunction(copyNode, this, [deep])); });

  // Markup is read and written along the links, because one live list for each parsed element would fill the memory.
  const insertChild = saved(ParentNode.prototype.insertBefore), emptyNode = saved(ParentNode.prototype.replaceChildren);
  const markup = {
    configurable: true, enumerable: true,
    get() {
      let text = '';
      for (let node = firstOf(this[CONTENT] && firstOf(this[CONTENT]) ? this[CONTENT] : this); node; node = childAfter(node)) text += node;
      return text;
    },
    set(value) {
      const { ownerDocument } = this, nodes = hostList(), made = new ownerDocument.constructor();
      made[CUSTOM_ELEMENTS] = ownerDocument[CUSTOM_ELEMENTS];
      const text = value === null ? '' : asString(value);
      if (text) built(() => parseFromString(made, ignoreCase(this), text));
      for (let node = made[NEXT]; node; node = node[NEXT]) node.ownerDocument = ownerDocument;
      for (let node = firstOf(made); node; node = childAfter(node)) nodes.push(node);
      if (this[CONTENT]) emptyNode(this[CONTENT]);  // A template takes its new content on the next look.
      emptyNode(this);
      for (let index = 0; index < nodes.length; index++) insertChild(this, nodes[index], this[END]);
    }
  };
  for (const owner of [Element$1, ShadowRoot$1]) defineProperty(owner.prototype, 'innerHTML', markup);
  const parseText = DOMParser.prototype.parseFromString;
  setMethod(DOMParser.prototype, 'parseFromString', function (source, type, ...globals) {
    if (parseState !== 'bound') return applyFunction(parseText, this, [source, type, ...globals]);
    const page = type === 'text/html', text = asString(source);
    const made = built(() => applyFunction(parseText, this, [page && !trimText(text) ? '<html></html>' : text, type]));
    if (page) completeDocument(made, true);
    return made;
  });
  // HTML has no processing instructions: `<?x>` and `<!x>` are comments.
  const comment = (parser, text, end) => {
    parser.endIndex = end;
    parser.cbs.oncomment?.(text);
    parser.startIndex = end + 1;
  };
  const { onprocessinginstruction, ondeclaration, endOpenTag } = Parser$1.prototype;
  setMethod(Parser$1.prototype, 'onprocessinginstruction', function (start, end) {
    if (!this.htmlMode) return applyFunction(onprocessinginstruction, this, [start, end]);
    comment(this, '?' + this.getSlice(start, end), end);
  });
  setMethod(Parser$1.prototype, 'ondeclaration', function (start, end) {
    const text = this.getSlice(start, end);
    if (!this.htmlMode || matches(/^doctype/i, text)) return applyFunction(ondeclaration, this, [start, end]);
    comment(this, text, end);
  });
  // SVG keeps the case of its names, and the HTML parser restores it.
  const svgNames = create(null);
  for (const name of ('altGlyph altGlyphDef altGlyphItem animateColor animateMotion animateTransform clipPath feBlend feColorMatrix ' +
    'feComponentTransfer feComposite feConvolveMatrix feDiffuseLighting feDisplacementMap feDistantLight feDropShadow feFlood ' +
    'feFuncA feFuncB feFuncG feFuncR feGaussianBlur feImage feMerge feMergeNode feMorphology feOffset fePointLight ' +
    'feSpecularLighting feSpotLight feTile feTurbulence foreignObject glyphRef linearGradient radialGradient textPath').split(' '))
    svgNames[lowerCase(name)] = name;
  setMethod(Parser$1.prototype, 'endOpenTag', function (implied) {
    if (this.htmlMode && this.foreignContext.length > 1) this.tagname = svgNames[this.tagname] ?? this.tagname;
    applyFunction(endOpenTag, this, [implied]);
  });
  for (const name of ['tagName', 'nodeName'])
    defineProperty(SVGElement$1.prototype, name, { configurable: true, enumerable: true, get() { return this.localName; } });

  // Walkers follow the document order of the links: a node, its attributes, its children and its end.
  const nodeAfter = (node, root) => {
    const end = root[END];
    let next = end ? (isTemplate(node) ? node[END] : node)[NEXT] : null;
    while (next && next !== end && (next.nodeType === 2 || next.nodeType === -1)) next = next[NEXT];
    return next === end ? null : next;
  };
  const wanted = (walker, node) => {
    if (!(walker.whatToShow >>> node.nodeType - 1 & 1)) return 3;
    const { filter } = walker;
    if (!filter) return 1;
    return asNumber(typeof filter === 'function' ? filter(node) : filter.acceptNode(node));
  };
  const walkerFields = (walker, root, show, filter) => {
    for (const [name, value] of entries({ root, whatToShow: show >>> 0, filter })) defineProperty(walker, name, { value, enumerable: true });
  };
  class TreeWalker {
    constructor(root, show, filter) { walkerFields(this, root, show, filter); this.currentNode = root; }
    #take(node) { if (node) this.currentNode = node; return node; }
    #child(first, step) {
      for (let node = first(this.currentNode); node;) {
        const result = wanted(this, node);
        if (result === 1) return this.#take(node);
        const inner = result === 3 && first(node);
        if (inner) { node = inner; continue; }
        while (node && !step(node)) node = node.parentNode === this.root || node.parentNode === this.currentNode ? null : node.parentNode;
        node = node && step(node);
      }
      return null;
    }
    #sibling(first, step) {
      let node = this.currentNode;
      while (node && node !== this.root) {
        for (let next = step(node); next;) {
          node = next;
          const result = wanted(this, node);
          if (result === 1) return this.#take(node);
          next = result === 2 ? step(node) : first(node) ?? step(node);
        }
        node = node.parentNode;
        if (!node || node === this.root || wanted(this, node) === 1) return null;
      }
      return null;
    }
    parentNode() {
      for (let node = this.currentNode; node && node !== this.root;) {
        node = node.parentNode;
        if (node && wanted(this, node) === 1) return this.#take(node);
      }
      return null;
    }
    firstChild() { return this.#child(childIn, childAfter); }
    lastChild() { return this.#child(lastIn, childBefore); }
    nextSibling() { return this.#sibling(childIn, childAfter); }
    previousSibling() { return this.#sibling(lastIn, childBefore); }
    nextNode() {
      let node = this.currentNode;
      for (let result = 1; (node = nodeAfter(result === 2 ? getEnd(node) : node, this.root));)
        if ((result = wanted(this, node)) === 1) return this.#take(node);
      return null;
    }
    previousNode() {
      for (let node = this.currentNode; node && node !== this.root;) {
        for (let next = childBefore(node); next; next = childBefore(node)) {
          node = next;
          let result = wanted(this, node);
          for (let last; result !== 2 && (last = lastIn(node));) result = wanted(this, node = last);
          if (result === 1) return this.#take(node);
        }
        node = node.parentNode;
        if (node && wanted(this, node) === 1) return this.#take(node);
      }
      return null;
    }
  }
  const nodeBefore = (node, root) => {
    if (node === root) return null;
    let previous = childBefore(node);
    if (!previous) return node.parentNode;
    for (let last; (last = lastIn(previous));) previous = last;
    return previous;
  };
  class NodeIterator {
    #node; #before = true;
    constructor(root, show, filter) {
      walkerFields(this, root, show, filter);
      this.#node = root;
      iterators.push(new NodeWeakRef(this));
    }
    get referenceNode() { return this.#node; }
    get pointerBeforeReferenceNode() { return this.#before; }
    #move(step, before) {
      for (let node = this.#node, stay = this.#before !== before; ; stay = false) {
        if (!stay) node = step(node, this.root);
        if (!node) return null;
        if (wanted(this, node) !== 1) continue;
        this.#node = node;
        this.#before = before;
        return node;
      }
    }
    nextNode() { return this.#move(nodeAfter, false); }
    previousNode() { return this.#move(nodeBefore, true); }
    detach() {}
    #leave(removed) {
      let node = this.#node;
      while (node && node !== removed) node = node === this.root ? null : node.parentNode;
      if (!node || node === this.root) return;
      const next = this.#before && nodeAfter(getEnd(removed), this.root);
      if (next) { this.#node = next; return; }
      this.#before = false;
      this.#node = nodeBefore(removed, this.root);
    }
    // An iterator stands beside a removed node, as if it had left before.
    static leave(removed) {
      let kept = 0;
      for (let index = 0; index < iterators.length; index++) {
        const iterator = readRef(iterators[index]);
        if (!iterator) continue;
        iterators[kept++] = iterators[index];
        iterator.#leave(removed);
      }
      iterators.length = kept;
    }
  }
  setMethod(Document$1.prototype, 'createTreeWalker', (root, show = -1, filter = null) => new TreeWalker(root, show, filter));
  setMethod(Document$1.prototype, 'createNodeIterator', (root, show = -1, filter = null) => new NodeIterator(root, show, filter));
  Object.assign(globalExports, { TreeWalker, NodeIterator });

  // The choice of a select stands in the `selected` attribute. A value that no option has leaves nothing chosen.
  const unchosen = new WeakMap();
  const optionsOf = select => {
    const found = hostList();
    for (let node = select[NEXT]; node !== select[END]; node = node[NEXT])
      if (node.nodeType === 1 && node.localName === 'option') found.push(node);
    return found;
  };
  const chosenOf = (select, options = optionsOf(select)) => {
    let first = -1;
    for (let index = options.length - 1; index >= 0; index--) {
      if (rawAttribute(options[index], 'selected') !== null) return index;
      if (rawAttribute(options[index], 'disabled') === null) first = index;
    }
    return rawAttribute(select, 'multiple') !== null || weakGet(unchosen, select) === options.length ? -1 : first;
  };
  const choose = (select, wantedOption) => {
    const options = optionsOf(select);
    let found = false;
    for (let index = 0; index < options.length; index++) {
      const chosen = !found && wantedOption(options[index], index);
      found ||= chosen;
      options[index].toggleAttribute('selected', chosen);
    }
    weakSet(unchosen, select, found ? -1 : options.length);
  };
  const selectOf = option => {
    let node = option.parentNode;
    while (node && node.nodeType === 1 && node.localName !== 'select') node = node.parentNode;
    return node?.nodeType === 1 ? node : null;
  };
  const optionText = option => trimText(option.textContent).replace(/\s+/g, ' ');
  const optionValue = option => rawAttribute(option, 'value') ?? optionText(option);
  const accessor = (owner, name, get, set) => defineProperty(owner.prototype, name, { configurable: true, enumerable: true, get, set });
  accessor(HTMLOptionElement, 'value', function () { return optionValue(this); }, function (value) { this.setAttribute('value', asString(value)); });
  accessor(HTMLOptionElement, 'text', function () { return optionText(this); }, function (value) { this.textContent = value; });
  accessor(HTMLOptionElement, 'selected', function () {
    const select = selectOf(this);
    if (!select || rawAttribute(select, 'multiple') !== null) return rawAttribute(this, 'selected') !== null;
    const options = optionsOf(select);
    return options[chosenOf(select, options)] === this;
  }, function (value) {
    const select = selectOf(this);
    if (value && select && rawAttribute(select, 'multiple') === null) choose(select, option => option === this);
    else this.toggleAttribute('selected', !!value);
  });
  accessor(HTMLSelectElement, 'value', function () {
    const options = optionsOf(this), index = chosenOf(this, options);
    return index < 0 ? '' : optionValue(options[index]);
  }, function (value) { choose(this, option => optionValue(option) === asString(value)); });
  accessor(HTMLSelectElement, 'selectedIndex', function () { return chosenOf(this); },
    function (value) { choose(this, (option, index) => index === asNumber(value)); });
