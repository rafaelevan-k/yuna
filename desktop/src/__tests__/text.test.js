import { describe, expect, it } from "vitest";
import { emotionCues, formatReply, moodOf, plainText, subtitleAtTime, subtitleSegments, subtitleTimeline } from "../text.js";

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

describe("subtitles", () => {
  it("strips markdown and replaces code blocks", () => {
    expect(plainText("**Halo** Revs!\n- satu\n```js\nx()\n```\nPakai `npm`.")).toBe(
      "Halo Revs! satu (kodenya ada di web app) Pakai npm.",
    );
  });

  it("splits at sentence ends and keeps every line short", () => {
    const text = "Halo Revs! Aku sudah buka folder Downloads ya. " + "Ini kalimat yang panjang sekali, ".repeat(6);
    const segs = subtitleSegments(text, 60);
    expect(segs[0].text).toBe("Halo Revs! Aku sudah buka folder Downloads ya.");
    for (const s of segs) expect(s.text.length).toBeLessThanOrEqual(60);
    expect(segs.map((s) => s.text).join(" ")).toBe(text.trim());
    for (const s of segs) expect(text.slice(s.start, s.start + s.text.length)).toBe(s.text);
  });

  it("follows the voice, but gives every line time to be read", () => {
    const segs = subtitleSegments("Satu dua. Tiga empat.", 12);
    // suara panjang: waktu dibagi sesuai panjang baris
    expect(subtitleTimeline(segs, 10)).toEqual([
      { start: 0, end: 4.5 },
      { start: 4.5, end: 10 },
    ]);
    // suara terlalu cepat: tiap baris tetap dapat waktu baca minimal
    const fast = subtitleTimeline(segs, 1);
    expect(fast[0].end - fast[0].start).toBeGreaterThanOrEqual(1.5);
  });

  it("types a line early, then holds it whole until the next one", () => {
    const segs = subtitleSegments("Satu dua. Tiga empat.", 12);
    const tl = subtitleTimeline(segs, 10);
    expect(subtitleAtTime(segs, tl, 0)).toMatchObject({ index: 0, text: "", done: false });
    expect(subtitleAtTime(segs, tl, 3.5)).toMatchObject({ index: 0, text: "Satu dua." }); // sudah utuh, masih tampil
    expect(subtitleAtTime(segs, tl, 4.6)).toMatchObject({ index: 1, done: false });
    expect(subtitleAtTime(segs, tl, 11)).toMatchObject({ index: 1, text: "Tiga empat.", done: true });
  });
});

describe("emotionCues", () => {
  it("memakai tag dari model sesuai posisinya", () => {
    const reply = "Halo! Tapi maaf ya.";
    expect(emotionCues(reply, [{ emotion: "happy", at: 0 }, { emotion: "sad", at: 6 }])).toEqual([
      { emotion: "happy", at: 0 },
      { emotion: "sad", at: 6 / reply.length },
    ]);
  });
  it("menebak dari isi jawaban kalau model tidak memberi tag", () => {
    expect(emotionCues("Wah, keren banget!")).toEqual([{ emotion: "surprised", at: 0 }]);
  });
  it("mengabaikan tag yang tidak dikenal dan menambah tebakan di awal", () => {
    expect(emotionCues("Aku sedih. Eh tapi seru!", [{ emotion: "dance", at: 0 }, { emotion: "happy", at: 11 }])).toEqual([
      { emotion: "sad", at: 0 },
      { emotion: "happy", at: 11 / 24 },
    ]);
  });
});
