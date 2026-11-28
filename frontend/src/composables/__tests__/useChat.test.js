import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";

vi.mock("@/api/client", () => ({
  getHistory: vi.fn(),
  streamChat: vi.fn(),
  uploadFile: vi.fn(),
}));

import { getHistory, streamChat, uploadFile } from "@/api/client";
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

    expect(messages.value[0].text).toBe("📎 Uploaded: catatan.txt");
    expect(streamChat.mock.calls[0][0].message).toBe("Jelaskan isi file catatan.txt");
  });

  it("restores history and starts a fresh session on newChat", async () => {
    getHistory.mockResolvedValue({
      messages: [
        { role: "user", content: "hai", timestamp: "2026-11-28T10:00:00" },
        { role: "assistant", content: "halo!", timestamp: "2026-11-28T10:00:01" },
      ],
    });
    const { messages, loadHistory, newChat } = useChat(ref("chat"));
    const oldSession = localStorage.getItem("yuna_session_id");

    await loadHistory();
    expect(messages.value.map((m) => [m.role, m.text])).toEqual([
      ["user", "hai"],
      ["yuna", "halo!"],
    ]);
    expect(getHistory).toHaveBeenCalledWith(oldSession);

    newChat();
    expect(messages.value).toEqual([]);
    expect(localStorage.getItem("yuna_session_id")).not.toBe(oldSession);
  });
});
