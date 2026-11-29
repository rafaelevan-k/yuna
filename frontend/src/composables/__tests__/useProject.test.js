const flushPromises = () => new Promise((r) => setTimeout(r, 0));
import { beforeEach, describe, expect, it, vi } from "vitest";
import { effectScope, ref } from "vue";

vi.mock("@/api/client", () => ({
  getSessionProject: vi.fn(),
  listProjects: vi.fn(),
  setSessionProject: vi.fn(),
  reindexProject: vi.fn(),
}));

import { getSessionProject, listProjects, setSessionProject } from "@/api/client";
import { useProject } from "@/composables/useProject";

const proj = (name, state = "ready") => ({ root: `E:\\${name}`, name, state, files: 3, chunks: 9 });

function setup(mode = "coding") {
  const sessionId = ref("s1");
  const modeRef = ref(mode);
  const messages = ref([]);
  const scope = effectScope();
  const ctl = scope.run(() => useProject(sessionId, modeRef, messages));
  return { ctl, sessionId, modeRef, messages, scope };
}

beforeEach(() => vi.clearAllMocks());

describe("useProject", () => {
  it("gives a new coding session the most recent project", async () => {
    getSessionProject.mockResolvedValue(null);
    listProjects.mockResolvedValue([proj("hilang", "missing"), proj("Yuna"), proj("Lama")]);
    setSessionProject.mockImplementation(async (id, root) => proj(root.split("\\").pop()));

    const { ctl } = setup();
    await flushPromises();

    expect(setSessionProject).toHaveBeenCalledWith("s1", "E:\\Yuna"); // folder yang hilang dilewati
    expect(ctl.project.value.name).toBe("Yuna");
  });

  it("keeps the project a session already has", async () => {
    getSessionProject.mockResolvedValue(proj("Toko"));
    const { ctl } = setup();
    await flushPromises();
    expect(ctl.project.value.name).toBe("Toko");
    expect(setSessionProject).not.toHaveBeenCalled();
  });

  it("locks once the session has a message, and does nothing in chat mode", async () => {
    getSessionProject.mockResolvedValue(proj("Toko"));
    const { ctl, messages } = setup();
    await flushPromises();
    expect(ctl.locked.value).toBe(false);
    messages.value.push({ role: "user", text: "halo" });
    expect(ctl.locked.value).toBe(true);

    vi.clearAllMocks();
    const chat = setup("chat");
    await flushPromises();
    expect(getSessionProject).not.toHaveBeenCalled();
    expect(chat.ctl.project.value).toBeNull();
  });

  it("choose() sets the project for the active session", async () => {
    getSessionProject.mockResolvedValue(null);
    listProjects.mockResolvedValue([]);
    setSessionProject.mockResolvedValue(proj("Baru", "indexing"));
    const { ctl, scope } = setup();
    await flushPromises();
    expect(ctl.project.value).toBeNull(); // belum ada project sama sekali

    await ctl.choose("E:\\Baru");
    expect(setSessionProject).toHaveBeenCalledWith("s1", "E:\\Baru");
    expect(ctl.project.value.state).toBe("indexing");
    scope.stop(); // hentikan polling
  });
});
