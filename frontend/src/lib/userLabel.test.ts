import { describe, expect, it } from "vitest";

import { userNameWithEmail } from "./userLabel";

describe("userNameWithEmail", () => {
  it("appends the e-mail in brackets", () => {
    expect(userNameWithEmail("Jane Doe", "jane@acme.com")).toBe("Jane Doe (jane@acme.com)");
  });

  it.each([null, undefined, ""])("is the name alone when the e-mail is %j", (email) => {
    expect(userNameWithEmail("Jane Doe", email)).toBe("Jane Doe");
  });
});
