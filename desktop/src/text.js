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
