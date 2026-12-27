  // The first thing that stopped the page. Positions come from the engine, never from `stack`, which a page can write.
  const NativeError = Error;
  const isError = Error.isError.bind(Error);
  const placeOf = Function.call.bind(WeakMap.prototype.get);
  const setPlace = Function.call.bind(WeakMap.prototype.set);
  const places = new WeakMap();
  const engineHook = ownDescriptor(Error, 'prepareStackTrace').set;
  let siteFile, siteLine, siteColumn, siteName, siteFunction, siteNative;
  let pageHook;
  let ownTrace = false;
  let capturing = false;
  let moment = 0;
  let lastThrown;
  let firstCause = null;
  let logged = null;

  function stackText(sites) {
    let text = '';
    for (let index = 0; index < sites.length; index++) {
      const site = sites[index], line = siteLine(site);
      const where = siteFile(site) + (line === -1 ? '' : ':' + line + ':' + siteColumn(site));
      text += siteFunction(site) === null ? '    at ' + where + '\n'
        : '    at ' + (siteName(site) || '<anonymous>') + (siteNative(site) ? ' (native)' : ' (' + where + ')') + '\n';
    }
    return text;
  }
  function locate(sites) {
    const found = { moment: ++moment, file: '', line: 0, missing: '', depth: sites.length,
      owner: sites.length ? siteFunction(sites[0]) : null };
    for (let index = 0; index < sites.length && !found.file; index++) {
      const file = siteFile(sites[index]);
      if (typeof file === 'string' && executePattern(/^https?:/, file)) { found.file = file; found.line = siteLine(sites[index]); }
    }
    return found;
  }
  // The engine calls this for each new error, for each `captureStackTrace`, and for the first throw of an error.
  function trace(reason, sites) {
    const held = reason !== null && (typeof reason === 'object' || typeof reason === 'function');
    const known = held ? placeOf(places, reason) : undefined;
    const found = locate(sites);
    // A later throw counts only in the function that made the error. An outer frame on the way out is no new cause.
    if (!known || !capturing && known.owner && known.depth === found.depth && known.owner === found.owner) {
      if (known) known.owner = found.owner = null;
      const message = isError(reason) ? ownDescriptor(reason, 'message')?.value : undefined;
      const name = typeof message === 'string' && executePattern(/^([\w$]+) is not defined$/, message)?.[1];
      if (name && !(name in hostGlobal)) found.missing = name;
      if (held) setPlace(places, reason, found);
      else lastThrown = { reason, found };
    }
    // Any other result would keep the engine from reporting the next throw.
    if (ownTrace) return undefined;
    if (known && !capturing) return '';  // The page has its text since the error was made.
    let text;
    if (typeof pageHook === 'function') {
      try { text = applyFunction(pageHook, NativeError, [reason, sites]); } catch { text = null; }
    } else text = stackText(sites);
    if (known || !isError(reason)) return text;
    // Without a stored trace the engine reports the throw too, so the page finds the text on the error itself.
    defineProperty(reason, 'stack', { value: text, configurable: true, enumerable: false, writable: true });
    return undefined;
  }
  applyFunction(engineHook, Error, [(reason, sites) => {
    const method = name => Function.call.bind(prototypeOf(sites[0])[name]);
    siteFile = method('getFileName'); siteLine = method('getLineNumber'); siteColumn = method('getColumnNumber');
    siteName = method('getFunctionName'); siteFunction = method('getFunction'); siteNative = method('isNative');
  }]);
  new Error();
  applyFunction(engineHook, Error, [trace]);
  defineProperty(Error, 'prepareStackTrace', { configurable: true, enumerable: false,
    get() { return pageHook; }, set(value) { pageHook = value; } });

  const captureTrace = Error.captureStackTrace;
  Error.captureStackTrace = function captureStackTrace(target, above = captureStackTrace) {
    capturing = true;
    try { applyFunction(captureTrace, Error, [target, above]); } finally { capturing = false; }
  };

  function here() {
    ownTrace = true;
    try { return placeOf(places, new NativeError()); } finally { ownTrace = false; }
  }
  const earlier = (current, kind, name, { moment, file, line }) =>
    current && current.moment <= moment ? current : { kind, name, moment, file, line };
  function note(kind, name, found) { firstCause = earlier(firstCause, kind, name, found); }
  // Frameworks catch an error and print it. It alone never makes a page incomplete, but it can explain one that is.
  function logError(...parts) {
    for (let index = 0; index < parts.length; index++) {
      const found = parts[index] !== null && typeof parts[index] === 'object' && placeOf(places, parts[index]);
      if (found) logged = earlier(logged, found.missing ? 'browser_function' : 'script_error', found.missing, found);
    }
  }
  function blame(reason) {
    const held = reason !== null && (typeof reason === 'object' || typeof reason === 'function');
    const found = held ? placeOf(places, reason) : lastThrown?.reason === reason ? lastThrown?.found : undefined;
    note(found?.missing ? 'browser_function' : 'script_error', found?.missing ?? '', found ?? { moment: ++moment, file: '', line: 0 });
  }
  function fail(reason) {
    blame(reason);
    errors.push('');  // No conversion: `toString` of a thrown object is page code and can throw again.
  }
  globalThis.__smallBlame = blame;
  globalThis.__smallNote = (kind, name, file) => note(kind, name, { moment: ++moment, file, line: 0 });
  globalThis.__smallRefused = (id, kind, name) => note(kind, name, pending.get(id)?.found ?? { moment: ++moment, file: '', line: 0 });
  globalThis.__smallCause = unfinished => controlJSON(firstCause ?? (unfinished ? logged : null));
