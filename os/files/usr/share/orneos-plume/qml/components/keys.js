.pragma library
// A keyboard shortcut as the keyboard in front of the person says it: « Maj », « Suppr » in French, « Strg »,
// « Umschalt » in German, « Shift » in English, ⌥ ⇧ ⌘ on a Mac (Qt's Ctrl is the Command key there). The code writes it
// any way it likes (« Ctrl+Maj+E », « Ctrl+Shift+E »): buttons, menus and the shortcut sheet all pass here.

const NAMES = {
    ctrl: ["Ctrl", "Ctrl", "Strg", "⌘"], shift: ["Maj", "Shift", "Umschalt", "⇧"], alt: ["Alt", "Alt", "Alt", "⌥"],
    esc: ["Échap", "Esc", "Esc", "esc"], del: ["Suppr", "Delete", "Entf", "⌦"], enter: ["Entrée", "Enter", "Eingabe", "↩"],
    space: ["Espace", "Space", "Leertaste", "␣"], back: ["Retour arrière", "Backspace", "Rücktaste", "⌫"], tab: ["Tab", "Tab", "Tab", "⇥"],
    click: ["clic", "click", "Klick", "clic"]
}
const WORDS = {
    ctrl: "ctrl", strg: "ctrl", cmd: "ctrl", "⌘": "ctrl", shift: "shift", maj: "shift", umschalt: "shift", "⇧": "shift", alt: "alt", option: "alt", "⌥": "alt",
    esc: "esc", escape: "esc", "échap": "esc", del: "del", delete: "del", suppr: "del", entf: "del",
    enter: "enter", return: "enter", "entrée": "enter", eingabe: "enter", space: "space", espace: "space", leertaste: "space",
    backspace: "back", tab: "tab", clic: "click", click: "click", klick: "click"
}

function system() {
    const os = Qt.platform.os
    if (os === "osx" || os === "macos")
        return "mac"
    const lang = Qt.locale().name.slice(0, 2)
    return lang === "en" || lang === "de" ? lang : "fr"
}

// one key, or a chord (« Ctrl+Maj+E »); null when it is not one
function chord(text, where) {
    // « Ctrl++ » is the + key
    const parts = text.replace(/\+\+$/, "+\u0001").split("+").map(p => p.trim().replace("\u0001", "+"))
    const col = { fr: 0, en: 1, de: 2, mac: 3 }[where]
    const mods = [], keys = []
    for (let i = 0; i < parts.length; ++i) {
        const p = parts[i]
        const id = WORDS[p.toLowerCase()]
        if (id === "ctrl" || id === "shift" || id === "alt")
            mods.push(id)
        else if (id)
            keys.push(NAMES[id][col])
        else if (/^(F\d{1,2}|\S)$/.test(p))
            keys.push(p)
        else
            return null
    }
    if (keys.length > 1 || (!keys.length && parts.length > 1))
        return null
    if (where === "mac")
        return ["alt", "shift", "ctrl"].filter(m => mods.indexOf(m) >= 0).map(m => NAMES[m][3]).join("") + (keys[0] || "")
    return mods.map(m => NAMES[m][col]).concat(keys).join("+")
}

// a list of them (« Tab · Maj+Tab », « ↑ ↓ », « Ctrl N »), or the text as it is when it is not one
function keys(text, where) {
    const w = where || system()
    const spaced = String(text).trim().replace(/^(Ctrl|Strg) (?=\S+$)/, "Ctrl+")
    const out = spaced.split(/( · | \/ | … | )/).map((part, i) => i % 2 ? part : chord(part, w))
    return out.indexOf(null) >= 0 ? String(text) : out.join("")
}

// a tooltip that ends with its shortcut (« Nouvelle note  (Ctrl+N) »), or a phrase that names one (« maintenir Ctrl+Espace »)
function tip(text, where) {
    const out = String(text).replace(/\(([^()]+|[^()]*\()\)$/, (all, inside) => "(" + keys(inside, where) + ")")
    return out.replace(/\b(?:(?:Ctrl|Strg|Maj|Shift|Umschalt|Alt)\+)+[^\s,.;:()»”]+/g, found => keys(found, where))
}
