/**
 * Memutus segitiga mesh yang menyambung dua anggota badan yang seharusnya terpisah.
 *
 * Model hasil generate/decimate sering dibuat dengan kaki saling menempel dan tangan menempel
 * di rok. Bagian yang menempel itu ikut tersambung jadi satu permukaan, sehingga saat kaki
 * melangkah atau tangan melambai, segitiga penyambungnya melar seperti selaput.
 */

/** Kelompok anggota badan untuk sebuah tulang humanoid (null = bukan anggota badan). */
export function limbOf(humanBone) {
  const m = /^(left|right)(UpperLeg|LowerLeg|Foot|Toes|Shoulder|UpperArm|LowerArm|Hand|Thumb|Index|Middle|Ring|Little)/.exec(
    humanBone ?? "",
  );
  if (!m) return null;
  const side = m[1] === "left" ? "L" : "R";
  if (/Leg|Foot|Toes/.test(m[2])) return `${side}leg`;
  if (/Shoulder|UpperArm/.test(m[2])) return `${side}arm`;
  return `${side}hand`; // lengan bawah, tangan, jari
}

/**
 * Apakah segitiga dengan kelompok anggota badan a, b, c menyambung bagian yang terpisah:
 * kaki kiri dengan kaki kanan, atau lengan bawah/tangan dengan apa pun selain lengannya sendiri.
 */
export function isBridge(a, b, c) {
  const g = [a, b, c];
  if (g.includes("Lleg") && g.includes("Rleg")) return true;
  for (const side of ["L", "R"]) {
    if (!g.includes(`${side}hand`)) continue;
    if (g.some((x) => x !== `${side}hand` && x !== `${side}arm`)) return true;
  }
  return false;
}

/**
 * Bobot skin satu vertex tanpa tarikan dari anggota badan lain, dinormalkan lagi.
 * Misal vertex sepatu kanan yang ikut 30% ke kaki kiri akan melar ke kiri saat melangkah.
 * groups: kelompok tiap tulang yang memengaruhi vertex ini. Mengembalikan null kalau tidak berubah.
 */
export function cleanWeights(weights, groups) {
  let best = 0;
  for (let c = 1; c < weights.length; c++) if (weights[c] > weights[best]) best = c;
  const own = groups[best];
  const out = weights.map((w, c) => (w > 0 && isBridge(own, groups[c], groups[c]) ? 0 : w));
  const sum = out.reduce((a, b) => a + b, 0);
  if (sum === weights.reduce((a, b) => a + b, 0)) return null;
  return out.map((w) => w / sum);
}

/**
 * Indeks segitiga baru tanpa segitiga penyambung.
 * index: indeks segitiga (3 per segitiga); groups: kelompok per vertex (lihat limbOf).
 * Mengembalikan null kalau tidak ada yang perlu dibuang.
 */
export function withoutBridges(index, groups) {
  const keep = [];
  for (let t = 0; t < index.length; t += 3) {
    const [i, j, k] = [index[t], index[t + 1], index[t + 2]];
    if (!isBridge(groups[i], groups[j], groups[k])) keep.push(i, j, k);
  }
  return keep.length === index.length ? null : keep;
}
