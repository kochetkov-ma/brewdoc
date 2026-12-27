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
        if (!(typeof choices[key] === 'function' ? choices[key](value) : choices[key]?.includes(value))) throw new RangeError('format option unsupported');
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
    // Only languages that are not written in Latin letters need their usual script to be known.
    maximize() {
      const script = this.#script ?? { ar: 'Arab', be: 'Cyrl', bg: 'Cyrl', el: 'Grek', fa: 'Arab', he: 'Hebr', hi: 'Deva', ja: 'Jpan', ko: 'Kore',
        mk: 'Cyrl', mr: 'Deva', ps: 'Arab', ru: 'Cyrl', sr: 'Cyrl', th: 'Thai', uk: 'Cyrl', ur: 'Arab', yi: 'Hebr',
        zh: /^(?:HK|MO|TW)$/.test(this.#region) ? 'Hant' : 'Hans' }[this.#language] ?? 'Latn';
      return new Locale(this.toString(), { script, ...this.#language === 'en' && !this.#region && { region: 'US' } });
    }
    getTextInfo() { return { direction: /^(?:Arab|Hebr|Syrc|Thaa)$/.test(this.maximize().script) ? 'rtl' : 'ltr' }; }
    get textInfo() { return this.getTextInfo(); }
  }
  const digitCounts = Array.from({ length: 21 }, (_, count) => count), positive = digitCounts.slice(1);
  const compactSteps = { short: ['', 'K', 'M', 'B', 'T'], long: ['', ' thousand', ' million', ' billion', ' trillion'] };
  const signs = { AUD: 'A$', BRL: 'R$', CAD: 'CA$', CNY: 'CN\u00a5', EUR: '\u20ac', GBP: '\u00a3', HKD: 'HK$', ILS: '\u20aa', INR: '\u20b9', JPY: '\u00a5',
    KRW: '\u20a9', MXN: 'MX$', NZD: 'NZ$', PHP: '\u20b1', TWD: 'NT$', USD: '$', VND: '\u20ab' };
  const wholeCurrencies = 'AFN ALL BIF CLP COP DJF GNF HUF IDR IQD IRR ISK JPY KMF KPW KRW LAK LBP MGA MMK PKR PYG RWF SLL SOS SYP UGX VND VUV XAF XOF XPF YER';
  const currencySign = (code, display) => display === 'narrowSymbol' && signs[code]?.endsWith('$') ? '$'
    : display !== 'code' && signs[code] || code + '\u00a0';
  // The parts of a number: `[type, text]`. Other formats join or list them.
  const textOfParts = parts => parts.map(([, text]) => text).join('');
  const listed = parts => parts.map(([type, value]) => ({ type, value }));
  const NumberFormat = formatKind('NumberFormat', { style: ['decimal', 'percent', 'currency'], notation: ['standard', 'compact'],
    compactDisplay: ['short', 'long'], currency: code => /^[a-z]{3}$/i.test(code), currencyDisplay: ['symbol', 'narrowSymbol', 'code'],
    currencySign: ['standard'], signDisplay: ['auto', 'always', 'never', 'exceptZero'], useGrouping: [true, false, 'auto', 'always'],
    numberingSystem: ['latn'], minimumIntegerDigits: positive, minimumFractionDigits: digitCounts, maximumFractionDigits: digitCounts,
    maximumSignificantDigits: positive }, (own, given) => {
    const compact = given.notation === 'compact', chosen = given.minimumFractionDigits ?? given.maximumFractionDigits;
    const code = given.style === 'currency' && given.currency?.toUpperCase(), percent = given.style === 'percent';
    if (given.style === 'currency' && !code) throw new NativeTypeError('currency code is required');
    const usual = !code || compact ? 0 : wholeCurrencies.includes(code) ? 0 : /^(?:BHD|JOD|KWD|LYD|OMR|TND)$/.test(code) ? 3 : 2;
    const least = given.minimumFractionDigits ?? Math.min(usual, given.maximumFractionDigits ?? usual);
    const most = given.maximumFractionDigits ?? Math.max(least, code ? usual : percent ? 0 : 3);
    const precise = given.maximumSignificantDigits;
    if (least > most) throw new RangeError('fraction digits contradict each other');
    const partsOf = value => {
      const number = typeof value === 'bigint' ? value : asNumber(value);
      const below = number < 0 || Object.is(number, -0), shownSign = given.signDisplay ?? 'auto';
      const around = (parts, zero) => {
        const sign = below ? shownSign === 'never' || zero && shownSign === 'exceptZero' ? null : ['minusSign', '-']
          : shownSign === 'always' || shownSign === 'exceptZero' && !zero ? ['plusSign', '+'] : null;
        const money = code ? /^(.*?)(\u00a0?)$/.exec(currencySign(code, given.currencyDisplay)) : null;
        return [...sign ? [sign] : [], ...money ? [['currency', money[1]], ...money[2] ? [['literal', money[2]]] : []] : [], ...parts,
          ...percent ? [['percentSign', '%']] : []];
      };
      // Round the shortest decimal text half up, as ICU does; toFixed rounds the binary value.
      const text = /^(\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(asString(number).replace(/^-/, ''));
      if (!text) return Number.isNaN(number) ? [['nan', 'NaN']] : around([['infinity', '\u221e']]);
      const [, whole, part = '', exponent = 0] = text;
      const digits = BigInt(whole + part), places = part.length - exponent - (percent ? 2 : 0);
      const round = (scale, kept) => {
        const extra = BigInt(scale - kept);
        const all = extra > 0n ? (digits + 10n ** extra / 2n) / 10n ** extra : digits * 10n ** -extra;
        return kept < 0 ? asString(all * 10n ** BigInt(-kept)) : asString(all).padStart(kept + 1, '0');
      };
      // Digits before the point; zero or less for a number below one.
      const size = digits ? asString(digits).length - places : 1;
      let step = compact ? Math.min(Math.max(Math.ceil(size / 3) - 1, 0), 4) : 0;
      // Without fraction digits a compact number keeps two digits, or its whole part.
      const kept = () => precise !== undefined ? precise - size + 3 * step
        : compact && chosen === undefined ? Math.max(2 - size + 3 * step, 0) : most;
      let count = kept(), all = round(places + 3 * step, count);
      if (compact && step < 4 && all.length - Math.max(count, 0) > 3) {
        step++;
        count = kept();
        all = round(places + 3 * step, count);
      }
      count = Math.max(count, 0);
      const integer = all.slice(0, all.length - count).padStart(given.minimumIntegerDigits ?? 1, '0'), fraction = all.slice(all.length - count);
      const shown = fraction.slice(0, least) + fraction.slice(least).replace(/0+$/, '');
      const grouped = given.useGrouping === undefined || given.useGrouping === 'auto' ? !(compact && integer.length < 5) : !!given.useGrouping;
      const parts = [];
      for (const group of grouped ? integer.replace(/\B(?=(\d{3})+$)/g, ',').split(',') : [integer])
        parts.push(...parts.length ? [['group', ',']] : [], ['integer', group]);
      if (shown) parts.push(['decimal', '.'], ['fraction', shown]);
      const word = compactSteps[given.compactDisplay ?? 'short'][step];
      if (word) parts.push(...word[0] === ' ' ? [['literal', ' ']] : [], ['compact', word.trim()]);
      return around(parts, !/[1-9]/.test(integer + shown));
    };
    own.format = value => textOfParts(partsOf(value));
    own.formatToParts = value => listed(partsOf(value));
  });
  const monthNames = 'January February March April May June July August September October November December'.split(' ');
  const dayNames = 'Sunday Monday Tuesday Wednesday Thursday Friday Saturday'.split(' ');
  const width = ['numeric', '2-digit'];
  const DateTimeFormat = formatKind('DateTimeFormat', { weekday: ['narrow', 'short', 'long'], year: width, day: width, hour: width,
    month: [...width, 'narrow', 'short', 'long'], minute: width, second: width, hour12: [true, false], hourCycle: ['h12', 'h23'], calendar: ['gregory'], numberingSystem: ['latn'],
    timeZone: ['UTC', 'Etc/UTC', 'GMT'], timeZoneName: ['short'], dateStyle: ['short', 'medium', 'long', 'full'],
    timeStyle: ['short', 'medium', 'long'] }, (own, given) => {
    const { dateStyle, timeStyle } = given;
    let fields = { ...given };
    if (dateStyle) Object.assign(fields, { year: dateStyle === 'short' ? '2-digit' : 'numeric', day: 'numeric',
      month: { short: 'numeric', medium: 'short' }[dateStyle] ?? 'long', weekday: dateStyle === 'full' ? 'long' : undefined });
    if (timeStyle) Object.assign(fields, { hour: 'numeric', minute: 'numeric', second: timeStyle === 'short' ? undefined : 'numeric',
      timeZoneName: timeStyle === 'long' ? 'short' : undefined });
    if (!['weekday', 'year', 'month', 'day', 'hour', 'minute', 'second'].some(name => fields[name]))
      fields = { ...fields, year: 'numeric', month: 'numeric', day: 'numeric' };
    if ((fields.weekday || fields.year) && fields.day && !fields.month ||
        fields.weekday && !fields.day && (fields.month || fields.year) ||
        fields.minute && !fields.hour || fields.second && !fields.minute)
      throw new RangeError('date field combination unsupported');
    const two = value => asString(value).padStart(2, '0');
    const sized = (name, value) => fields[name] && (fields[name] === '2-digit' ? two(value % 100) : asString(value));
    const cut = (name, text) => fields[name] === 'narrow' ? text[0] : fields[name] === 'short' ? text.slice(0, 3) : text;
    // Each field gets a mark in front of it and one behind, so that the finished text can be read as parts.
    const kinds = ['weekday', 'month', 'day', 'year', 'hour', 'minute', 'second', 'dayPeriod', 'timeZoneName'];
    const mark = (name, text) => text && String.fromCharCode(0xe000 + kinds.indexOf(name)) + text + '\ue0ff';
    const compose = (value = born + readClock()) => {
      const date = new asDate(value);
      const [hour, words] = [date.getUTCHours(), ['narrow', 'short', 'long'].includes(fields.month)];
      if (Number.isNaN(hour)) throw new RangeError('invalid date');
      const year = mark('year', sized('year', date.getUTCFullYear())), day = mark('day', sized('day', date.getUTCDate()));
      const month = mark('month', words ? cut('month', monthNames[date.getUTCMonth()]) : sized('month', date.getUTCMonth() + 1));
      const calendar = words ? [[month, day].filter(Boolean).join(' '), year].filter(Boolean).join(day ? ', ' : ' ')
        : [month, day, year].filter(Boolean).join('/');
      const weekday = fields.weekday && mark('weekday', cut('weekday', dayNames[date.getUTCDay()]));
      const half = !(fields.hour12 === false || fields.hour12 === undefined && fields.hourCycle === 'h23');
      const shown = half ? hour % 12 || 12 : hour;
      const clockTime = fields.hour && [mark('hour', fields.hour === '2-digit' || !half ? two(shown) : asString(shown)),
        fields.minute && mark('minute', two(date.getUTCMinutes())), fields.second && mark('second', two(date.getUTCSeconds()))].filter(Boolean).join(':') +
        (half ? ' ' + mark('dayPeriod', hour < 12 ? 'AM' : 'PM') : '');
      const time = [clockTime, fields.timeZoneName && mark('timeZoneName', 'UTC')].filter(Boolean).join(' ');
      const close = !calendar && !fields.timeZoneName && (half || fields.minute);  // `Wed 12:05 AM`, but `Wed, 00`
      return [[weekday, calendar].filter(Boolean).join(', '), time].filter(Boolean)
        .join(fields.month === 'long' ? ' at ' : close ? ' ' : ', ');
    };
    own.format = value => compose(value).replace(/[\ue000-\ue0ff]/g, '');
    own.formatToParts = value => listed([...compose(value).matchAll(/([\ue000-\ue0fe])([^\ue0ff]*)\ue0ff|([^\ue000-\ue0ff]+)/g)]
      .map(([, kind, field, literal]) => kind ? [kinds[charCodeAt(kind, 0) - 0xe000], field] : ['literal', literal]));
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
  const PluralRules = formatKind('PluralRules', { type: ['cardinal', 'ordinal'], minimumFractionDigits: digitCounts, maximumFractionDigits: digitCounts,
    minimumIntegerDigits: positive, maximumSignificantDigits: positive }, (own, given) => {
    const shown = new NumberFormat('en', { useGrouping: false, ...given, type: undefined });
    own.select = value => {
      const text = shown.format(value).replace('-', '');
      if (given.type !== 'ordinal') return text === '1' ? 'one' : 'other';
      const [, tens, last] = /(\d?)(\d)$/.exec(text) ?? [];
      return tens === '1' || text.includes('.') ? 'other' : { 1: 'one', 2: 'two', 3: 'few' }[last] ?? 'other';
    };
  });
  const shortUnits = { year: 'yr.', quarter: 'qtr.', month: 'mo.', week: 'wk.', day: 'day', hour: 'hr.', minute: 'min.', second: 'sec.' };
  const RelativeTimeFormat = formatKind('RelativeTimeFormat', { numeric: ['always', 'auto'], style: ['long', 'short'], numberingSystem: ['latn'] }, (own, given) => {
    const number = new NumberFormat('en');
    own.format = (value, name) => {
      const unit = asString(name).replace(/s$/, ''), amount = asNumber(value), short = given.style === 'short';
      if (!hasOwn(shortUnits, unit)) throw new RangeError('time unit unknown');
      if (!finiteNumber(amount)) throw new RangeError('time amount must be finite');
      const word = short ? shortUnits[unit] : unit;
      if (given.numeric === 'auto') {
        const found = unit === 'day' ? { '-1': 'yesterday', 0: 'today', 1: 'tomorrow' }[amount] : unit === 'second' ? !amount && 'now'
          : /^(?:hour|minute)$/.test(unit) ? !amount && 'this ' + unit : { '-1': 'last ', 0: 'this ', 1: 'next ' }[amount];
        if (found) return /^(?:last|this|next) $/.test(found) ? found + word : found;
      }
      const size = Math.abs(amount), many = size === 1 ? word : unit === 'day' || !short ? word + 's' : unit === 'quarter' ? 'qtrs.' : word;
      return amount < 0 || Object.is(amount, -0) ? number.format(size) + ' ' + many + ' ago' : 'in ' + number.format(size) + ' ' + many;
    };
  });
  const ListFormat = formatKind('ListFormat', { type: ['conjunction', 'disjunction', 'unit'], style: ['long', 'short', 'narrow'] }, (own, given) => {
    const { type = 'conjunction', style = 'long' } = given;
    const word = type === 'disjunction' ? 'or' : type === 'unit' || style === 'narrow' ? '' : style === 'long' ? 'and' : '&';
    const comma = type === 'unit' && style === 'narrow' ? ' ' : ', ';
    own.format = list => {
      const items = [...list];
      if (items.some(item => typeof item !== 'string')) throw new NativeTypeError('list needs texts');
      if (items.length < 2) return items.join('');
      if (items.length === 2) return items.join(word ? ' ' + word + ' ' : comma);
      return items.slice(0, -1).join(comma) + comma + (word && word + ' ') + items.at(-1);
    };
  });
  // English names of languages, regions and currencies. Any other name throws, because its code alone would look like one.
  const readNames = text => {
    const names = new Map();
    for (const item of text.split('|')) names.set(item.slice(0, item.indexOf(':')), item.slice(item.indexOf(':') + 1));
    return names;
  };
  const englishNames = {
    language: readNames('af:Afrikaans|am:Amharic|ar:Arabic|az:Azerbaijani|be:Belarusian|bg:Bulgarian|bn:Bangla|bs:Bosnian|ca:Catalan|' +
      'cs:Czech|cy:Welsh|da:Danish|de:German|el:Greek|en:English|eo:Esperanto|es:Spanish|et:Estonian|eu:Basque|' +
      'fa:Persian|fi:Finnish|fil:Filipino|fr:French|ga:Irish|gl:Galician|gu:Gujarati|he:Hebrew|hi:Hindi|hr:Croatian|' +
      'hu:Hungarian|hy:Armenian|id:Indonesian|is:Icelandic|it:Italian|ja:Japanese|ka:Georgian|kk:Kazakh|km:Khmer|' +
      'kn:Kannada|ko:Korean|ku:Kurdish|ky:Kyrgyz|la:Latin|lb:Luxembourgish|lo:Lao|lt:Lithuanian|lv:Latvian|' +
      'mk:Macedonian|ml:Malayalam|mn:Mongolian|mr:Marathi|ms:Malay|mt:Maltese|my:Burmese|nb:Norwegian Bokmål|ne:Nepali|' +
      'nl:Dutch|nn:Norwegian Nynorsk|no:Norwegian|pa:Punjabi|pl:Polish|ps:Pashto|pt:Portuguese|ro:Romanian|ru:Russian|' +
      'sa:Sanskrit|sd:Sindhi|si:Sinhala|sk:Slovak|sl:Slovenian|so:Somali|sq:Albanian|sr:Serbian|sv:Swedish|sw:Swahili|' +
      'ta:Tamil|te:Telugu|tg:Tajik|th:Thai|tk:Turkmen|tr:Turkish|tt:Tatar|uk:Ukrainian|ur:Urdu|uz:Uzbek|vi:Vietnamese|' +
      'yi:Yiddish|yo:Yoruba|zh:Chinese|zu:Zulu|en-US:American English|en-GB:British English|en-AU:Australian English|' +
      'en-CA:Canadian English|fr-CA:Canadian French|fr-CH:Swiss French|es-ES:European Spanish|es-MX:Mexican Spanish|' +
      'es-419:Latin American Spanish|pt-BR:Brazilian Portuguese|pt-PT:European Portuguese|de-AT:Austrian German|' +
      'de-CH:Swiss High German|nl-BE:Flemish|zh-Hans:Simplified Chinese|zh-Hant:Traditional Chinese'),
    region: readNames('AD:Andorra|AE:United Arab Emirates|AF:Afghanistan|AG:Antigua & Barbuda|AI:Anguilla|AL:Albania|AM:Armenia|' +
      'AO:Angola|AQ:Antarctica|AR:Argentina|AS:American Samoa|AT:Austria|AU:Australia|AW:Aruba|AX:Åland Islands|' +
      'AZ:Azerbaijan|BA:Bosnia & Herzegovina|BB:Barbados|BD:Bangladesh|BE:Belgium|BF:Burkina Faso|BG:Bulgaria|' +
      'BH:Bahrain|BI:Burundi|BJ:Benin|BL:St. Barthélemy|BM:Bermuda|BN:Brunei|BO:Bolivia|BQ:Caribbean Netherlands|' +
      'BR:Brazil|BS:Bahamas|BT:Bhutan|BV:Bouvet Island|BW:Botswana|BY:Belarus|BZ:Belize|CA:Canada|' +
      'CC:Cocos (Keeling) Islands|CD:Congo - Kinshasa|CF:Central African Republic|CG:Congo - Brazzaville|CH:Switzerland|' +
      'CI:Côte d’Ivoire|CK:Cook Islands|CL:Chile|CM:Cameroon|CN:China|CO:Colombia|CR:Costa Rica|CU:Cuba|CV:Cape Verde|' +
      'CW:Curaçao|CX:Christmas Island|CY:Cyprus|CZ:Czechia|DE:Germany|DJ:Djibouti|DK:Denmark|DM:Dominica|' +
      'DO:Dominican Republic|DZ:Algeria|EC:Ecuador|EE:Estonia|EG:Egypt|EH:Western Sahara|ER:Eritrea|ES:Spain|' +
      'ET:Ethiopia|FI:Finland|FJ:Fiji|FK:Falkland Islands|FM:Micronesia|FO:Faroe Islands|FR:France|GA:Gabon|' +
      'GB:United Kingdom|GD:Grenada|GE:Georgia|GF:French Guiana|GG:Guernsey|GH:Ghana|GI:Gibraltar|GL:Greenland|' +
      'GM:Gambia|GN:Guinea|GP:Guadeloupe|GQ:Equatorial Guinea|GR:Greece|GS:South Georgia & South Sandwich Islands|' +
      'GT:Guatemala|GU:Guam|GW:Guinea-Bissau|GY:Guyana|HK:Hong Kong SAR China|HM:Heard & McDonald Islands|HN:Honduras|' +
      'HR:Croatia|HT:Haiti|HU:Hungary|ID:Indonesia|IE:Ireland|IL:Israel|IM:Isle of Man|IN:India|' +
      'IO:British Indian Ocean Territory|IQ:Iraq|IR:Iran|IS:Iceland|IT:Italy|JE:Jersey|JM:Jamaica|JO:Jordan|JP:Japan|' +
      'KE:Kenya|KG:Kyrgyzstan|KH:Cambodia|KI:Kiribati|KM:Comoros|KN:St. Kitts & Nevis|KP:North Korea|KR:South Korea|' +
      'KW:Kuwait|KY:Cayman Islands|KZ:Kazakhstan|LA:Laos|LB:Lebanon|LC:St. Lucia|LI:Liechtenstein|LK:Sri Lanka|' +
      'LR:Liberia|LS:Lesotho|LT:Lithuania|LU:Luxembourg|LV:Latvia|LY:Libya|MA:Morocco|MC:Monaco|MD:Moldova|' +
      'ME:Montenegro|MF:St. Martin|MG:Madagascar|MH:Marshall Islands|MK:North Macedonia|ML:Mali|MM:Myanmar (Burma)|' +
      'MN:Mongolia|MO:Macao SAR China|MP:Northern Mariana Islands|MQ:Martinique|MR:Mauritania|MS:Montserrat|MT:Malta|' +
      'MU:Mauritius|MV:Maldives|MW:Malawi|MX:Mexico|MY:Malaysia|MZ:Mozambique|NA:Namibia|NC:New Caledonia|NE:Niger|' +
      'NF:Norfolk Island|NG:Nigeria|NI:Nicaragua|NL:Netherlands|NO:Norway|NP:Nepal|NR:Nauru|NU:Niue|NZ:New Zealand|' +
      'OM:Oman|PA:Panama|PE:Peru|PF:French Polynesia|PG:Papua New Guinea|PH:Philippines|PK:Pakistan|PL:Poland|' +
      'PM:St. Pierre & Miquelon|PN:Pitcairn Islands|PR:Puerto Rico|PS:Palestinian Territories|PT:Portugal|PW:Palau|' +
      'PY:Paraguay|QA:Qatar|RE:Réunion|RO:Romania|RS:Serbia|RU:Russia|RW:Rwanda|SA:Saudi Arabia|SB:Solomon Islands|' +
      'SC:Seychelles|SD:Sudan|SE:Sweden|SG:Singapore|SH:St. Helena|SI:Slovenia|SJ:Svalbard & Jan Mayen|SK:Slovakia|' +
      'SL:Sierra Leone|SM:San Marino|SN:Senegal|SO:Somalia|SR:Suriname|SS:South Sudan|ST:São Tomé & Príncipe|' +
      'SV:El Salvador|SX:Sint Maarten|SY:Syria|SZ:Eswatini|TC:Turks & Caicos Islands|TD:Chad|' +
      'TF:French Southern Territories|TG:Togo|TH:Thailand|TJ:Tajikistan|TK:Tokelau|TL:Timor-Leste|TM:Turkmenistan|' +
      'TN:Tunisia|TO:Tonga|TR:Türkiye|TT:Trinidad & Tobago|TV:Tuvalu|TW:Taiwan|TZ:Tanzania|UA:Ukraine|UG:Uganda|' +
      'UM:U.S. Outlying Islands|US:United States|UY:Uruguay|UZ:Uzbekistan|VA:Vatican City|VC:St. Vincent & Grenadines|' +
      'VE:Venezuela|VG:British Virgin Islands|VI:U.S. Virgin Islands|VN:Vietnam|VU:Vanuatu|WF:Wallis & Futuna|WS:Samoa|' +
      'XK:Kosovo|YE:Yemen|YT:Mayotte|ZA:South Africa|ZM:Zambia|ZW:Zimbabwe|419:Latin America|150:Europe|001:world'),
    currency: readNames('USD:US Dollar|EUR:Euro|GBP:British Pound|JPY:Japanese Yen|CNY:Chinese Yuan|INR:Indian Rupee|KRW:South Korean Won|' +
      'BRL:Brazilian Real|CAD:Canadian Dollar|AUD:Australian Dollar|NZD:New Zealand Dollar|MXN:Mexican Peso|' +
      'CHF:Swiss Franc|SEK:Swedish Krona|NOK:Norwegian Krone|DKK:Danish Krone|PLN:Polish Zloty|CZK:Czech Koruna|' +
      'HUF:Hungarian Forint|RON:Romanian Leu|TRY:Turkish Lira|RUB:Russian Ruble|UAH:Ukrainian Hryvnia|' +
      'ILS:Israeli New Shekel|ZAR:South African Rand|SGD:Singapore Dollar|HKD:Hong Kong Dollar|TWD:New Taiwan Dollar|' +
      'THB:Thai Baht|IDR:Indonesian Rupiah|MYR:Malaysian Ringgit|PHP:Philippine Peso|VND:Vietnamese Dong|' +
      'AED:United Arab Emirates Dirham|SAR:Saudi Riyal|EGP:Egyptian Pound|ARS:Argentine Peso|CLP:Chilean Peso|' +
      'COP:Colombian Peso'),
    script: readNames('Latn:Latin|Cyrl:Cyrillic|Arab:Arabic|Hans:Simplified|Hant:Traditional|Deva:Devanagari|Grek:Greek|Hebr:Hebrew|' +
      'Jpan:Japanese|Kore:Korean|Thai:Thai')
  };
  const DisplayNames = formatKind('DisplayNames', { type: ['language', 'region', 'currency', 'script'], style: ['long', 'short', 'narrow'],
    fallback: ['code', 'none'], languageDisplay: ['dialect', 'standard'] }, (own, given) => {
    if (!given.type) throw new NativeTypeError('kind of name is required');
    const names = englishNames[given.type];
    own.of = function of(code) {
      const text = asString(code);
      const name = given.type === 'language' ? new Locale(text).baseName : given.type === 'script' ? text : text.toUpperCase();
      const found = names.get(given.languageDisplay === 'standard' ? '' : name) ?? names.get(name);
      if (found && !(given.languageDisplay === 'standard' && name.includes('-'))) return found;
      if (given.type === 'language') {
        const { language, script, region } = new Locale(text);
        const more = [script && englishNames.script.get(script), region && englishNames.region.get(region)];
        if (names.has(language) && (script || region) && (!script || more[0]) && (!region || more[1]))
          return names.get(language) + ' (' + more.filter(Boolean).join(', ') + ')';
      }
      throw new RangeError('name is not known');
    };
    weakSet(ownNames, own.of, 'Intl.DisplayNames');
  });
  const getCanonicalLocales = names => [...new Set(localeList(names).map(name => new Locale(name).toString()))];
