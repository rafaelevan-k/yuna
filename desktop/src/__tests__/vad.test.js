import { describe, expect, it } from "vitest";
import { createSegmenter, encodeWav, MAX_SPEECH_MS, SAMPLE_RATE } from "../vad.js";

const FRAME = 320; // 20 ms
const frame = (amp) => Float32Array.from({ length: FRAME }, (_, i) => amp * Math.sin(i / 3));
const feed = (seg, amp, ms) => {
  for (let t = 0; t < ms; t += 20) seg.push(frame(amp));
};

describe("createSegmenter", () => {
  it("cuts one utterance between silences, with a little audio before it", () => {
    const out = [];
    let started = 0;
    const seg = createSegmenter({ onSegment: (s) => out.push(s), onStart: () => started++ });
    feed(seg, 0.001, 1000);
    feed(seg, 0.2, 800);
    expect(started).toBe(1);
    feed(seg, 0.001, 1000);
    expect(out).toHaveLength(1);
    const ms = (out[0].length / SAMPLE_RATE) * 1000;
    expect(ms).toBeGreaterThan(800 + 200); // ucapan + pre-roll + ekor hening
    expect(ms).toBeLessThan(800 + 300 + 800);
  });

  it("ignores short clicks and steady background noise", () => {
    const out = [];
    const seg = createSegmenter({ onSegment: (s) => out.push(s) });
    feed(seg, 0.001, 500);
    feed(seg, 0.3, 60); // ketukan meja
    feed(seg, 0.001, 1000);
    feed(seg, 0.006, 5000); // kipas angin: ambang ikut naik
    expect(out).toHaveLength(0);
  });

  it("cuts very long speech at the maximum length", () => {
    const out = [];
    const seg = createSegmenter({ onSegment: (s) => out.push(s) });
    feed(seg, 0.2, MAX_SPEECH_MS + 2000);
    expect(out.length).toBeGreaterThanOrEqual(1);
    expect((out[0].length / SAMPLE_RATE) * 1000).toBeLessThanOrEqual(MAX_SPEECH_MS + 20);
  });
});

describe("encodeWav", () => {
  it("writes a 16-bit mono PCM header", async () => {
    const blob = encodeWav(new Float32Array([0, 1, -1]));
    const v = new DataView(await blob.arrayBuffer());
    expect(blob.size).toBe(44 + 6);
    expect(v.getUint32(24, true)).toBe(SAMPLE_RATE);
    expect(v.getInt16(46, true)).toBe(0x7fff);
    expect(v.getInt16(48, true)).toBe(-0x8000);
  });
});
