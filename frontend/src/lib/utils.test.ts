import { describe, expect, it } from "vitest"
import { cn } from "./utils"

describe("cn", () => {
  it("keeps the last Tailwind class", () => expect(cn("px-2", "px-4")).toBe("px-4"))
})

