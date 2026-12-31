// The colours of the Book mode: the ones of the cards (klein, vdg, safran, prune, teal, as on the web), the states of a scene, the covers.
.pragma library
.import "../palette.js" as Palette

function ink(theme, name) { return name ? (theme.dark ? Palette.dark : Palette.light).lines[name] || theme.c.muted : theme.c.muted }
function tint(theme, name) { return name ? (theme.dark ? Palette.dark : Palette.light).tints[name] || theme.c.hover : theme.c.hover }
function field(theme) { return (theme.dark ? Palette.dark : Palette.light).field }
function grid(theme) { return (theme.dark ? Palette.dark : Palette.light).grid }
// an idea, being written, first draft, done
function state(theme, n) { return n === 1 ? ink(theme, "safran") : n === 2 ? ink(theme, "teal") : n === 3 ? theme.c.ok : theme.c.muted }
function line(theme, color) { return /^state/.test(color) ? state(theme, Number(color.slice(5))) : ink(theme, color) }
// a cover is the same object at night
var covers = { klein: ["#002FA7", "#FFFFFF", "#F0A202"], safran: ["#F0A202", "#1C1400", "#7A3B6E"], prusse: ["#0F2440", "#FFFFFF", "#F0A202"], vdg: ["#2F7D6D", "#FFFFFF", "#F0A202"], prune: ["#7A3B6E", "#FFFFFF", "#F0A202"], paper: ["#EDF0F5", "#0F2440", "#B8331B"] }
