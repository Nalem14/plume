// From a sentence to an event, as in the browser (agenda-head.js): what it says, when that is, the fields to write.
// Not a library: it reads `agenda` and `plume` of the component that imports it.
.import "say.js" as Say
.import "words.js" as W
.import "../components/dates.js" as D

function read(text, folk) {
    const r = Say.parse(text, { lang: plume.lang, now: new Date(), people: folk || [],
                             cals: agenda.calendars.filter(c => !c.readonly).map(c => ({ id: c.id, name: c.name })) })
    r.cal = r.cal ? r.cal.id : 0                // « #Travail »: the calendar's id
    return r
}
// What was understood → {day, to, start, end, all, auto (no hour was said), none (no room that day)}. « Coiffeur 15h » without a
// day is the day one is looking at (seen). like: an event of the past written the same way
function when(r, like, seen) {
    const today = D.iso(new Date())
    const len = r.minutes || (like && like.minutes) || r.usual || agenda.web.prefs.minutes
    const said = r.day && (seen <= today || !r.spans || r.spans.some(x => x[2] === "day" || x[2] === "repeat"))
    const day = said ? r.day : seen || r.day, to = r.days > 1 ? W.plus(day, r.days - 1) : day
    if (r.all || (r.start === null && r.days > 1) || (r.start === null && like && like.allDay))
        return { day: day, to: to, all: true }
    if (r.start !== null)
        return { day: day, start: r.start, end: r.end !== null ? r.end : r.start + len }
    const f = agenda.web.freeTimes(day, len, 1)[0]
    return { day: day, start: f ? f[0] : 540, end: (f ? f[0] : 540) + len, auto: true, none: !f }
}
function moment(day, minutes) { const d = W.date(day); return new Date(d.getFullYear(), d.getMonth(), d.getDate(), 0, minutes) }
function times(w) {
    return w.all ? { allDay: true, start: w.day, end: W.plus(w.to || w.day, 1) }
                 : { allDay: false, start: D.isoLocal(moment(w.day, w.start)), end: D.isoLocal(moment(w.day, w.end)) }
}
function seconds(day, minutes) { return Math.round(moment(day, minutes).getTime() / 1000) }
// The hours of the sentence written again: what is read stays what is added
function retime(text, r, start, end) {
    r.spans.filter(x => x[2] === "time").reverse().forEach(([a, b]) => { text = text.slice(0, a) + text.slice(b) })
    const at = m => plume.lang === "fr" ? Math.floor(m / 60) + "h" + (m % 60 ? D.pad(m % 60) : "") : W.hm(m)
    return (text.replace(/\s+/g, " ").trim() + " " + at(start) + "-" + at(end)).trim()
}
function redate(text, r, day) {
    r.spans.filter(x => x[2] === "day").reverse().forEach(([a, b]) => { text = text.slice(0, a) + text.slice(b) })
    return text.replace(/\s+/g, " ").trim() + " " + W.fmt(day, (plume.lang === "de" ? "d. MMMM" : "d MMMM") + (day.slice(0, 4) === String(new Date().getFullYear()) ? "" : " yyyy"))
}
function fold(text) { return Say.fold(text) }
