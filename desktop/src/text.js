/** Helper teks murni: ekspresi dari isi jawaban dan tampilan markdown ringan. */

const MOODS = [
  ["angry", /(hmph|kesel|sebel|😠|😤|jangan colek)/i],
  ["sad", /(maaf|sedih|sayang sekali|sayangnya|😢|😔|😞)/i],
  ["surprised", /(\bwah\b|\bwow\b|astaga|serius\?|😮|😲|ya ampun)/i],
  ["happy", /(haha|hehe|wkwk|yay|asik|mantap|keren|selamat|😄|😆|😊|😁|🥰|✨)/i],
];

/** Ekspresi wajah yang cocok untuk jawaban ini. */
export function moodOf(text) {
  for (const [mood, re] of MOODS) if (re.test(text)) return mood;
  return "relaxed";
}

const escape = (s) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

/** Markdown ringan untuk gelembung chat (aman: semua HTML di-escape dulu). */
export function formatReply(text) {
  return escape(text)
    .replace(/```[\w-]*\n?([\s\S]*?)```/g, (_, code) => `<pre>${code.trimEnd()}</pre>`)
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|\s)\*([^*\n]+)\*(?=\s|$|[.,!?])/g, "$1<em>$2</em>")
    .replace(/^#{1,6}\s+(.*)$/gm, "<strong>$1</strong>")
    .replace(/^\s*[-*]\s+/gm, "• ");
}

/** Teks polos untuk subtitle: tanpa markdown, blok kode diganti keterangan singkat. */
export function plainText(text) {
  return text
    .replace(/```[\s\S]*?(```|$)/g, " (kodenya ada di web app) ")
    .replace(/`([^`\n]+)`/g, "$1")
    .replace(/\*\*([^*\n]+)\*\*/g, "$1")
    .replace(/(^|\s)[*_]([^*_\n]+)[*_](?=\s|$|[.,!?])/g, "$1$2")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^\s*[-*•]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Potong teks jadi baris subtitle (maks. `max` huruf), di batas kalimat kalau bisa, lalu
 * di koma, lalu di spasi. Hasil: [{ text, start }] dengan start = posisi huruf pertamanya.
 */
export function subtitleSegments(text, max = 90) {
  const sentences = text.match(/[^.!?…]+[.!?…]*["')\]]*\s*/g) ?? [];
  const pieces = [];
  for (const s of sentences) {
    let rest = s;
    while (rest.trim().length > max) {
      const head = rest.slice(0, max);
      let cut = head.lastIndexOf(", ");
      if (cut < max * 0.4) cut = head.lastIndexOf(" ");
      if (cut <= 0) cut = max - 1;
      pieces.push(rest.slice(0, cut + 1));
      rest = rest.slice(cut + 1);
    }
    pieces.push(rest);
  }
  const segments = [];
  let start = 0;
  let current = "";
  for (const piece of pieces) {
    if (current.trim() && (current + piece).trim().length > max) {
      segments.push(segment(current, start));
      start += current.length;
      current = "";
    }
    current += piece;
  }
  if (current.trim()) segments.push(segment(current, start));
  return segments;
}

const segment = (raw, start) => ({ text: raw.trim(), start: start + raw.length - raw.trimStart().length });

/** Baris subtitle yang sedang tampil saat `n` huruf sudah "diucapkan", dan berapa hurufnya. */
export function subtitleAt(segments, n) {
  let i = 0;
  while (i < segments.length - 1 && n >= segments[i + 1].start) i++;
  const seg = segments[i];
  if (!seg) return { index: -1, text: "" };
  const shown = Math.max(0, Math.min(seg.text.length, Math.floor(n - seg.start)));
  return { index: i, text: seg.text.slice(0, shown), full: seg.text };
}
