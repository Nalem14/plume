// What moves a part, a chapter or a scene, wherever it is shown (the column of « Écrire », the plan): the same menus. go(key, o): shows a scene.
import QtQuick

QtObject {
    id: moves
    property var chooser                              // the Choose it opens
    property var go
    property bool readOnly: false

    function part(item, p, at) {
        chooser.show(item, [{ icon: "edit", text: books.t.rename, run: () => book.ask(books.t.partName, p.own, books.t.partName, v => books.renamePart(p.part, v), true) },
            { icon: "plus", text: books.t.newChapter, run: () => go(books.addChapter(p.last), { title: true }) },
            p.parts > 1 ? { icon: "unite", text: books.t.partOff, sub: books.t.partOff_s, run: () => books.dropPart(p.part) } : null], at)
    }
    // c: {chapter, own, chapters, begins}
    function chapter(item, c, at) {
        chooser.show(item, [{ icon: "edit", text: books.t.rename, run: () => book.ask(books.t.chapterName, c.own, books.t.chapterNone, v => books.renameChapter(c.chapter, v), true) },
            { icon: "plus", text: books.t.newScene, run: () => go(books.addScene(c.chapter, ""), {}) }, { icon: "plus", text: books.t.newChapterAfter, run: () => go(books.addChapter(c.chapter), { title: true }) },
            { icon: "flag", text: books.t.partHere, off: !!c.begins, run: () => book.ask(books.t.partName, "", books.t.partName, v => books.beginPart(c.chapter, v), true) }, { line: true },
            { icon: "chevronUp", text: books.t.moveUp, off: c.chapter < 1, run: () => books.moveChapter(c.chapter, c.chapter - 1, false) }, { icon: "chevronDown", text: books.t.moveDown, off: c.chapter >= c.chapters - 1, run: () => books.moveChapter(c.chapter, c.chapter + 1, true) },
            c.chapter > 0 ? { icon: "unite", text: books.t.chapterUnite, run: () => books.uniteChapter(c.chapter) } : null, { line: true }, { icon: "trash", text: books.t.chapterDelete, danger: true, run: () => dropChapter(c.chapter) }], at)
    }
    function dropChapter(n) {
        const ask = books.dropChapterAsk(n), run = () => { const key = books.dropChapter(n); if (key) go(key, { top: true, focus: false }) }
        if (ask) book.confirm(books.t.chapterDelete, ask, books.t["delete"], run); else run()
    }
    // s: {key, own, status, first (the first of the book)}
    function scene(item, s, at) {
        const every = books.scenes(), i = every.findIndex(x => x.key === s.key)
        chooser.show(item, [{ icon: "edit", text: books.t.rename, run: () => book.ask(books.t.sceneName, s.own, books.t.sceneNameHint, v => books.setCard(s.key, "title", v), true) },
            { icon: "info", text: books.t.sceneCard, run: () => card(s.key) },
            { icon: "flag", text: books.t.state, menu: () => books.choices.states.map((x, k) => ({ text: x, checked: s.status === k, run: () => books.setCard(s.key, "status", k) })) },
            { icon: "move", text: books.t.moveTo, menu: () => books.places().map(p => p.head ? { head: p.head } : { text: p.text, run: () => books.moveScene(s.key, p.chapter, -1) }) }, { line: true },
            { icon: "plus", text: books.t.newSceneAfter, run: () => go(books.addScene(-1, s.key), {}) }, i > 0 ? { icon: "unite", text: books.t.sceneUnite, run: () => { const to = books.uniteScene(s.key); if (to) go(to, {}) } } : null, { line: true },
            { icon: "link", text: books.t.copyLink, off: !books.head.address, run: () => { if (books.link(s.key)) win.toast.show(books.t.linkCopied) } }, { icon: "history", text: books.t.versions, run: () => book.versions(s.key) }, { line: true },
            { icon: "trash", text: books.t.sceneDelete, danger: true, run: () => { const next = books.removeScene(s.key); if (next) go(next, { focus: false }) } }], at)
    }
    signal cardAsked(string key)
    function card(key) { cardAsked(key) }
}
