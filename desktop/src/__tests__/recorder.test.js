import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createRecorder, WARM_MS } from "../recorder.js";

/** MediaRecorder palsu: data dikirim saat stop, lalu onstop. */
class FakeRecorder {
  constructor() {
    this.state = "inactive";
    this.mimeType = "audio/webm";
  }
  start() {
    this.state = "recording";
  }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["x"]) });
    queueMicrotask(() => this.onstop?.());
  }
}

function setup() {
  let t = 0;
  const tracks = [];
  const getMedia = vi.fn(async () => {
    const track = { stop: vi.fn() };
    tracks.push(track);
    return { active: true, getTracks: () => [track] };
  });
  const rec = createRecorder({ getMedia, Recorder: FakeRecorder, now: () => t });
  return { rec, getMedia, tracks, advance: (ms) => (t += ms) };
}

describe("recorder", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("records a take and returns audio", async () => {
    const { rec, advance } = setup();
    await rec.start();
    advance(1000);
    const blob = await rec.stop();
    expect(blob).toBeInstanceOf(Blob);
    expect(rec.recording).toBe(false);
  });

  it("keeps the mic open so the next take starts without waiting", async () => {
    const { rec, getMedia, tracks, advance } = setup();
    await rec.start();
    advance(1000);
    await rec.stop();
    await rec.start(); // perintah suara berikutnya
    expect(getMedia).toHaveBeenCalledTimes(1);
    expect(tracks[0].stop).not.toHaveBeenCalled();
  });

  it("closes the mic after it has been idle for a while", async () => {
    const { rec, tracks, advance } = setup();
    await rec.start();
    advance(1000);
    await rec.stop();
    vi.advanceTimersByTime(WARM_MS - 1);
    expect(tracks[0].stop).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(tracks[0].stop).toHaveBeenCalled();
  });

  it("starting twice is one take (shortcut pressed, then held)", async () => {
    const { rec, getMedia, advance } = setup();
    const a = rec.start();
    const b = rec.start();
    expect(a).toBe(b);
    await a;
    advance(1000);
    expect(await rec.stop()).toBeInstanceOf(Blob);
    expect(getMedia).toHaveBeenCalledTimes(1);
  });

  it("cancel before the mic is ready discards the take", async () => {
    const { rec, advance } = setup();
    const ready = rec.start();
    rec.cancel(); // tombol cuma ditekan sebentar
    await ready;
    advance(1000);
    expect(rec.recording).toBe(false);
    expect(await rec.stop()).toBeNull();
  });

  it("too short a take is ignored", async () => {
    const { rec, advance } = setup();
    await rec.start();
    advance(100);
    expect(await rec.stop()).toBeNull();
  });
});
