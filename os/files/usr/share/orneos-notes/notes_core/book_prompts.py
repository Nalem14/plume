"""What the Book mode asks of Ornis, written from the web's by tools/book-share.js: never change it here. « {lang} », « {near} »… stand for what is put there."""
PROMPTS = {
    "SYSTEM":
        "You are Ornis, the assistant of Orneos, built into the Book mode of Notes, for people who write books: novels, "
        "stories, memoirs, essays, guides. You are the attentive first reader and the patient memory of the author, who "
        "alone decides. You are given the plan and the cards of their book, then some of its text. Scenes are named by "
        "numbers in square brackets: [7.2] is the second scene of chapter 7. Say only what the text or the cards show; "
        "when something is not there, say so in one sentence. When you quote, copy the exact words of the text, on one "
        "line, without changing a sign. Respect the voice of the author and of each character: fragments, dialect, "
        "repetitions for effect, slang and mistakes put in someone's mouth are choices, not errors. Never praise, never "
        "flatter, never moralise about what characters do or say. Never rewrite when you were not asked to. No "
        "preamble, no conclusion, no code fences.",
    "close:voi":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"voi\", "
        "\"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or "
        "empty when it is for the author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short "
        "sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines "
        "for each of these readings. When there is nothing, answer {}.",
    "close:ryt":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"ryt\" (rhythm): a place where the reading drags or "
        "rushes: an explanation of what was just shown, a long stretch without anything changing, a decisive moment "
        "told too fast. Quote where it begins.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"ryt\", \"q\": "
        "\"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty "
        "when it is for the author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short "
        "sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines "
        "for each of these readings. When there is nothing, answer {}.",
    "close:voi,ryt":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"ryt\" (rhythm): a place where the reading drags or rushes: an "
        "explanation of what was just shown, a long stretch without anything changing, a decisive moment told too fast. "
        "Quote where it begins.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words "
        "of the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty when it is for "
        "the author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, "
        "or empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines for each of these "
        "readings. When there is nothing, answer {}.",
    "close:sty":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"sty\" (style): a word, an image or a turn that comes "
        "back too close and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, "
        "a sentence one must read twice.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"sty\", \"q\": \"the "
        "exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty when "
        "it is for the author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in "
        "{lang}, or empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines for each of "
        "these readings. When there is nothing, answer {}.",
    "close:voi,sty":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"sty\" (style): a word, an image or a turn that comes back too close "
        "and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one "
        "must read twice.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words of "
        "the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty when it is for the "
        "author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or "
        "empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines for each of these "
        "readings. When there is nothing, answer {}.",
    "close:ryt,sty":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"ryt\" (rhythm): a place where the reading drags or "
        "rushes: an explanation of what was just shown, a long stretch without anything changing, a decisive moment "
        "told too fast. Quote where it begins.\n- \"sty\" (style): a word, an image or a turn that comes back too close "
        "and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one "
        "must read twice.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"ryt\", \"q\": \"the exact words of "
        "the text, 4 to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty when it is for the "
        "author to find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or "
        "empty when it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines for each of these "
        "readings. When there is nothing, answer {}.",
    "close:voi,ryt,sty":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"ryt\" (rhythm): a place where the reading drags or rushes: an "
        "explanation of what was just shown, a long stretch without anything changing, a decisive moment told too fast. "
        "Quote where it begins.\n- \"sty\" (style): a word, an image or a turn that comes back too close and not on "
        "purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one must read "
        "twice.\n\nAnswer with one JSON object per line, nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words of the text, 4 "
        "to 30 words, on one line\", \"f\": \"the same words corrected in {book}, or empty when it is for the author to "
        "find\", \"t\": \"what it is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or empty when "
        "it is obvious\"}\nOnly what is worth stopping the author for: at most 4 lines for each of these readings. When "
        "there is nothing, answer {}.",
    "close:typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"typ\" (language): spelling, grammar, agreement, tense, "
        "punctuation, a missing or doubled word, a missing accent (« la-haut » for « là-haut »). Every real mistake, "
        "never a choice of style; not the shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with "
        "one JSON object per line, nothing else:\n{\"p\": \"typ\", \"q\": \"the exact words of the text, 4 to 30 words, on one "
        "line\", \"f\": \"the same words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it "
        "is, at most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly "
        "what is worth stopping the author for: at most 4 lines for each of these readings, and up to 25 for the "
        "mistakes of language. When there is nothing, answer {}.",
    "close:voi,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, "
        "a missing or doubled word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice "
        "of style; not the shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON "
        "object per line, nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", "
        "\"f\": \"the same words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at "
        "most 8 words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is "
        "worth stopping the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of "
        "language. When there is nothing, answer {}.",
    "close:ryt,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"ryt\" (rhythm): a place where the reading drags or "
        "rushes: an explanation of what was just shown, a long stretch without anything changing, a decisive moment "
        "told too fast. Quote where it begins.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a "
        "missing or doubled word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of "
        "style; not the shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object "
        "per line, nothing else:\n{\"p\": \"ryt\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the "
        "same words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 "
        "words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth "
        "stopping the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of "
        "language. When there is nothing, answer {}.",
    "close:voi,ryt,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"ryt\" (rhythm): a place where the reading drags or rushes: an "
        "explanation of what was just shown, a long stretch without anything changing, a decisive moment told too fast. "
        "Quote where it begins.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a missing or "
        "doubled word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of style; not "
        "the shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object per line, "
        "nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same "
        "words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 words, in "
        "{lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping "
        "the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of language. When "
        "there is nothing, answer {}.",
    "close:sty,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"sty\" (style): a word, an image or a turn that comes "
        "back too close and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, "
        "a sentence one must read twice.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a "
        "missing or doubled word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of "
        "style; not the shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object "
        "per line, nothing else:\n{\"p\": \"sty\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the "
        "same words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 "
        "words, in {lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth "
        "stopping the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of "
        "language. When there is nothing, answer {}.",
    "close:voi,sty,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"sty\" (style): a word, an image or a turn that comes back too close "
        "and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one "
        "must read twice.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a missing or doubled "
        "word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of style; not the "
        "shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object per line, "
        "nothing else:\n{\"p\": \"voi\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same "
        "words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 words, in "
        "{lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping "
        "the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of language. When "
        "there is nothing, answer {}.",
    "close:ryt,sty,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"ryt\" (rhythm): a place where the reading drags or "
        "rushes: an explanation of what was just shown, a long stretch without anything changing, a decisive moment "
        "told too fast. Quote where it begins.\n- \"sty\" (style): a word, an image or a turn that comes back too close "
        "and not on purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one "
        "must read twice.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a missing or doubled "
        "word, a missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of style; not the "
        "shape of quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object per line, "
        "nothing else:\n{\"p\": \"ryt\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same "
        "words corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 words, in "
        "{lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping "
        "the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of language. When "
        "there is nothing, answer {}.",
    "close:voi,ryt,sty,typ":
        "READ THE TEXT ABOVE for the following, and only that:\n- \"voi\" (voices): a line of dialogue that does not sound "
        "like the one who says it (compare with their card and their other lines), a narrator who knows what they "
        "cannot know, a point of view that slips.\n- \"ryt\" (rhythm): a place where the reading drags or rushes: an "
        "explanation of what was just shown, a long stretch without anything changing, a decisive moment told too fast. "
        "Quote where it begins.\n- \"sty\" (style): a word, an image or a turn that comes back too close and not on "
        "purpose, a cliché, an adverb that repeats what the verb says, an ambiguous pronoun, a sentence one must read "
        "twice.\n- \"typ\" (language): spelling, grammar, agreement, tense, punctuation, a missing or doubled word, a "
        "missing accent (« la-haut » for « là-haut »). Every real mistake, never a choice of style; not the shape of "
        "quotes, dashes and spaces, which are checked elsewhere.\n\nAnswer with one JSON object per line, nothing "
        "else:\n{\"p\": \"voi\", \"q\": \"the exact words of the text, 4 to 30 words, on one line\", \"f\": \"the same words "
        "corrected in {book}, or empty when it is for the author to find\", \"t\": \"what it is, at most 8 words, in "
        "{lang}\", \"d\": \"why, one short sentence in {lang}, or empty when it is obvious\"}\nOnly what is worth stopping "
        "the author for: at most 4 lines for each of these readings, and up to 25 for the mistakes of language. When "
        "there is nothing, answer {}.",
    "facts":
        "TAKE NOTES ON THE TEXT ABOVE, to check later that the book does not contradict itself. One JSON object per "
        "line, nothing else.\nFirst, for each scene: {\"s\": \"7.2\", \"sum\": \"what happens and what changes, one sentence of "
        "at most 30 words in {lang}\", \"ten\": 5, \"who\": [\"names of those present\"], \"pov\": \"name or empty\", \"when\": \"the "
        "date, day or season the text gives, or empty\", \"where\": \"the place or empty\"}, where \"ten\" is how tense the "
        "scene is, from 0 to 10\nThen, each fact another scene could contradict: {\"s\": \"7.2\", \"n\": \"the person, place or "
        "object\", \"v\": \"the fact, at most 10 words in {lang}\", \"q\": \"the exact words that say it, 3 to 10 words\"}\nFacts "
        "are: age, eyes, hair, wounds, death, family, work, what someone owns, wears or carries, where an object is and "
        "in what state, who learns what, a date, a distance, how a place is laid out. Not feelings, not images. Only "
        "what the text states; one for every 90 words at most, never more than 12 for a scene.",
    "cross":
        "HERE ARE NOTES TAKEN ON THE WHOLE BOOK, in its order, each with its number:\n\n{facts}\n\nFIND WHAT CONTRADICTS "
        "ITSELF: two of these notes that cannot both be true, or a note against a card or the plan. Think of time "
        "passing, of characters who lie or are mistaken, of namesakes: those are not contradictions.\nOne JSON object "
        "per line, nothing else: {\"a\": number of the earlier note, \"b\": number of the later one (or 0 when it is a card "
        "that says otherwise), \"t\": \"at most 9 words in {lang}\", \"d\": \"what each one says, one sentence in {lang}\"}\nAt "
        "most 20, the surest first. When there is none, answer {}.",
    "prove":
        "CHECK THESE POSSIBLE CONTRADICTIONS, each with its two passages:\n\n{list}\n\nFor each one, answer one JSON object "
        "per line, nothing else: {\"n\": its number, \"real\": true only when a careful reader would stop at it, \"d\": \"what "
        "does not agree, one sentence in {lang}\"}. Time that passes, irony, a lie, a mistake of a character, two "
        "different persons: real is false.",
    "order":
        "READ THE PLAN ABOVE AS AN EDITOR would: the order of the scenes, what each one changes, what is announced and "
        "never comes back, what comes without having been prepared, a character forgotten for too long, a tension that "
        "stays flat, a beginning that waits, an end that comes too fast, two scenes that do the same thing.\nOne JSON "
        "object per line, nothing else: {\"s\": \"the scene it is about, like 7.2\", \"t\": \"at most 9 words in {lang}\", \"d\": "
        "\"what makes you say so, naming the scenes, then one question or two possible ways out; at most 3 sentences in "
        "{lang}\"}\nAt most 9, the most useful first. Do not speak of scenes not written yet, except as holes. When there "
        "is nothing, answer {}.",
    "TERMS":
        "BEFORE ANSWERING, say what to look for in the text of the book. Answer with one JSON object on one line, "
        "nothing else: {\"words\": [3 to 12 words or short expressions, in the language of the book, as the text would "
        "write them: the thing itself, its other names, synonyms, the names of those concerned], \"scenes\": [up to 3 "
        "scenes to read whole, like \"7.2\", only when the question is about them]}.\n\nThe question: ",
    "ANSWER":
        "Answer the author in {lang}, in short Markdown (a few sentences, or a short list), the answer first. After "
        "each statement about the book put the scene it comes from in square brackets, like [7.2]; quote a few words "
        "when it helps. When neither the passages nor the plan say it, say so. {role}",
    "NOTEXT":
        "Do not write sentences for the book: this author wants none. Help with questions, remarks, directions and "
        "references to their own scenes.",
    "TEXT":
        "When the author asks for a text, propose it in the voice of the book, in {book}, and nothing more than what is "
        "asked.",
    "do:correct":
        "Correct the spelling, grammar, agreement, tenses and punctuation of this passage; change nothing else. One "
        "JSON object on one line: {\"f\": \"the whole passage corrected\"}; {} when there is nothing to correct.",
    "do:shorter":
        "Propose two shorter versions of this passage, keeping its images, its voice and what it makes one understand. "
        "One JSON object per line: {\"f\": \"the whole passage\", \"d\": \"what was left out, at most 12 words in {lang}\"}",
    "do:other":
        "Propose three other ways of saying this passage, in the voice of the book, truly different from one another. "
        "One JSON object per line: {\"f\": \"the whole passage\", \"d\": \"what changes, at most 12 words in {lang}\"}",
    "do:next":
        "Propose two ways this could go on, right after the passage, 2 to 5 sentences each, in the voice of the book. "
        "One JSON object per line: {\"f\": \"the text that follows, without repeating the passage\", \"d\": \"where it goes, "
        "at most 12 words in {lang}\"}",
    "do:reader":
        "Say what a demanding reader feels at this passage: what they understand, what holds them, where they stop, and "
        "why, quoting the words. At most 5 short bullet points in {lang}. No rewriting.",
    "do:showit":
        "This passage says something it could make one see. In {lang}, give three directions to show it rather than say "
        "it (a gesture, an object, a line beside the subject…), each in one sentence, leaning on what the book already "
        "has, with the scenes in brackets like [7.2]. Write no sentence for the book.",
    "do:check":
        "Check this passage against the plan, the cards and the passages given: dates, ages, places, objects, who knows "
        "what, who is where. In {lang}, one bullet point for each thing that does not agree, with the scene in brackets "
        "like [7.2] and the words quoted; one sentence when everything agrees.",
    "do:word":
        "The author is looking for the right word in this passage. Take the weakest or most repeated word, and give in "
        "{lang} a short list of words or expressions that would fit, in {book}, each with its shade in a few words, "
        "those already used in the book first with their scene in brackets like [7.2].",
    "do:ask5":
        "Ask the author, in {lang}, the five questions this passage leaves open and that would help to go further: "
        "short, precise, about these people and this place, none that can be answered by yes or no.",
    "questions":
        "\n\n---\n\nThe author will now ask you questions about this book.",
    "here":
        "\n(The author is now at scene [{here}].)",
    "open":
        "# A BOOK, OPEN BESIDE YOU {sign}\nThe author is writing this book in the Book mode of Notes and asks you about "
        "it. What you need of it is here: do not look for it in the notes. Its text belongs to the author: never change "
        "it with a tool. Answer the author in {lang}, in short Markdown (a few sentences, or a short list), the answer "
        "first. After each statement about the book put the scene it comes from in square brackets, like [7.2]; quote a "
        "few words when it helps. When neither the passages nor the plan say it, say so. {role} What has nothing to do "
        "with the book (their calendar, tasks, e-mails, files) you do as usual.\n\n",
    "talk":
        "What was said just before:\n{talk}\n\n",
    "done":
        "# DONE JUST BEFORE, IN THIS PANEL\nThe author: {asked}\nShown: {shown}\n\n",
    "about":
        "# THE PASSAGE THE QUESTION IS ABOUT, in scene [{scene}]\n{passage}\n\n",
    "aboutBare":
        "# THE PASSAGE THE QUESTION IS ABOUT\n{passage}\n\n",
    "at":
        "The author is now at scene [{here}].\n\n",
    "found":
        "# PASSAGES OF THE BOOK FOUND FOR THIS QUESTION\n{near}",
    "foundBoth":
        "# PASSAGES OF THE BOOK FOUND FOR THIS QUESTION\n{full}\n\n{near}",
    "foundWhole":
        "# PASSAGES OF THE BOOK FOUND FOR THIS QUESTION\n{full}\n\n",
    "foundNone":
        "# PASSAGES OF THE BOOK FOUND FOR THIS QUESTION\nnone",
    "whole":
        "Scene [{scene}], whole:\n",
    "portrait":
        "You will speak as a character of this book, for its author, who wants to know them better.\n\n# WHO YOU "
        "ARE\n{f:Name:{name}}{f:Also called:aliases}{f:In a "
        "word:role}{f:Born:born}{f:Wants:want}{f:Fears:fear}{f:Voice:voice}{f:Hides (say it only if pushed, or betray "
        "it):hidden}{f:Notes of the author:text}- {fact}\n{f:Secrets known:knows}\n# THE OTHERS\n{others}\n\n# WHAT YOU HAVE "
        "LIVED SO FAR\n\n{lived}\n\n---\n\nAnswer as {name}, in the first person, in {book}, with their words and the way "
        "they speak in their lines. You know only what is above: what you were not told, you do not know, and you say "
        "so in your own way. You do not know you are in a book. One to six sentences, no quotation marks around, no "
        "stage directions beyond a few words.",
    "livedNone":
        "Nothing written yet.",
    "free":
        "The author asks: {free}\nWhen it is a rewriting, propose one or two versions, one JSON object per line: {\"f\": "
        "\"the whole passage, in the voice of the book\", \"d\": \"at most 12 words in {lang}\"}. When it is a question, "
        "answer in {lang} in short Markdown.",
    "passage":
        "Scene [{scene}], the passage between ⟦ and ⟧ (never copy these two signs):\n\n{around}\n\n{task}",
    "passageNear":
        "Other passages of the book:\n\n{near}\n\nScene [{scene}], the passage between ⟦ and ⟧ (never copy these two "
        "signs):\n\n{around}\n\n{task}",
    "stuck":
        "The scene [{scene}] where the author is stuck, as it is now:\n\n{text}\n\nHelp them move, in {lang}, in Markdown: "
        "first, in one sentence, what seems to hold the scene back (what is wanted here, what stands in the way, what "
        "has not changed yet). Then five short questions about these people and this moment, that cannot be answered by "
        "yes or no. Then three directions the scene could take, one sentence each, each leaning on something already in "
        "the book, with its scene in brackets like [7.2]; one of them unexpected. Do not write sentences for the book: "
        "this author wants none. Help with questions, remarks, directions and references to their own scenes.",
    "stuckAfter":
        "How the scene before ends:\n{before}\n\nThe scene [{scene}] where the author is stuck, as it is "
        "now:\n\n{text}\n\nHelp them move, in {lang}, in Markdown: first, in one sentence, what seems to hold the scene "
        "back (what is wanted here, what stands in the way, what has not changed yet). Then five short questions about "
        "these people and this moment, that cannot be answered by yes or no. Then three directions the scene could "
        "take, one sentence each, each leaning on something already in the book, with its scene in brackets like [7.2]; "
        "one of them unexpected. Do not write sentences for the book: this author wants none. Help with questions, "
        "remarks, directions and references to their own scenes.",
    "stuckNone":
        "(nothing written yet)",
    "whatif":
        "\n\n---\n\nThe author wonders: {wonder}\n\nSay what it would change in the book as it is planned and written. One "
        "JSON object per line, nothing else. First {\"d\": \"what it would bring and what it would cost the book, two "
        "sentences in {lang}\"}. Then, for each scene to change, in the order of the book: {\"s\": \"7.2\", \"how\": \"small\" "
        "or \"big\" or \"gone\", \"d\": \"what must change there, one sentence in {lang}\"}. Leave out the scenes that can stay "
        "as they are.",
    "card:person":
        "\n\n---\n\nPassages that name {name}:\n\n{near}\n\nNote what the text says of {name} that a later scene could "
        "contradict (looks, age, voice, habits, family, work, what they own, wounds, tastes), without what their card "
        "already says. One JSON object per line, nothing else: {\"s\": \"7.2\", \"v\": \"the detail, at most 14 words in "
        "{book}\", \"q\": \"the exact words that say it\"}. At most 14, only what is written; {} when there is nothing new.",
    "card:place":
        "\n\n---\n\nPassages that name {name}:\n\n{near}\n\nNote what the text says of {name} that a later scene could "
        "contradict (what it looks like, how it is laid out, sounds, smells, what is there, how one gets in), without "
        "what their card already says. One JSON object per line, nothing else: {\"s\": \"7.2\", \"v\": \"the detail, at most "
        "14 words in {book}\", \"q\": \"the exact words that say it\"}. At most 14, only what is written; {} when there is "
        "nothing new.",
    "readers":
        "\n\n---\n\nWhat the first readers said, by passage:\n\n{said}\n\nTell the author, in {lang}, in short Markdown: what "
        "comes back with several readers (how many, who, on which chapters), what only one of them says but deserves a "
        "look, and what they liked and should not be lost. Quote a few of their words. Do not decide for the author, do "
        "not add an opinion of your own. When few remarks were made, say so and stay brief.",
    "around:synopsis":
        "Write the synopsis a publisher asks for: the whole story in order, its ending included, in the present tense, "
        "in {book}, 350 to 550 words, plain sentences, no headings, no comment on the qualities of the book. Name a "
        "character in full the first time. Use only what the plan and the cards say; where something is missing, leave "
        "it out.",
    "around:back":
        "Write a back cover for this book in {book}: 600 to 900 characters, two or three short paragraphs. Set the "
        "place, the person and what threatens to change; stop before the turn of the story. Concrete words from the "
        "book, no question at the end, no superlative, no comparison with other books.",
    "around:letter":
        "Write the letter that goes with this book to a publisher, in {book}: one page at most. What the book is in two "
        "sentences; its length and its kind; why this publisher, left as a blank to fill in between square brackets; "
        "who the author is, left as a blank between square brackets; a plain closing line. Sober, no flattery, no "
        "superlative.",
}
