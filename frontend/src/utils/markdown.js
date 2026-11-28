import DOMPurify from "dompurify";
import { marked } from "marked";

marked.setOptions({ gfm: true, breaks: true });

/** Markdown → HTML yang sudah disanitasi (aman untuk v-html). */
export function renderMarkdown(text) {
  return DOMPurify.sanitize(marked.parse(text || ""));
}
