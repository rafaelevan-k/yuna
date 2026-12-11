import { describe, expect, it } from "vitest";
import { mailLine } from "./mail.js";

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
