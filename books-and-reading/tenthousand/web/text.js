// Turns a plain-text book, as Project Gutenberg and others publish them, into chapters.

const KIND = "(?:chapter|stave|book|part|act|scene|volume|adventure|phase|epoch|story|narrative)";
const HEADING = new RegExp("^(?:(?:the\\s+)?(?:(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\\s+)?" + KIND + "\\b.{0,90}"
  + "|(?:preface|introduction|prologue|epilogue|conclusion|postscript|finale)\\b.{0,40}|\\d{1,2}\\.?|[ivxlc]+[.\\]]?(?:[\\s.—-]+[^a-z]{0,80})?|[IVXLC]+\\.\\s.{0,70})$", "i");
const LONG_HEADING = /^CHAPTER\s+[IVXLC\d]+\b/;
const LOOSE_HEADING = /^[A-Z][^.,;:!?”"]{2,55}(?<!—)$/;
const CONTAINER = /^(?:the\s+)?(?:\w+\s+)?(?:book|part|volume|phase|epoch)\b/i;
const NUMERAL = /^(?:[ivxlc]+|\d{1,2})[.\]]?$/i;

// A paragraph; italics, written _so_ in such files, are taken out and remembered as ranges.
function paragraph(raw) {
  const pieces = raw.replace(/(?<!-)--(?!-)/g, "—").split("_"), italics = [];
  if (pieces.length % 2 === 0) return { text: pieces.join("") };
  let text = "";
  pieces.forEach((piece, i) => {
    if (i % 2 && piece) italics.push([text.length, text.length + piece.length]);
    text += piece;
  });
  return italics.length ? { text, italics } : { text };
}

const size = (paragraphs) => paragraphs.reduce((sum, p) => sum + p.text.length, 0);

function split(text, loose) {
  const chapters = [];
  let titles = [], body = [], named = "";
  const close = () => {
    // a table of contents is headings with next to nothing between them
    if (size(body) > 400) {
      const [above, title = ""] = titles.length > 1 ? titles.slice(-2) : [NUMERAL.test(titles[0]) ? named : "", titles[0]];
      const holds = above && (NUMERAL.test(title) || CONTAINER.test(above) || NUMERAL.test(above));
      chapters.push({ title: holds ? above + " · " + title : title, paragraphs: body });
      titles = [];
    }
    body = [];
  };
  for (const block of text.split(/\n\s*\n+/)) {
    const lines = block.split("\n").filter((line) => line.trim());
    const joined = lines.map((line) => line.trim()).join(" ").replace(/\s+/g, " ");
    if (!joined || /^\[Illustration/i.test(joined) || /^[*\s.·-]+$/.test(joined)) continue;
    const listed = lines.filter((line) => new RegExp("^\\s*(?:" + KIND + "\\b|[ivxlc]+\\.|\\d+\\.?\\s|.*\\s\\d+$)", "i").test(line)).length;
    if (lines.length > 4 && listed > lines.length * 0.4) continue;
    const bare = joined.replace(/_/g, "");
    const heading = (lines.length <= 4 && bare.length < 110 && HEADING.test(bare) && !/[,;]$|["”]$/.test(bare))
      || (LONG_HEADING.test(bare) && bare.length < 420 && lines.length <= 7)
      || (loose && lines.length === 1 && !/^\s/.test(lines[0]) && LOOSE_HEADING.test(bare));
    if (heading) {
      close();
      const title = bare.length > 110 ? bare.slice(0, 110).replace(/\s\S*$/, " …") : bare;
      if (!NUMERAL.test(title)) named = title;
      titles.push(title);
      continue;
    }
    const verse = lines.length > 1 && lines.every((line) => /^\s{2,}/.test(line));
    body.push(paragraph(verse ? lines.map((line) => line.trim()).join("\n") : joined));
  }
  close();
  // what comes before the first heading is a title page, unless the book has no headings
  if (chapters.length > 3 && !chapters[0].title && size(chapters[0].paragraphs) < 9000) chapters.shift();
  // of two chapters with one name, a short earlier one is a left-over of the table of contents
  return chapters.filter((chapter, i) => size(chapter.paragraphs) > 3000 || !chapters.some((other, k) => k > i && other.title === chapter.title))
    .map((chapter, i) => ({ ...chapter, title: chapter.title || (i ? "Part " + (i + 1) : "Beginning") }));
}

// [{ title, paragraphs: [{ text, italics }] }]
export function readText(source) {
  let text = source.trim().replace(/\r\n?/g, "\n");
  const start = /\*\*\* ?START OF (?:THE|THIS) PROJECT GUTENBERG[^\n]*(?:\n[^\n]+)*?\*\*\*/.exec(text);
  if (start) text = text.slice(start.index + start[0].length);
  const end = /\*\*\* ?END OF (?:THE|THIS) PROJECT GUTENBERG|\nEnd of (?:the )?Project Gutenberg/i.exec(text);
  if (end) text = text.slice(0, end.index);
  const chapters = split(text, false);
  if (chapters.every((chapter) => chapter.paragraphs.length < 450)) return chapters;
  const more = split(text, true);
  if (more.length > 4 && more.length < 90) return more;
  // a book without any chapters is cut into sections, so that it can be read in sittings
  if (chapters.length > 2) return chapters;
  const all = chapters.flatMap((chapter) => chapter.paragraphs), sections = [];
  for (let i = 0; i < all.length; i += 60) sections.push({ title: "Section " + (i / 60 + 1), paragraphs: all.slice(i, i + 60) });
  return sections;
}
