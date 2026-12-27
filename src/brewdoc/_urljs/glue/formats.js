  // English formats in UTC. Any other language, time zone or option throws, because a guess could change what a number
  // or a date says.
  const isEnglish = locale => /^en(?:-US)?$/i.test(locale);
  const localeList = locales => locales === undefined ? [] : isArray(locales) ? locales : [locales];
  const formatKind = (name, choices, build) => {
    const kind = function (locales, options) {
      if (!new.target) return new kind(locales, options);
      const [locale] = localeList(locales);
      if (locale !== undefined && !isEnglish(locale)) throw new RangeError('only English formats supported');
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
    kind.supportedLocalesOf = locales => localeList(locales).filter(isEnglish);
    return kind;
  };
  // The parts of a language name. They say nothing about a format, so every well-formed name is allowed.
  class Locale {
    #language; #script; #region; #rest;
    constructor(tag, options) {
      if (typeof tag !== 'string' && !isObject(tag)) throw new NativeTypeError('language name required');
      const found = /^([a-z]{2,3}|[a-z]{5,8})(?:-([a-z]{4}))?(?:-([a-z]{2}|\d{3}))?((?:-(?:[a-z\d]{5,8}|\d[a-z\d]{3}))*)((?:-[a-z\d](?:-[a-z\d]{2,8})+)*)$/i
        .exec(asString(tag));
      if (!found) throw new RangeError('language name invalid');
      const chosen = (name, pattern, usual) => {
        const value = options?.[name];
        if (value === undefined) return usual;
        if (!matches(pattern, asString(value))) throw new RangeError('language option invalid');
        return asString(value);
      };
      const script = chosen('script', /^[a-z]{4}$/i, found[2]);
      this.#language = chosen('language', /^(?:[a-z]{2,3}|[a-z]{5,8})$/i, found[1]).toLowerCase();
      this.#script = script && script[0].toUpperCase() + script.slice(1).toLowerCase();
      this.#region = chosen('region', /^(?:[a-z]{2}|\d{3})$/i, found[3])?.toUpperCase();
      this.#rest = [found[4].toLowerCase(), found[5].toLowerCase()];
    }
    get language() { return this.#language; }
    get script() { return this.#script; }
    get region() { return this.#region; }
    get baseName() { return [this.#language, this.#script, this.#region].filter(Boolean).join('-') + this.#rest[0]; }
    toString() { return this.baseName + this.#rest[1]; }
  }
  const digitCounts = Array.from({ length: 21 }, (_, count) => count);
  const compactSteps = ['', 'K', 'M', 'B', 'T'];
  const NumberFormat = formatKind('NumberFormat', { style: ['decimal'], notation: ['standard', 'compact'], compactDisplay: ['short'],
    useGrouping: [true, false], minimumFractionDigits: digitCounts, maximumFractionDigits: digitCounts }, (own, given) => {
    const compact = given.notation === 'compact', chosen = given.minimumFractionDigits ?? given.maximumFractionDigits;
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
      const digits = BigInt(whole + part), places = part.length - exponent;
      const round = (scale, kept) => {
        const extra = BigInt(scale - kept);
        return asString(extra > 0n ? (digits + 10n ** extra / 2n) / 10n ** extra : digits * 10n ** -extra).padStart(kept + 1, '0');
      };
      // Digits before the point; zero or less for a number below one.
      const size = digits ? asString(digits).length - places : 1;
      let step = compact ? Math.min(Math.max(Math.ceil(size / 3) - 1, 0), 4) : 0;
      // Without fraction digits a compact number keeps two digits, or its whole part.
      const kept = () => compact && chosen === undefined ? Math.max(2 - size + 3 * step, 0) : most;
      let count = kept(), all = round(places + 3 * step, count);
      if (compact && step < 4 && all.length - count > 3) {
        step++;
        count = kept();
        all = round(places + 3 * step, count);
      }
      const integer = all.slice(0, all.length - count), fraction = all.slice(all.length - count);
      const shown = fraction.slice(0, least) + fraction.slice(least).replace(/0+$/, '');
      const grouped = given.useGrouping ?? !(compact && integer.length < 5);
      return sign + (grouped ? integer.replace(/\B(?=(\d{3})+$)/g, ',') : integer) + (shown && '.' + shown) + compactSteps[step];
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
