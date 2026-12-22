// What an AI or someone else wrote, shown as Markdown: Qt fetches the pictures of a text as soon as it is drawn, so a
// mail that makes Ornis write ![x](https://elsewhere/?what-it-read) would send it there with nobody clicking. A
// picture becomes its link (one decides to open it) and no HTML gets through. Everywhere, code included: what counts
// as code here and for Qt may differ.
.pragma library

function noPictures(markdown) {
    return String(markdown || "")
        .replace(/!\[\s*\]/g, "[image]")
        .replace(/!\[/g, "[")
        .replace(/<(?!https?:|mailto:)(?=[a-z!\/?])/gi, "<\u200B")
}
