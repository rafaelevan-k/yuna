import { describe, expect, it } from "vitest";
import { formatReply, moodOf } from "../text.js";

describe("moodOf", () => {
  it.each([
    ["Hehe, beres Revs!", "happy"],
    ["Maaf ya, aku belum bisa itu.", "sad"],
    ["Wah, serius? Keren!", "surprised"],
    ["Hmph, jangan colek-colek!", "angry"],
    ["Oke, ini ringkasannya.", "relaxed"],
  ])("%s -> %s", (text, mood) => expect(moodOf(text)).toBe(mood));
});

describe("formatReply", () => {
  it("escapes HTML before formatting", () => {
    expect(formatReply("<img src=x onerror=alert(1)> **tebal**")).toBe(
      "&lt;img src=x onerror=alert(1)&gt; <strong>tebal</strong>",
    );
  });

  it("formats code, lists and headings", () => {
    expect(formatReply("## Judul\n- satu\n- `dua`")).toBe("<strong>Judul</strong>\n• satu\n• <code>dua</code>");
    expect(formatReply("```js\nlet a = 1;\n```")).toBe("<pre>let a = 1;</pre>");
  });
});
