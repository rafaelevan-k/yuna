import { describe, expect, it } from "vitest";
import { createSSEParser } from "@/api/client";

describe("createSSEParser", () => {
  it("parses message, error and end events", () => {
    const p = createSSEParser();
    const events = p.push(": connected\n\ndata: Halo\n\nevent: error\ndata: gagal\n\nevent: end\ndata: [DONE]\n\n");
    expect(events).toEqual([
      { event: "message", data: "Halo" },
      { event: "error", data: "gagal" },
      { event: "end", data: "[DONE]" },
    ]);
  });

  it("handles events split across chunks", () => {
    const p = createSSEParser();
    expect(p.push("data: Ha")).toEqual([]);
    expect(p.push("lo\n")).toEqual([]);
    expect(p.push("\ndata: lagi\n\n")).toEqual([
      { event: "message", data: "Halo" },
      { event: "message", data: "lagi" },
    ]);
  });

  it("joins multi-line data and keeps meaningful leading spaces", () => {
    const p = createSSEParser();
    // backend mengirim token " dunia" (spasi di depan) dan baris baru sebagai data: ganda
    expect(p.push("data:  dunia\n\ndata: baris1\ndata: baris2\n\n")).toEqual([
      { event: "message", data: " dunia" },
      { event: "message", data: "baris1\nbaris2" },
    ]);
  });

  it("accepts CRLF line endings", () => {
    expect(createSSEParser().push("data: ok\r\n\r\n")).toEqual([{ event: "message", data: "ok" }]);
  });
});
