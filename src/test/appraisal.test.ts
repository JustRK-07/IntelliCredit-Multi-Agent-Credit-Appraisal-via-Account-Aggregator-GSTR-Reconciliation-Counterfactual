import { describe, expect, it } from "vitest";
import { lineSplitter } from "@/lib/appraisal";

describe("lineSplitter", () => {
  it("joins lines that arrive in pieces and keeps the last one without a newline", () => {
    const seen: string[] = [];
    const s = lineSplitter((l) => seen.push(l));
    ['{"a":', '1}\n{"b":2}\n{"c"', ":3}"].forEach(s.push);
    s.end();
    expect(seen).toEqual(['{"a":1}', '{"b":2}', '{"c":3}']);
  });
});
