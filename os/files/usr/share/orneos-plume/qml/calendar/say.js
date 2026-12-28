// Generated from nextcloud/apps/orneos_agenda/js/agenda-parse.js by tools/agenda-share.js: never edited here.
.pragma library
var HOLD = {};
/* Agenda — what one types, understood: « Déjeuner avec Nora vendredi 12h30 au Comptoir » → the title, Friday from 12:30 to
   13:45, a place, someone we know. In French, English and German: the language of the page first, the two others when it finds
   no date. The same file serves Plume (qml/calendar/say.js, made by tools/agenda-share.js), checked by tools/tests/agenda-lib.js: a change goes to
   both. Pure. OrAgenda.parse(text, {lang, now (Date), keep, monthFirst, cals: [{id, name}], people: [{name, email}]})
   → {title, day, days, start, end (minutes, null), minutes, all, rrule, repeat, cal, place, who, meet, travel, alarm, spans, ok} */
(function (root) {
	'use strict';
	const C = root.OrAgenda || (root.OrAgenda = {});
	const WD = { fr: ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'], en: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'], de: ['montag', 'dienstag', 'mittwoch', 'donnerstag', 'freitag', 'samstag', 'sonntag'] };
	const MO = { fr: ['janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin', 'juillet', 'aout', 'septembre', 'octobre', 'novembre', 'decembre'], en: ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'], de: ['januar', 'februar', 'marz', 'april', 'mai', 'juni', 'juli', 'august', 'september', 'oktober', 'november', 'dezember'] };
	const NUM = { un: 1, une: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, dix: 10, a: 1, an: 1, one: 1, two: 2, three: 3, four: 4, five: 5, ten: 10, einem: 1, einer: 1, zwei: 2, drei: 3, vier: 4, funf: 5, zehn: 10 };
	const PARTS = { matin: '09:00', midi: '12:00', 'apres-midi': '15:00', soir: '19:00', morning: '09:00', noon: '12:00', afternoon: '15:00', evening: '19:00', night: '20:00', tonight: '19:00', fruh: '09:00', morgen: '09:00', mittag: '12:00', nachmittag: '15:00', abend: '19:00' };
	const DANGLING = ['avec', 'with', 'mit', 'und', 'et', 'and', 'du', 'von', 'vom', 'from', 'to', 'der', 'dem', 'im', 'chez', 'le', 'la', 'a', 'au', 'pour', 'avant', 'des', 'de', 'd', 'on', 'at', 'by', 'for', 'in', 'am', 'um', 'bis', 'fur', 'vor', 'ab'];
	/** Lower case, no accents, same length as the text: positions map back onto it */
	const fold = s => Array.from(s).map(c => { const b = c.normalize('NFKD').replace(/[\u0300-\u036f]/g, '') || c; return (b[0].toLowerCase()[0] || c).padEnd(c.length); }).join('').replace(/’/g, "'");
	C.foldSame = fold;
	const alt = w => '(' + w.slice().sort((a, b) => b.length - a.length).join('|') + ')', num = w => /^\d+$/.test(w) ? +w : NUM[w] || 0;
	/** The months as people shorten them: « 31 déc. », « dec 31 », « 3. Okt. » */
	const MS = { fr: { janv: 1, fevr: 2, fev: 2, avr: 4, juil: 7, sept: 9, oct: 10, nov: 11, dec: 12 }, en: { jan: 1, feb: 2, mar: 3, apr: 4, jun: 6, jul: 7, aug: 8, sept: 9, sep: 9, oct: 10, nov: 11, dec: 12 }, de: { jan: 1, feb: 2, apr: 4, jun: 6, jul: 7, aug: 8, sept: 9, sep: 9, okt: 10, nov: 11, dez: 12 } };
	const months0 = l => '(?:' + alt(MO[l].concat(Object.keys(MS[l]))) + '\\.?)', moOf = (l, w) => { const i = MO[l].indexOf(w); return i < 0 ? (MS[l][w] || 0) - 1 : i; };
	const plus = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n), last = (y, m) => new Date(y, m + 1, 0).getDate();
	const months = (d, n) => { const y = d.getFullYear(), m = d.getMonth() + n; return new Date(y, m, Math.min(d.getDate(), last(y, m))); };
	const weekday = (t, i, same) => { let n = (i - (t.getDay() + 6) % 7 + 7) % 7; if (!n && !same) { n = 7; } return plus(t, n); };
	const cache = {};
	const ISO = /\b((?:19|20|21)\d{2})-(\d{2})-(\d{2})\b/g;   // 2027-08-12, in every language
	function rules(lang) {
		if (cache[lang]) { return cache[lang]; }
		const wd = alt(WD[lang]), mo = months0(lang), at = m => WD[lang].indexOf(m[1]), first = t => new Date(t.getFullYear(), t.getMonth(), 1);
		const R = { fr: [
			['days', `\\b(?:du |de )?(\\d{1,2}|1er)(?: ${mo})? (?:au|jusqu'au) (\\d{1,2}) ${mo}(?: ((?:19|20|21)\\d{2}))?\\b`], ['range', '\\b(?:de |entre )?(\\d{1,2}) ?(?:h|:) ?(\\d{2})? ?(?:-|–|a|et|jusqu.a) ?(\\d{1,2}) ?(?:h|:) ?(\\d{2})?(?![\\w])', 'h'], ['range', '\\b(?:de )?(\\d{1,2})() ?(?:-|–|a) ?(\\d{1,2}) ?h ?(\\d{2})?(?![\\w])', 'h'], ['all', '\\b(toute la journee|journee entiere)\\b'], ['travel', '\\b(?:trajet|route) (?:de )?(\\d{1,3}) ?(?:min|minutes?)\\b'], ['remind', '\\b(?:rappel|me rappeler|rappelle-moi) (\\d{1,2}) ?(min|minutes?|h|heures?|jours?)(?: avant)?\\b'], ['meet', '\\b(en visio|visio|sur meet|en ligne)\\b'],
			['every', '\\b(?:tous les|toutes les|chaque) (\\d+|deux|trois|quatre|cinq|six|sept|huit|dix) (jours|semaines|mois|ans)\\b'], ['other', `\\b(?:un|une) ${wd} sur deux\\b`], ['other', `\\btous les deux ${wd}s?\\b`],
			['repeat', '\\b(tous les jours|chaque jour|quotidiennement)\\b', 'DAILY'], ['repeat', '\\b(en semaine|tous les jours ouvres|chaque jour ouvre)\\b', 'WEEKDAYS'], ['repeat', '\\b(toutes les deux semaines|une semaine sur deux)\\b', 'BIWEEKLY'], ['repeat', '\\b(toutes les semaines|chaque semaine|hebdomadaire)\\b', 'WEEKLY'], ['repeat', '\\b(tous les mois|chaque mois|mensuel(?:lement)?)\\b', 'MONTHLY'], ['repeat', '\\b(tous les ans|chaque annee|annuel(?:lement)?)\\b', 'YEARLY'], ['onday', `\\b(?:tous les|chaque) ${wd}s?\\b`],
			['day', '\\b(apres-demain|apres demain)\\b', (m, t) => plus(t, 2)], ['day', '\\b(demain)\\b', (m, t) => plus(t, 1)], ['day', "\\b(aujourd'hui|ce jour)\\b", (m, t) => t], ['daypart', '\\b(ce soir|cet apres-midi|ce midi|ce matin)\\b'], ['day', '\\b(la semaine prochaine)\\b', (m, t) => weekday(t, 0)], ['day', '\\b(ce week-end|ce weekend)\\b', (m, t) => weekday(t, 5, true)], ['day', '\\b(le mois prochain)\\b', (m, t) => months(first(t), 1)], ['day', `\\b${wd}( prochain)?\\b`, (m, t) => weekday(t, at(m))],
			['in', '\\bdans (\\d+|une?|deux|trois|quatre|cinq|six|sept|huit|dix) (jours?|semaines?|mois|heures?|h|minutes?|min)\\b'], ['date_m', `\\b(?:le )?(\\d{1,2}|1er) ${mo}(?: ((?:19|20|21)\\d{2}))?\\b`], ['date_n', '\\b(?:le )?(\\d{1,2})[/.](\\d{1,2})(?:[/.]((?:19|20|21)\\d{2}|\\d{2}))?\\b(?!\\d)'], ['eom', '\\b(?:a la |en |pour la )?fin (?:du|de) mois\\b'], ['dom', '\\b(?:le |avant le |pour le )(\\d{1,2}|1er)\\b(?![a-z\\d]| ?(?:h\\b|h\\d|:)|[/.]\\d)'],
			['long', '\\b(?:pendant |durant )?(\\d{1,3}) ?(?:min|minutes?)\\b', 1], ['long', '\\b(?:pendant |durant )(\\d{1,2}|une) ?h(?:eures?)? ?(\\d{2})?\\b', 60], ['long', '\\b(\\d{1,2}|une) heures?\\b', 60],
			['time', '\\b(?:a |vers |pour )?(\\d{1,2})(?: ?h(?: ?(\\d{2})(?! ?min))?|:(\\d{2}))\\b', 'uhr'], ['word', '\\b(?:a )?(midi|minuit)\\b'], ['part', '\\b(?:le |dans la |en )?(matin|apres-midi|soir)\\b']
		], en: [
			['days', `\\b(?:from )?${mo} (\\d{1,2})(?:st|nd|rd|th)? ?(?:to|until|till|-|–) ?(?:${mo} )?(\\d{1,2})(?:st|nd|rd|th)?(?:,? ((?:19|20|21)\\d{2}))?\\b`, 'md'], ['range', '\\b(?:from |between )?(\\d{1,2})(?::(\\d{2}))? ?(am|pm)? ?(?:-|–|to|until|till|and) ?(\\d{1,2})(?::(\\d{2}))? ?(am|pm)\\b', 'ampm'], ['range', '\\b(?:from |between )?(\\d{1,2}):(\\d{2}) ?(?:-|–|to|until|till|and) ?(\\d{1,2}):(\\d{2})\\b', 'h'], ['all', '\\b(all[- ]day|the whole day)\\b'], ['travel', '\\btravel (\\d{1,3}) ?(?:min|minutes?)\\b'], ['remind', '\\bremind(?:er| me)? (\\d{1,2}) ?(min|minutes?|h|hours?|days?)(?: before)?\\b'], ['meet', '\\b(on meet|video call|online)\\b'],
			['every', '\\bevery (\\d+|two|three|four|five|ten) (days|weeks|months|years)\\b'], ['other', `\\bevery other ${wd}\\b`], ['repeat', '\\b(every day|daily)\\b', 'DAILY'], ['repeat', '\\b(every weekday|on weekdays|weekdays)\\b', 'WEEKDAYS'], ['repeat', '\\b(every other week|every 2 weeks|biweekly)\\b', 'BIWEEKLY'], ['repeat', '\\b(every week|weekly)\\b', 'WEEKLY'], ['repeat', '\\b(every month|monthly)\\b', 'MONTHLY'], ['repeat', '\\b(every year|yearly|annually)\\b', 'YEARLY'], ['onday', `\\bevery ${wd}\\b`],
			['day', '\\b(the day after tomorrow)\\b', (m, t) => plus(t, 2)], ['day', '\\b(tomorrow)\\b', (m, t) => plus(t, 1)], ['day', '\\b(today)\\b', (m, t) => t], ['daypart', '\\b(tonight|this evening|this afternoon|this morning)\\b'], ['day', '\\b(next week)\\b', (m, t) => weekday(t, 0)], ['day', '\\b(this weekend|at the weekend|on the weekend)\\b', (m, t) => weekday(t, 5, true)], ['day', '\\b(next month)\\b', (m, t) => months(first(t), 1)], ['day', `\\b(?:on |next )?${wd}\\b`, (m, t) => weekday(t, at(m))],
			['in', '\\bin (\\d+|an?|one|two|three|four|five|ten) (days?|weeks?|months?|hours?|h|minutes?|mins?)\\b'], ['date_m', `\\b(?:on )?${mo} (\\d{1,2})(?:st|nd|rd|th)?(?:,? ((?:19|20|21)\\d{2}))?\\b`, 'md'], ['date_m', `\\b(?:on )?(\\d{1,2})(?:st|nd|rd|th)? ${mo}(?: ((?:19|20|21)\\d{2}))?\\b`], ['date_n', '\\b(?:on )?(\\d{1,2})/(\\d{1,2})(?:/((?:19|20|21)\\d{2}|\\d{2}))?\\b(?!\\d)'], ['eom', '\\b(?:at the |by the |by )?end of (?:the )?month\\b'], ['dom', '\\b(?:on |by )?the (\\d{1,2})(?:st|nd|rd|th)\\b'], ['dom', '\\bon the (\\d{1,2})\\b(?! ?(?::|/|\\d|am|pm))'],
			['long', '\\b(?:for )?(\\d{1,3}) ?(?:min|mins|minutes?)\\b', 1], ['long', '\\b(?:for )?(\\d{1,2}|an) ?(?:h|hrs?|hours?)\\b', 60],
			['time', '\\b(?:at |by )?(\\d{1,2})(?::(\\d{2}))? ?(am|pm)\\b', 'ampm'], ['time', '\\b(?:at |by )?(\\d{1,2}):(\\d{2})\\b'], ['word', '\\b(?:at )?(noon|midnight)\\b'], ['part', '\\b(?:in the )?(morning|afternoon|evening|night)\\b']
		], de: [
			['days', `\\b(?:vom |von )?(\\d{1,2})\\.? ?${mo}? ?bis (?:zum )?(\\d{1,2})\\.? ?${mo}(?: ((?:19|20|21)\\d{2}))?\\b`], ['range', '\\b(?:von |zwischen )?(\\d{1,2})(?::(\\d{2}))?(?: ?uhr)? ?(?:-|–|bis|und) ?(\\d{1,2})(?::(\\d{2}))? ?uhr\\b', 'h'], ['range', '\\b(?:von |zwischen )?(\\d{1,2}):(\\d{2}) ?(?:-|–|bis|und) ?(\\d{1,2}):(\\d{2})\\b', 'h'], ['all', '\\b(ganztagig|ganztags|den ganzen tag)\\b'], ['travel', '\\b(?:fahrt|weg) (\\d{1,3}) ?(?:min|minuten?)\\b'], ['remind', '\\berinner(?:ung|e mich)? (\\d{1,2}) ?(min|minuten?|std|stunden?|tage?)(?: vorher)?\\b'], ['meet', '\\b(per video|videoanruf|online|uber meet)\\b'],
			['other', `\\bjeden zweiten ${wd}\\b`], ['every', '\\balle (\\d+|zwei|drei|vier|funf|zehn) (tage|wochen|monate|jahre)\\b'], ['repeat', '\\b(taglich|jeden tag)\\b', 'DAILY'], ['repeat', '\\b(werktags|an werktagen)\\b', 'WEEKDAYS'], ['repeat', '\\b(alle zwei wochen|alle 2 wochen|zweiwochentlich)\\b', 'BIWEEKLY'], ['repeat', '\\b(wochentlich|jede woche)\\b', 'WEEKLY'], ['repeat', '\\b(monatlich|jeden monat)\\b', 'MONTHLY'], ['repeat', '\\b(jahrlich|jedes jahr)\\b', 'YEARLY'], ['onday', `\\bjeden ${wd}\\b`],
			['day', '\\b(ubermorgen)\\b', (m, t) => plus(t, 2)], ['daypart', '\\b(heute (?:morgen|mittag|nachmittag|abend))\\b'], ['day', '\\b(morgen)\\b', (m, t) => plus(t, 1)], ['day', '\\b(heute)\\b', (m, t) => t], ['day', '\\b(nachste woche)\\b', (m, t) => weekday(t, 0)], ['day', '\\b(am wochenende)\\b', (m, t) => weekday(t, 5, true)], ['day', '\\b(nachsten monat)\\b', (m, t) => months(first(t), 1)], ['day', `\\b(?:am |nachsten |nachste )?${wd}\\b`, (m, t) => weekday(t, at(m))],
			['in', '\\bin (\\d+|einem|einer|zwei|drei|vier|funf|zehn) (tagen?|wochen?|monaten?|monat|stunden?|minuten?)\\b'], ['date_m', `\\b(?:am )?(\\d{1,2})\\. ?${mo}(?: ((?:19|20|21)\\d{2}))?\\b`], ['date_n', '\\b(?:am )?(\\d{1,2})\\.(\\d{1,2})\\.((?:19|20|21)\\d{2}|\\d{2}(?!\\d))?'], ['eom', '\\b(?:am |zum |bis )?(?:monatsende|ende des monats)\\b'], ['dom', '\\b(?:am |bis zum |zum )(\\d{1,2})\\.(?! ?\\d)'],
			['long', '\\b(\\d{1,3}) ?(?:min|minuten?)(?: lang)?\\b', 1], ['long', '\\b(\\d{1,2}|einer?) ?(?:std|stunden?)(?: lang)?\\b', 60],
			['time', '\\b(?:um )?(\\d{1,2})(?:[:.](\\d{2}))? ?uhr(?: (\\d{2}))?\\b', 'uhr'], ['time', '\\b(?:um )?(\\d{1,2}):(\\d{2})\\b'], ['part', '\\b(?:am )?(fruh|mittag|nachmittag|abend)s?\\b']
		] }[lang];
		return (cache[lang] = R.map(r => [r[0], new RegExp(r[1], 'g'), r[2]]));
	}
	const HOW = { WEEKDAYS: 'FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR', DAILY: 'FREQ=DAILY', WEEKLY: 'FREQ=WEEKLY', BIWEEKLY: 'FREQ=WEEKLY;INTERVAL=2', MONTHLY: 'FREQ=MONTHLY', YEARLY: 'FREQ=YEARLY' };
	const iso = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
	/** How long it lasts when nothing says so, by the words of the title (minutes) */
	const USUAL = [[/\b(dejeuner|diner|lunch|dinner|mittagessen|abendessen|brunch)\b/, 75], [/\b(appel|call|anruf|cafe|coffee|kaffee|stand-?up)\b/, 30], [/\b(cinema|film|concert|spectacle|movie|kino|konzert)\b/, 150], [/\b(dentiste|medecin|dentist|doctor|zahnarzt|arzt|coiffeur|hairdresser|friseur)\b/, 45], [/\b(fete|anniversaire|party|soiree|feier)\b/, 180]];
	/** Letters written out: the engine of Plume (Qt) knows no \p{L} */
	const UP = 'A-Z\\u00c0-\\u00d6\\u00d8-\\u00de\\u0106\\u010c\\u0141\\u0152\\u015a\\u0160\\u0178\\u017d\\u0391-\\u03a9\\u0410-\\u042f', LET = 'A-Za-z\\u00aa\\u00b5\\u00ba\\u00c0-\\u00d6\\u00d8-\\u00f6\\u00f8-\\u024f\\u0370-\\u03ff\\u0400-\\u04ff';
	const PLACE = { fr: `(^|\\s)(au |à la |à l['’]|aux |chez )(?=[${UP}\\d])([^,#@]+?)(?=\\s(?:avec|le \\d|#)|\\s*[,#@]|\\s*$)`, en: `(^|\\s)(at (?:the )?)(?=[${UP}])([^,#@]+?)(?=\\s(?:with|on|#)|\\s*[,#@]|\\s*$)`, de: `(^|\\s)(im |in der |beim |bei )(?=[${UP}])([^,#@]+?)(?=\\s(?:mit|am|um|#)|\\s*[,#@]|\\s*$)` };
	Object.keys(PLACE).forEach(k => { PLACE[k] = new RegExp(PLACE[k], 'g'); });
	const silentSpans = [];
	/** Read in the language of the page; in another one when it understands clearly more of it */
	C.parse = function (text, o) {
		o = o || {}; const lang = WD[o.lang] ? o.lang : 'fr', heard = r => r.spans.reduce((n, x) => n + (/^(day|time|minutes|repeat|travel|alarm)$/.test(x[2]) ? x[1] - x[0] : 0), 0); let best = one(text, o), n = heard(best);
		Object.keys(WD).forEach(l => { if (l === lang) { return; } const r = one(text, Object.assign({}, o, { lang: l })), k = heard(r); if (k > n + (n ? 2 : 0)) { best = r; n = k; } }); return best;
	};
	function one(text, o) {
		o = o || {}; const now = o.now || new Date(), keep = o.keep || [], lang = WD[o.lang] ? o.lang : 'fr', today = new Date(now.getFullYear(), now.getMonth(), now.getDate()), f = fold(text), taken = new Array(text.length).fill(''), silent = [];
		const out = { title: '', day: '', days: 1, start: null, end: null, minutes: 0, all: false, repeat: '', rrule: '', cal: null, place: '', who: [], meet: false, travel: 0, alarm: null, spans: [] }; let day = null, time = null, end = null, again = null;
		const free = (a, b) => { for (let i = a; i < b; i++) { if (taken[i]) { return false; } } return true; }, take = (m, k) => { const a = m.index, b = a + m[0].length; if (!free(a, b)) { return false; } taken.fill(k, a, b); return true; }, want = k => !keep.includes(k);
		const real = (y, m, d) => { const x = new Date(y, m - 1, d); return m >= 1 && m <= 12 && x.getDate() === d ? x : null; }, hm = (h, m) => +h <= 24 && (+m || 0) < 60 ? +h * 60 + (+m || 0) : null;
		// an address of a call, or any other, is not words to read
		let link; const URLS = /https?:\/\/\S+/g; while ((link = URLS.exec(text))) { if (take(link, 'url')) { out.url = link[0]; } }
		// where: @ Café Central; which agenda: #work
		const each = (re, k, fn) => { if (!want(k)) { return; } let m; while ((m = re.exec(text))) { m.index += m[1].length; m[0] = m[0].slice(m[1].length); if (free(m.index, m.index + m[0].length) && fn(m) !== false) { take(m, k); } } };
		each(new RegExp('(^|\\s)#([' + LET + '\\d][' + LET + '\\d_\\-/]{0,40})', 'g'), 'cal', m => { const w = fold(m[2]).replace(/[^a-z0-9]/g, ''), n = c => fold(c.name).replace(/[^a-z0-9]/g, ''), c = (o.cals || []).find(x => n(x) === w) || (o.cals || []).find(x => n(x).startsWith(w)) || (o.cals || []).find(x => n(x).includes(w)); if (!c || !w || out.cal) { return false; } out.cal = c; });
		function read(l) {
			for (const [kind, re, value] of [['iso', ISO]].concat(rules(l))) {
				re.lastIndex = 0; let m;
				while ((m = re.exec(f))) {
					if (!free(m.index, m.index + m[0].length)) { continue; }
					if (kind === 'days' && !day && want('day')) { let d1, m1, d2, m2, y = m[5]; if (value === 'md') { m1 = m[1]; d1 = m[2]; m2 = m[3] || m[1]; d2 = m[4]; } else { d1 = m[1]; m2 = m[4]; m1 = m[2] || m2; d2 = m[3]; } const at = (d, w, yy) => real(yy, moOf(l, w) + 1, d === '1er' ? 1 : +d); let a = at(d1, m1, y ? +y : today.getFullYear()), b = at(d2, m2, y ? +y : today.getFullYear()); if (!a || !b) { continue; } if (!y && b < today) { a = at(d1, m1, today.getFullYear() + 1); b = at(d2, m2, today.getFullYear() + 1); } if (a > b) { b = new Date(b.getFullYear() + 1, b.getMonth(), b.getDate()); } const n = Math.round((b - a) / 864e5) + 1; if (n < 2 || n > 370) { continue; } take(m, 'day'); day = a; out.days = n; out.all = true; }
					else if (kind === 'range' && time === null && want('time')) { let a, b; if (value === 'ampm') { const h = (x, s) => x % 12 + (s === 'pm' ? 12 : 0), s2 = m[6]; b = hm(h(+m[4], s2), m[5]); a = hm(h(+m[1], m[3] || s2), m[2]); if (!m[3] && a >= b) { a = hm(h(+m[1], s2 === 'pm' ? 'am' : 'pm'), m[2]); } } else { a = hm(m[1], m[2]); b = hm(m[3], m[4]); } if (a === null || b === null || a > 1439) { continue; } if (b <= a) { if (a < 720) { continue; } b += 1440; } take(m, 'time'); time = a; end = b; }
					else if (kind === 'all' && time === null && want('time')) { take(m, 'time'); out.all = true; }
					else if (kind === 'travel' && !out.travel) { take(m, 'travel'); out.travel = Math.min(600, +m[1]); }
					else if (kind === 'remind' && out.alarm === null) { take(m, 'alarm'); out.alarm = +m[1] * (/^m/.test(m[2]) ? 1 : /^[jdt]/.test(m[2]) ? 1440 : 60); }
					else if (kind === 'meet' && !out.meet && want('meet')) { take(m, 'meet'); out.meet = true; }
					else if (kind === 'repeat' && !out.repeat && want('repeat')) { take(m, 'repeat'); out.repeat = HOW[value]; }
					else if (kind === 'every' && !out.repeat && want('repeat')) { const c = num(m[1]), u = m[2]; if (!c) { continue; } take(m, 'repeat'); out.repeat = 'FREQ=' + (/^(jour|day|tag)/.test(u) ? 'DAILY' : /^(semaine|week|woche)/.test(u) ? 'WEEKLY' : /^(mois|month|monat)/.test(u) ? 'MONTHLY' : 'YEARLY') + (c > 1 ? ';INTERVAL=' + c : ''); }
					else if ((kind === 'other' || kind === 'onday') && !out.repeat && want('repeat')) { take(m, 'repeat'); const i = WD[l].indexOf(m[1]); out.repeat = 'FREQ=WEEKLY' + (kind === 'other' ? ';INTERVAL=2' : '') + ';BYDAY=' + ['MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU'][i]; day = day || weekday(today, i, true); again = 7; }
					else if (kind === 'eom' && !day && want('day')) { take(m, 'day'); day = new Date(today.getFullYear(), today.getMonth() + 1, 0); }
					else if (kind === 'dom' && !day && want('day')) { const d = m[1] === '1er' ? 1 : +m[1]; if (d < 1 || d > 31) { continue; } let x = null; for (let i = 0; i < 13 && !x; i++) { const y = today.getFullYear(), k = today.getMonth() + i; if (d <= last(y, k) && new Date(y, k, d) >= today) { x = new Date(y, k, d); } } if (!x) { continue; } take(m, 'day'); day = x; }
					else if (kind === 'day' && !day && want('day')) {
						const w = m[0].match(new RegExp(alt(WD[l]))), i = w ? WD[l].indexOf(w[1]) : -1; let len = m[0].length; if (i >= 0) {      // « vendredi 25 », « lundi 4 mars »: the date it names wins
							const tail = f.slice(m.index + len), q = new RegExp('^,? (?:le |the |den )?(\\d{1,2}|1er)(?:st|nd|rd|th|\\.)?(?: ' + months0(l) + ')?(?: ((?:19|20|21)\\d{2}))?(?![\\w:]| ?(?:h\\b|h\\d|uhr|am\\b|pm\\b|min))').exec(tail), k = l === 'en' ? new RegExp('^,? ' + months0(l) + ' (\\d{1,2})(?:st|nd|rd|th)?(?:,? ((?:19|20|21)\\d{2}))?\\b').exec(tail) : null; let x = null;
							if (k) { x = real(k[3] ? +k[3] : today.getFullYear(), moOf(l, k[1]) + 1, +k[2]); if (x && !k[3] && x < today) { x = real(today.getFullYear() + 1, moOf(l, k[1]) + 1, +k[2]); } } else if (q) { const d = q[1] === '1er' ? 1 : +q[1]; if (q[2]) { const mo = moOf(l, q[2]) + 1; x = real(q[3] ? +q[3] : today.getFullYear(), mo, d); if (x && !q[3] && x < today) { x = real(today.getFullYear() + 1, mo, d); } } else { for (let j = 0; j < 13 && !x; j++) { const y = real(new Date(today.getFullYear(), today.getMonth() + j, 1).getFullYear(), (today.getMonth() + j) % 12 + 1, d); if (y && y >= today) { x = y; } } } }
							if (x && free(m.index, m.index + len + (k || q)[0].length)) { m[0] = text.slice(m.index, m.index + len + (k || q)[0].length); take(m, 'day'); day = x; continue; } again = /prochain|next|nachst/.test(m[0]) ? 0 : 7; if (i === (today.getDay() + 6) % 7 && again) { take(m, 'day'); day = today; continue; }
						} take(m, 'day'); day = value(m, today);
					}
					else if (kind === 'daypart' && want('day')) { take(m, 'day'); const w = m[1].split(' ').pop(); day = day || today; again = null; if (time === null && want('time')) { const [h, mi] = (PARTS[w] || '19:00').split(':'); silent.push(+h * 60 + +mi); } }
					else if (kind === 'in' && !day && want('day')) { const c = num(m[1]), u = m[2]; if (!c) { continue; } take(m, 'day'); if (/^(h|stund)/.test(u) || /^min/.test(u)) { const x = new Date(+now + c * (/^min/.test(u) ? 6e4 : 36e5)); day = new Date(x.getFullYear(), x.getMonth(), x.getDate()); time = x.getHours() * 60 + Math.round(x.getMinutes() / 5) * 5; } else { day = /^(semaine|week|woche)/.test(u) ? plus(today, 7 * c) : /^(mois|month|monat)/.test(u) ? months(today, c) : plus(today, c); } }
					else if (kind === 'iso') { const x = !day && want('day') && real(+m[1], +m[2], +m[3]); if (!x) { continue; } take(m, 'day'); day = x; }
					else if ((kind === 'date_m' || kind === 'date_n') && !day && want('day')) { let d, k; const y = m[3] && (m[3].length === 2 ? '20' + m[3] : m[3]); if (kind === 'date_m') { d = value === 'md' ? m[2] : m[1]; k = moOf(l, value === 'md' ? m[1] : m[2]) + 1; d = d === '1er' ? 1 : +d; } else { d = +(o.monthFirst ? m[2] : m[1]); k = +(o.monthFirst ? m[1] : m[2]); } let x = real(y ? +y : today.getFullYear(), k, d); if (!x) { continue; } if (!y && x < today) { x = real(today.getFullYear() + 1, k, d); if (!x) { continue; } } take(m, 'day'); day = x; }
					else if (kind === 'long' && !out.minutes && want('minutes')) { const c = num(m[1]) * value + (+m[2] || 0); if (c < 5 || c > 1440) { continue; } take(m, 'minutes'); out.minutes = c; }
					else if (kind === 'time' && time === null && want('time')) { let h = +m[1]; const mi = +(m[2] || (value === 'uhr' && m[3]) || 0); if (value === 'ampm') { h = h % 12 + (m[3] === 'pm' ? 12 : 0); } if (h > 23 || mi > 59) { continue; } take(m, 'time'); time = h * 60 + mi; }
					else if (kind === 'word' && time === null && want('time')) { take(m, 'time'); time = /midi|noon/.test(m[1]) ? 720 : 0; }
					else if (kind === 'part' && want('time') && day) { if (time === null) { const [h, mi] = PARTS[m[1]].split(':'); take(m, 'time'); silent.push(+h * 60 + +mi); } }
				}
			}
		}
		read(lang);
		if (time === null && silent.length) { time = silent[0]; }
		if (want('place')) { let m; const at = /(^|\s)@\s*([^#@,]+?)(?=\s*[#@,]|\s*$)/g; [at].concat([lang].concat(Object.keys(PLACE).filter(l => l !== lang)).map(l => PLACE[l])).forEach(re => { re.lastIndex = 0; while (!out.place && (m = re.exec(text))) { const a = m.index + m[1].length; let b = m.index + m[0].length, i = a; while (i < b && !taken[i]) { i++; } b = i; const w = text.slice(a, b).trim(), nm = (re === at ? w.slice(1) : /^chez /i.test(w) ? w : w.slice(m[2].length)).trim(); if (nm.length < 2 || (o.people || []).some(p => p.name && fold(p.name) === fold(nm) && re === at)) { continue; } out.place = nm.charAt(0).toUpperCase() + nm.slice(1); taken.fill('place', a, a + w.length); } }); }
		// people we know, after « avec »: named, and still words of the title
		const said = new Set(); if (want('who') && (o.people || []).length) { const m = /(?:^|\s)(avec|with|mit)\s/.exec(f); if (m) { let at = m.index + m[0].length; for (let k = 0; k < 6; k++) { const rest = f.slice(at); let hit = null, len = 0; for (const p of o.people) { const n = fold(p.name || '').trim(); if (!n) { continue; } for (const w of [n, n.split(/\s+/)[0]]) { if (w.length > 1 && w.length > len && rest.startsWith(w) && !new RegExp('[' + LET + '\\d]').test(rest[w.length] || ' ')) { hit = p; len = w.length; } } } if (!hit || said.has(hit.email)) { break; } said.add(hit.email); out.who.push(hit); silentSpans.push([at, at + len]); at += len; const nx = /^\s*(?:,|et|and|und|&)\s*/.exec(f.slice(at)); if (!nx || !nx[0].trim()) { break; } at += nx[0].length; } } }
		if (time !== null && !day) { day = time > now.getHours() * 60 + now.getMinutes() || out.repeat ? today : plus(today, 1); } if (day && again === 7 && +day === +today && time !== null && time <= now.getHours() * 60 + now.getMinutes()) { day = plus(day, 7); }
		if (out.repeat && !day) { day = today; } if (out.all && time !== null) { out.all = false; }
		const clean = s => s.replace(/^[ ,;:–-]+|[ ,;:–-]+$/g, ''), words = clean(Array.from({ length: text.length }, (_, i) => taken[i] ? ' ' : text[i]).join('').replace(/\s+\.(?=\s|$)/g, ' ').replace(/\s+/g, ' ')).split(' ');
		while (words.length && DANGLING.includes(fold(words[words.length - 1]).trim().replace(/^[.,]+|[.,]+$/g, ''))) { words.pop(); }
		out.title = clean(words.join(' ')); { const w = /^\s*(midi|noon|mittag)(?= (?:avec|with|mit) )/.exec(f); if (w && /^(avec|with|mit) /i.test(out.title)) { out.title = text.trim().slice(0, w[1].length) + ' ' + out.title; } }   // « Midi avec Léa » keeps its first word
		if (out.title) { out.title = out.title.charAt(0).toUpperCase() + out.title.slice(1); } out.day = day ? iso(day) : ''; out.ok = !!day; out.rrule = out.repeat; out.usual = (USUAL.find(u => u[0].test(f)) || [0, 0])[1];
		if (out.rrule === 'FREQ=WEEKLY' && day) { out.rrule += ';BYDAY=' + ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'][day.getDay()]; } if (time !== null) { out.start = time; out.end = end !== null ? end : out.minutes ? time + out.minutes : null; }
		const marks = taken.slice(); silentSpans.forEach(([a, b]) => { for (let i = a; i < b; i++) { if (!marks[i]) { marks[i] = 'who'; } } }); silentSpans.length = 0;
		for (let i = 0; i < marks.length; i++) { if (marks[i]) { const l = out.spans[out.spans.length - 1]; if (l && l[1] === i && l[2] === marks[i]) { l[1]++; } else { out.spans.push([i, i + 1, marks[i]]); } } }
		return out;
	}
})(HOLD);
function parse(text, o) { return HOLD.OrAgenda.parse(text, o) }
function fold(text) { return HOLD.OrAgenda.foldSame(text) }
