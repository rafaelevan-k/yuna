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

export const EMOTIONS = ["happy", "sad", "angry", "surprised", "relaxed", "neutral"];

/**
 * Kapan tiap ekspresi dipakai selama subtitle berjalan: [{ emotion, at }] dengan at = 0..1
 * (bagian jawaban yang sudah tampil). Pakai tag dari model kalau ada; kalau model tidak
 * memberinya, tebak satu ekspresi dari isi jawaban.
 */
export function emotionCues(reply, tags = []) {
  const len = reply.length || 1;
  const cues = tags
    .filter((t) => EMOTIONS.includes(t?.emotion) && Number.isFinite(t.at))
    .map((t) => ({ emotion: t.emotion, at: Math.min(1, Math.max(0, t.at / len)) }))
    .sort((a, b) => a.at - b.at);
  if (!cues.length || cues[0].at > 0.05) cues.unshift({ emotion: moodOf(reply), at: 0 });
  return cues;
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

const READ_CPS = 14; // kecepatan baca (huruf/detik): batas bawah lama tiap baris tampil
const MIN_LINE_S = 1.5; // baris pendek pun tampil minimal segini (detik)
const TYPE_SHARE = 0.65; // baris diketik di 65% awal waktunya, sisanya tampil utuh untuk dibaca

/**
 * Jadwal tiap baris subtitle dalam detik: [{ start, end }]. spoken = lama suara (0 = tanpa
 * suara). Waktu suara dibagi ke tiap baris sesuai panjangnya, tapi tiap baris dapat minimal
 * waktu baca, jadi subtitle boleh sedikit tertinggal dari suara yang cepat.
 */
export function subtitleTimeline(segments, spoken = 0) {
  const total = segments.reduce((sum, s) => sum + s.text.length, 0) || 1;
  let t = 0;
  return segments.map((s) => {
    const d = Math.max(MIN_LINE_S, s.text.length / READ_CPS, (s.text.length / total) * spoken);
    const slot = { start: t, end: t + d };
    t += d;
    return slot;
  });
}

/** Baris yang tampil pada detik ke-t menurut jadwal; done = semua baris sudah lewat. */
export function subtitleAtTime(segments, timeline, t) {
  if (!segments.length) return { index: -1, text: "", done: true };
  let i = 0;
  while (i < segments.length - 1 && t >= timeline[i].end) i++;
  const { start, end } = timeline[i];
  const seg = segments[i];
  const typed = Math.min(1, Math.max(0, (t - start) / ((end - start) * TYPE_SHARE)));
  return { index: i, text: seg.text.slice(0, Math.floor(typed * seg.text.length)), done: t >= timeline.at(-1).end };
}

