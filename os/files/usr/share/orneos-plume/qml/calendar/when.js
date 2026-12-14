// What a typed phrase says of its event, in French, English or German, whatever the language of Plume:
// « Dentiste demain 18h30 », « Sport tous les lundis de 7h à 8h », « Call with Tom friday 3pm for 45 min #Work »,
// « Mittagessen morgen um 12 Uhr @ Café Central ». Read here, at once, as the title is typed: nothing is sent.
// parse(text, now, calendars) → { title, day (Date|null), start, end (minutes of the day|null), minutes (length|null),
//   allDay, freq ("DAILY"|"WEEKLY"|""), calendarId, location, rest (the words understood, as typed), bits (shown) }
.pragma library

const WEEKDAYS = [
    ["dimanche", "sunday", "sonntag"], ["lundi", "monday", "montag"], ["mardi", "tuesday", "dienstag"],
    ["mercredi", "wednesday", "mittwoch"], ["jeudi", "thursday", "donnerstag"], ["vendredi", "friday", "freitag"],
    ["samedi", "saturday", "samstag", "sonnabend"]]
const MONTHS = [
    ["janvier", "janv", "january", "januar", "jan"], ["fevrier", "fevr", "fev", "february", "februar", "feb"],
    ["mars", "march", "marz", "maerz", "mar"], ["avril", "april", "avr", "apr"], ["mai", "may"],
    ["juin", "june", "juni", "jun"], ["juillet", "juil", "july", "juli", "jul"], ["aout", "august", "aug"],
    ["septembre", "september", "sept", "sep"], ["octobre", "october", "oktober", "oct", "okt"],
    ["novembre", "november", "nov"], ["decembre", "december", "dezember", "dec", "dez"]]

function alt(words) { return words.slice().sort((a, b) => b.length - a.length).join("|") }
const WD = alt([].concat(...WEEKDAYS))
const MO = alt([].concat(...MONTHS))
// a time: 18h, 18h30, 18 h 30, 18:30, 6pm, 6:30 pm, 18 Uhr, 18.30 Uhr
const T = "(\\d{1,2})(?:\\s?(?:h|:)\\s?(\\d{2})?|\\.(\\d{2})(?=\\s?uhr))?(?:\\s?(am|pm|a\\.m\\.|p\\.m\\.|uhr))?"
const LEAD = "(?:(?:a|at|um|vers|for|ab|des|le|on|am|ce|this|diesen|diesem|den)\\s+)?"

// one letter for one letter (the indices of the phrase stay those of what was typed): no accents, lower case
function fold(text) {
    let out = ""
    for (const ch of text) {
        const f = ch === "’" ? "'" : ch === "ß" ? "s" : ch.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
        out += (f || " ")[0]
        if (ch.length === 2)
            out += " "
    }
    return out
}
function day0(d) { return new Date(d.getFullYear(), d.getMonth(), d.getDate()) }
function addDays(d, n) { return new Date(d.getFullYear(), d.getMonth(), d.getDate() + n) }
function weekday(word) { return WEEKDAYS.findIndex(w => w.indexOf(word) >= 0) }
function month(word) { return MONTHS.findIndex(m => m.indexOf(word.replace(/\.$/, "")) >= 0) }
// minutes of the day of a time match (null: not a time, a number alone)
function clock(h, m, m2, suffix, text) {
    const unit = /h|:/.test(text.replace(/^\D*\d{1,2}/, "").slice(0, 3)) || !!suffix || m2 !== undefined
    if (!unit)
        return null
    let hour = parseInt(h), minute = parseInt(m || m2 || "0")
    if (suffix && suffix[0] === "p" && hour < 12) hour += 12
    if (suffix && suffix[0] === "a" && hour === 12) hour = 0
    if (hour > 24 || minute > 59)
        return null
    return Math.min(24 * 60, hour * 60 + minute)
}
function number(word) {
    const n = parseInt(word)
    return isNaN(n) ? 1 : n          // un, une, one, a, einem, einer
}

function parse(text, now, calendars) {
    const out = { title: "", day: null, start: null, end: null, minutes: null, allDay: false, freq: "", calendarId: 0,
                  location: "", rest: "", bits: [] }
    text = String(text || "")
    now = now || new Date()
    let low = fold(text)
    const spans = []
    // take the first match of re (its whole length) out of the phrase; fn gets the match, returns false to leave it
    function take(re, fn) {
        const r = new RegExp(re, "g")
        let m
        while ((m = r.exec(low)) !== null) {
            if (m[0].trim() === "") { r.lastIndex++; continue }
            // the edge before the words (a space, a comma) is not part of them
            const lead = m[0].match(/^[^a-z0-9'@#]*/)[0].length
            const start = m.index + lead, end = m.index + m[0].replace(/\s+$/, "").length
            if (fn(m, text.slice(start, end)) === false) {
                r.lastIndex = m.index + 1
                continue
            }
            spans.push([start, end])
            low = low.slice(0, start) + " ".repeat(end - start) + low.slice(end)
            return true
        }
        return false
    }
    // the start of a word (V4 has no look-behind: the edge before it is matched, then left out), its end
    const B = "(?:^|[^\\w@#'])", E = "(?![\\w])"

    // where (after an @) and which calendar (#name)
    take("(?:^|\\s)@\\s*([^#@]+?)\\s*(?=#|$)", (m, raw) => { out.location = raw.replace(/^@\s*/, "").trim(); out.bits.push("@ " + out.location) })
    take("(?:^|\\s)#(\\S+)", (m, raw) => {
        const want = m[1].replace(/[^a-z0-9]/g, "")
        const cal = (calendars || []).find(c => fold(c.name).replace(/[^a-z0-9]/g, "").startsWith(want))
        if (!cal || !want)
            return false
        out.calendarId = cal.id
        out.bits.push(cal.name)
    })
    // repeated: every day, every Monday, every week
    take(B + "(?:tous les jours|chaque jour|every day|daily|jeden tag|taglich|quotidien(?:nement)?)" + E, () => { out.freq = "DAILY" })
    take(B + "(?:tous les|toutes les|chaque|every|jeden|jede|jeder)\\s+(" + WD + ")s?" + E, m => {
        out.freq = "WEEKLY"
        const wd = weekday(m[1])
        out.day = addDays(day0(now), (wd - now.getDay() + 7) % 7)
    })
    take(B + "(?:toutes les semaines|chaque semaine|every week|weekly|jede woche|wochentlich|hebdomadaire)" + E, () => { out.freq = "WEEKLY" })
    if (out.freq)
        out.bits.push(out.freq)
    // all day
    take(B + "(?:toute la journee|journee entiere|all[- ]day|ganztagig|ganztags|den ganzen tag)" + E, () => { out.allDay = true })
    // a range of hours: de 9h à 10h30, 9-10h, 9:00–10:30, from 9 to 10am, von 9 bis 10 Uhr
    take(B + "(?:(?:de|from|von|entre|between)\\s+)?" + T + "\\s*(?:-|–|—|a|to|bis|until|till|jusqu'a|et|and|und)\\s*" + T + E, m => {
        const both = m[0]
        const b = clock(m[5], m[6], m[7], m[8], both.slice(both.search(/\d/)).replace(/^\d{1,2}.*?(?:-|–|—|\sa\s|\sto\s|\sbis\s|\suntil\s|\still\s|jusqu'a|\set\s|\sand\s|\sund\s)\s*/, ""))
        if (b === null)
            return false
        // the first may have no unit (9-10h): the second's, or « pm » shared (9-11pm)
        let a = clock(m[1], m[2], m[3], m[4] || (m[8] && m[8][0] !== "u" ? m[8] : ""), both.slice(both.search(/\d/)))
        if (a === null)
            a = parseInt(m[1]) * 60 + parseInt(m[2] || "0")
        if (a > 24 * 60 || b <= a)
            return false
        out.start = a; out.end = b
    })
    // a length: pendant 2h, for 45 min, 1h30, 30 minutes, 2 heures, für 2 Stunden
    take(B + "(?:(pendant|durant|pour|for|fur|wahrend|duree)\\s+)?(\\d+(?:[.,]\\d+)?|une|un|one|an|a|eine|einer)\\s?"
         + "(minutes?|mins?|minuten|min|heures?|hours?|hrs?|stunden?|std|h)(?:\\s?(\\d{2}))?" + E, m => {
        const unit = m[3]
        if (/^\d/.test(m[2]) === false && !/^(heure|hour|stunde|minute)/.test(unit))
            return false
        if (unit === "h" && !m[1])
            return false                         // 18h is a time, « pendant 2h » a length
        const n = parseFloat(m[2].replace(",", ".")) || number(m[2])
        out.minutes = Math.round(/^m/.test(unit) ? n : n * 60 + parseInt(m[4] || "0"))
        if (out.minutes <= 0 || out.minutes > 14 * 24 * 60)
            return false
    })
    // a time: à 18h, 18h30, 18:30, 6pm, um 18 Uhr; midi / noon / mittags
    if (out.start === null)
        take(B + LEAD + T + E, m => {
            const t = clock(m[1], m[2], m[3], m[4], m[0].slice(m[0].search(/\d/)))
            if (t === null || t >= 24 * 60)
                return false
            out.start = t
        })
    if (out.start === null)
        take(B + LEAD + "(midi|noon|mittags?)" + E, () => { out.start = 12 * 60 })
    // a day: today, tomorrow, in 3 days, (next) Monday, 14/01, 14 janvier, January 14th, 14. Januar
    take(B + "(?:apres[- ]demain|day after tomorrow|ubermorgen|uebermorgen)" + E, () => { out.day = addDays(day0(now), 2) })
    take(B + "(?:aujourd'hui|aujourdhui|today|heute|ce soir|tonight|heute abend)" + E, m => {
        out.day = day0(now)
        if (/soir|night|abend/.test(m[0]) && out.start === null)
            out.start = 19 * 60
    })
    take(B + "(?:demain|tomorrow|morgen)" + E, () => { out.day = addDays(day0(now), 1) })
    take(B + "(?:dans|in)\\s+(\\d+|un|une|one|a|einem|einer)\\s+(jours?|days?|tagen?|semaines?|weeks?|wochen?)" + E, m => {
        const n = number(m[1])
        out.day = addDays(day0(now), /^(s|w)/.test(m[2]) ? n * 7 : n)
    })
    if (!out.day)
        take(B + "(?:(?:le|ce|on|this|am|next|prochain|nachsten|kommenden|nachster|kommender)\\s+)?(" + WD
             + ")(?:\\s+(prochain|next|qui vient))?" + E, m => {
            const wd = weekday(m[1])
            let n = (wd - now.getDay() + 7) % 7
            if (n === 0 && (/prochain|next|nachst|kommend/.test(m[0])))
                n = 7
            out.day = addDays(day0(now), n)
        })
    function dated(d, mo, y) {
        if (mo < 0 || mo > 11 || d < 1 || d > 31)
            return false
        let year = y ? parseInt(y) : now.getFullYear()
        if (year < 100) year += 2000
        let when = new Date(year, mo, d)
        if (when.getMonth() !== mo)
            return false
        if (!y && when < day0(now))
            when = new Date(year + 1, mo, d)
        out.day = when
    }
    take(B + "(?:(?:le|on|am|the)\\s+)?(\\d{1,2})(?:er|re|st|nd|rd|th|\\.)?\\s+(" + MO + ")\\.?(?:\\s+(\\d{4}))?" + E,
         m => dated(parseInt(m[1]), month(m[2]), m[3]))
    take(B + "(" + MO + ")\\.?\\s+(\\d{1,2})(?:st|nd|rd|th)?(?:,?\\s+(\\d{4}))?" + E, m => dated(parseInt(m[2]), month(m[1]), m[3]))
    take(B + "(?:(?:le|on|am|the)\\s+)?(\\d{1,2})[/.](\\d{1,2})(?:[/.](\\d{2,4}))?\\.?" + E, m => dated(parseInt(m[1]), parseInt(m[2]) - 1, m[3]))

    // the title: what is left, without the little words left hanging at its end (« Dentiste à », « Call on »)
    spans.sort((a, b) => a[0] - b[0])
    let title = "", from = 0
    for (const [a, b] of spans) {
        title += text.slice(from, a) + " "
        from = b
    }
    title += text.slice(from)
    title = title.replace(/\s+/g, " ").trim()
    for (;;) {
        const cut = title.replace(/(?:^|\s)(?:a|à|at|um|le|la|de|du|on|am|ce|this|for|pour|pendant|von|vom|from|in|dans|,|-|–)$/i, "").trim()
        if (cut === title)
            break
        title = cut
    }
    out.title = title.replace(/^[,\-–\s]+|[,\-–\s]+$/g, "")
    out.rest = spans.map(([a, b]) => text.slice(a, b)).join(" ")
    if (out.day)
        out.bits.unshift("day")
    if (out.start !== null)
        out.bits.unshift("time")
    return out
}
