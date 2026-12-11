import { describe, expect, it } from "vitest";
import { inboxLine, mailLine } from "./mail.js";

describe("mailLine", () => {
  it("announces a sent email", () => {
    expect(mailLine({ status: "sent", to: ["tim@kantor.com"], subject: "Gathering" }, "Revs")).toBe(
      'Revs, email "Gathering" ke tim@kantor.com sudah aku kirim ya!',
    );
  });
  it("shortens many recipients", () => {
    expect(mailLine({ status: "sent", to: ["a@x.com", "b@x.com", "c@x.com"] }, "Revs")).toContain("a@x.com dan 2 lainnya");
  });
  it("explains failures and missed emails", () => {
    expect(mailLine({ status: "failed", to: ["a@x.com"] }, "Revs")).toContain("gagal");
    expect(mailLine({ status: "missed", to: ["a@x.com"] }, "Revs")).toContain("tidak menyala");
  });
});

describe("inboxLine", () => {
  it("names the sender and subject of one email", () => {
    expect(inboxLine([{ from_name: "Budi Santoso", from: "budi@x.com", subject: "Rapat besok" }], "Revs")).toBe(
      'Revs, ada email penting dari Budi Santoso: Rapat besok. Mau aku ringkas? Bilang "ringkas emailnya".',
    );
  });
  it("groups several emails by sender", () => {
    const line = inboxLine(
      [
        { from_name: "Budi", subject: "a" },
        { from_name: "Ani", subject: "b" },
        { from_name: "Budi", subject: "c" },
      ],
      "Revs",
    );
    expect(line).toBe('Revs, ada 3 email penting baru, dari Budi dan Ani. Bilang "ringkas nomor 1" kalau mau aku ringkas.');
  });
  it("falls back to the address", () => {
    expect(inboxLine([{ from_name: "", from: "x@y.com", subject: "Hai" }], "Revs")).toContain("dari x@y.com");
  });
});
