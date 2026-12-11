/**
 * Pemeriksaan file VRM di sisi aplikasi, sebelum dikirim ke backend (backend memeriksa ulang
 * dengan aturan yang sama, lihat backend/app/services/avatars.py):
 *  - nama file berakhiran .vrm
 *  - isinya GLB versi 2 yang utuh (magic "glTF", panjang di header = ukuran file, chunk JSON)
 *  - JSON-nya memakai ekstensi VRM ("VRM" untuk VRM 0.x, "VRMC_vrm" untuk VRM 1.0)
 * Hanya awal file yang dibaca, jadi cepat juga untuk model besar.
 */
export const MAX_AVATAR_MB = 200;
export const AVATAR_KINDS = Object.freeze({
  "2.5d": { label: "2.5D", hint: "Tampil datar tanpa perspektif seperti karakter anime, dan tetap menghadap kamu saat berjalan." },
  "3d": { label: "3D", hint: "Tampil dengan perspektif penuh dan menoleh ke arah jalannya, seperti Yuna bawaan." },
});
const GLB_MAGIC = 0x46546c67; // "glTF"
const CHUNK_JSON = 0x4e4f534a; // "JSON"
const VRM_EXTENSIONS = ["VRM", "VRMC_vrm"];

export const isVrmName = (name) => /\.vrm$/i.test(String(name ?? "").trim());

/** Pesan kesalahan (string) kalau file bukan VRM yang bisa diupload, atau null kalau aman. */
export async function vrmProblem(file) {
  if (!file) return "Pilih file model dulu.";
  if (!isVrmName(file.name)) return "Hanya file .vrm yang bisa diupload.";
  if (file.size > MAX_AVATAR_MB * 1024 * 1024) return `File terlalu besar (maks ${MAX_AVATAR_MB} MB).`;
  const notVrm = "File ini bukan model VRM yang valid.";
  if (file.size < 20) return notVrm;
  const head = new DataView(await file.slice(0, 20).arrayBuffer());
  const magic = head.getUint32(0, true);
  const version = head.getUint32(4, true);
  const length = head.getUint32(8, true);
  const chunkLen = head.getUint32(12, true);
  const chunkType = head.getUint32(16, true);
  if (magic !== GLB_MAGIC || version !== 2 || length !== file.size) return notVrm;
  if (chunkType !== CHUNK_JSON || chunkLen === 0 || chunkLen > file.size - 20) return notVrm;
  let doc;
  try {
    doc = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await file.slice(20, 20 + chunkLen).arrayBuffer()));
  } catch {
    return notVrm;
  }
  const used = Array.isArray(doc?.extensionsUsed) ? doc.extensionsUsed : [];
  const exts = doc?.extensions && typeof doc.extensions === "object" ? Object.keys(doc.extensions) : [];
  return VRM_EXTENSIONS.some((e) => used.includes(e) || exts.includes(e)) ? null : notVrm;
}
