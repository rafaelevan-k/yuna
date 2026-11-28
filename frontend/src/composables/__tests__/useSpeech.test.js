import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => ({
  mediaUrl: (p) => `http://backend${p}`,
  synthesizeSpeech: vi.fn(),
}));

import { synthesizeSpeech } from "@/api/client";
import { useSpeech } from "@/composables/useSpeech";

/** Audio palsu: play() langsung memicu event "playing". */
class FakeAudio {
  static created = [];
  constructor(src) {
    this.src = src;
    this.listeners = {};
    FakeAudio.created.push(this);
  }
  addEventListener(name, fn) {
    this.listeners[name] = fn;
  }
  emit(name) {
    this.listeners[name]?.();
  }
  async play() {
    this.emit("playing");
  }
  pause() {}
  load() {}
  removeAttribute() {}
}

beforeEach(() => {
  vi.clearAllMocks();
  FakeAudio.created = [];
  globalThis.Audio = FakeAudio;
});

describe("useSpeech", () => {
  it("shows preparing until audio plays, then speaking until it ends", async () => {
    let resolve;
    synthesizeSpeech.mockReturnValue(new Promise((r) => (resolve = r)));
    const { preparingId, speakingId, speak } = useSpeech();

    const pending = speak("m1", "halo");
    expect(preparingId.value).toBe("m1");
    expect(speakingId.value).toBeNull();

    resolve({ audio_url: "/api/tts/stream/abc" });
    await pending;
    expect(FakeAudio.created[0].src).toBe("http://backend/api/tts/stream/abc");
    expect(preparingId.value).toBeNull();
    expect(speakingId.value).toBe("m1");

    FakeAudio.created[0].emit("ended");
    expect(speakingId.value).toBeNull();
  });

  it("second click while preparing cancels and the late audio never plays", async () => {
    let resolve;
    synthesizeSpeech.mockReturnValue(new Promise((r) => (resolve = r)));
    const { preparingId, speakingId, speak } = useSpeech();

    const pending = speak("m1", "jawaban panjang");
    await speak("m1", "jawaban panjang"); // klik lagi = batal
    expect(preparingId.value).toBeNull();

    resolve({ audio_url: "/api/tts/stream/abc" });
    await pending;
    expect(FakeAudio.created).toHaveLength(0);
    expect(speakingId.value).toBeNull();
  });

  it("reports load errors with a helpful message", async () => {
    synthesizeSpeech.mockResolvedValue({ audio_url: "/api/tts/stream/abc" });
    FakeAudio.prototype.play = async function () {}; // belum sempat "playing"
    const { error, preparingId, speak } = useSpeech();

    await speak("m1", "halo");
    FakeAudio.created[0].emit("error");
    expect(error.value).toContain("Audio gagal dimuat");
    expect(preparingId.value).toBeNull();
  });
});
