import { describe, expect, it } from "vitest";
import { isVrmName, vrmProblem } from "../vrm.js";
import { DEFAULT_PREFS, modelSource } from "../prefs.js";

function glb(doc = { asset: { version: "2.0" }, extensionsUsed: ["VRMC_vrm"] }, { magic = "glTF", version = 2, chunk = "JSON", extra = 0 } = {}) {
  let json = new TextEncoder().encode(JSON.stringify(doc));
  const pad = (4 - (json.length % 4)) % 4;
  const bytes = new Uint8Array(20 + json.length + pad).fill(0x20);
  const view = new DataView(bytes.buffer);
  bytes.set(new TextEncoder().encode(magic), 0);
  view.setUint32(4, version, true);
  view.setUint32(8, bytes.length + extra, true);
  view.setUint32(12, json.length + pad, true);
  bytes.set(new TextEncoder().encode(chunk), 16);
  bytes.set(json, 20);
  return bytes;
}
const file = (bytes, name = "yuna.vrm") => new File([bytes], name);

describe("vrmProblem", () => {
  it("menerima VRM 1.0 dan VRM 0.x", async () => {
    expect(await vrmProblem(file(glb()))).toBeNull();
    expect(await vrmProblem(file(glb({ asset: {}, extensions: { VRM: {} } }), "A.VRM"))).toBeNull();
  });

  it.each(["yuna.glb", "yuna.png", "yuna.vrm.exe", "yuna"])("menolak ekstensi %s", async (name) => {
    expect(await vrmProblem(file(glb(), name))).toMatch(/\.vrm/);
  });

  it.each([
    ["kosong", new Uint8Array()],
    ["exe dengan nama .vrm", new TextEncoder().encode("MZ\x90\x00 this program cannot be run in DOS mode")],
    ["magic salah", glb(undefined, { magic: "glTx" })],
    ["glTF versi 1", glb(undefined, { version: 1 })],
    ["panjang tidak cocok", glb(undefined, { extra: 4 })],
    ["chunk pertama bukan JSON", glb(undefined, { chunk: "BIN\0" })],
    ["glTF biasa tanpa VRM", glb({ asset: { version: "2.0" } })],
  ])("menolak isi palsu: %s", async (_, bytes) => {
    expect(await vrmProblem(file(bytes))).toBe("File ini bukan model VRM yang valid.");
  });

  it("tanpa file", async () => {
    expect(await vrmProblem(null)).toMatch(/Pilih file/);
  });

  it("isVrmName", () => {
    expect(isVrmName("a.vrm")).toBe(true);
    expect(isVrmName("a.vrm.zip")).toBe(false);
  });
});

describe("modelSource", () => {
  const id = "0123456789abcdef0123456789abcdef";
  it("model bawaan selalu 3D", () => {
    expect(modelSource(DEFAULT_PREFS, "http://x")).toEqual({ url: "/Yuna_lite.vrm", kind: "3d", custom: false });
  });
  it("model kustom dari backend, dengan jenisnya", () => {
    expect(modelSource({ outfit: `custom:${id}`, kind: "2.5d" }, "http://x")).toEqual({
      url: `http://x/api/avatars/${id}/file`,
      kind: "2.5d",
      custom: true,
    });
  });
  it("id aneh tidak dianggap model kustom", () => {
    expect(modelSource({ outfit: "custom:../../etc", kind: "2.5d" }, "http://x").custom).toBe(false);
  });
});
