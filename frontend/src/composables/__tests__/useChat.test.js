import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, ref } from "vue";

vi.mock("@/api/client", () => ({
  getContextUsage: vi.fn(),
  getHistory: vi.fn(),
  streamChat: vi.fn(),
  uploadFile: vi.fn(),
}));

import { getContextUsage, getHistory, streamChat, uploadFile } from "@/api/client";
import { useChat } from "@/composables/useChat";

beforeEach(() => {
  vi.clearAllMocks();
  localStorage.clear();
});

describe("useChat", () => {
  it("streams a reply into the last message", async () => {
    streamChat.mockImplementation(async (_req, onChunk) => {
      onChunk("Halo ");
      onChunk("Revs!");
    });
    const { messages, send, isStreaming } = useChat(ref("chat"));

    await send("halo");

    expect(messages.value.map((m) => [m.role, m.text])).toEqual([
      ["user", "halo"],
      ["yuna", "Halo Revs!"],
    ]);
    expect(isStreaming.value).toBe(false);
    expect(streamChat.mock.calls[0][0]).toMatchObject({ message: "halo", mode: "chat" });
  });

  it("marks failed replies and retries without duplicating messages", async () => {
    streamChat.mockRejectedValueOnce(new Error("API key belum diisi"));
    const { messages, send, retry } = useChat(ref("chat"));

    await send("halo");
    const failed = messages.value[1];
    expect(failed.failed).toBe(true);
    expect(failed.text).toContain("API key belum diisi");

    streamChat.mockImplementationOnce(async (_req, onChunk) => onChunk("Berhasil"));
    await retry(failed.id);

    expect(messages.value.map((m) => [m.role, m.text, Boolean(m.failed)])).toEqual([
      ["user", "halo", false],
      ["yuna", "Berhasil", false],
    ]);
  });

  it("uploads a file first and asks about it when no text was typed", async () => {
    uploadFile.mockResolvedValue({ filename: "catatan.txt" });
    streamChat.mockResolvedValue();
    const { messages, send } = useChat(ref("chat"));

    await send("", new File(["x"], "catatan.txt"));

    // Satu gelembung: pesan user dengan file terlampir
    expect(messages.value.map((m) => m.role)).toEqual(["user", "yuna"]);
    expect(messages.value[0]).toMatchObject({ text: "Jelaskan isi file ini", attachment: "catatan.txt" });
    expect(streamChat.mock.calls[0][0]).toMatchObject({ message: "Jelaskan isi file ini", attachment: "catatan.txt" });
  });

  it("keeps the typed text and the attachment together", async () => {
    uploadFile.mockResolvedValue({ filename: "foto.png" });
    streamChat.mockResolvedValue();
    const { messages, send } = useChat(ref("chat"));

    await send("ini foto apa?", new File(["x"], "foto.png"));

    expect(messages.value[0]).toMatchObject({ text: "ini foto apa?", attachment: "foto.png" });
  });

  it("restores attachments from history", async () => {
    getHistory.mockResolvedValue({
      messages: [{ role: "user", content: "cek ya", timestamp: "2026-11-28T10:00:00", attachment: "data.csv" }],
    });
    const { messages, loadHistory } = useChat(ref("chat"));
    await loadHistory();
    expect(messages.value[0].attachment).toBe("data.csv");
  });

  it("restores history and starts a fresh session on newChat", async () => {
    getHistory.mockResolvedValue({
      messages: [
        { role: "user", content: "hai", timestamp: "2026-11-28T10:00:00" },
        { role: "assistant", content: "halo!", timestamp: "2026-11-28T10:00:01" },
      ],
    });
    const { messages, loadHistory, newChat } = useChat(ref("chat"));
    const oldSession = localStorage.getItem("yuna_session_chat");

    await loadHistory();
    expect(messages.value.map((m) => [m.role, m.text])).toEqual([
      ["user", "hai"],
      ["yuna", "halo!"],
    ]);
    expect(getHistory).toHaveBeenCalledWith(oldSession);

    newChat();
    expect(messages.value).toEqual([]);
    expect(localStorage.getItem("yuna_session_chat")).not.toBe(oldSession);
  });

  it("keeps a separate session per mode and migrates the old key", async () => {
    localStorage.setItem("yuna_session_id", "lama");
    getHistory.mockResolvedValue({ messages: [] });
    const mode = ref("chat");
    const { sessionId } = useChat(mode);
    expect(sessionId.value).toBe("lama"); // sesi lama jadi milik mode chat

    mode.value = "coding";
    await nextTick();
    const codingId = sessionId.value;
    expect(codingId).not.toBe("lama");
    expect(localStorage.getItem("yuna_session_coding")).toBe(codingId);

    mode.value = "chat";
    await nextTick();
    expect(sessionId.value).toBe("lama");
  });

  it("opens a session from history and ignores stale responses", async () => {
    let resolveOld;
    getHistory.mockImplementationOnce(() => new Promise((r) => (resolveOld = r)));
    const { sessionId, messages, loadHistory, openSession } = useChat(ref("chat"));
    const pendingOld = loadHistory();

    getHistory.mockResolvedValueOnce({
      messages: [{ role: "user", content: "sesi B", timestamp: "2026-11-28T10:00:00" }],
    });
    await openSession("sesi-b");
    resolveOld({ messages: [{ role: "user", content: "sesi A", timestamp: "2026-11-28T09:00:00" }] });
    await pendingOld;

    expect(sessionId.value).toBe("sesi-b");
    expect(messages.value.map((m) => m.text)).toEqual(["sesi B"]);
  });

  it("calls onReplyDone after a successful reply only", async () => {
    const done = vi.fn();
    streamChat.mockResolvedValueOnce();
    const { send } = useChat(ref("chat"), { onReplyDone: done });
    await send("halo");
    expect(done).toHaveBeenCalledTimes(1);

    streamChat.mockRejectedValueOnce(new Error("gagal"));
    await send("lagi");
    expect(done).toHaveBeenCalledTimes(1);
  });

  it("tracks context usage from the reply and from the context endpoint", async () => {
    getContextUsage.mockResolvedValue({ used: 800, limit: 1000000, estimated: true });
    getHistory.mockResolvedValue({ messages: [] });
    streamChat.mockImplementationOnce(async (_req, onChunk, _signal, onUsage) => {
      onChunk("ok");
      onUsage({ used: 1500, limit: 1000000, estimated: false });
    });
    const { contextUsage, loadHistory, send, newChat } = useChat(ref("chat"));

    await loadHistory();
    await Promise.resolve();
    expect(contextUsage.value).toEqual({ used: 800, limit: 1000000, estimated: true });

    await send("halo");
    expect(contextUsage.value).toEqual({ used: 1500, limit: 1000000, estimated: false });

    newChat();
    expect(contextUsage.value).toBeNull(); // dihitung ulang untuk sesi baru
  });
});
