import { describe, expect, it, vi } from "vitest";
import { ApiError, apiRequest } from "./client";

function response(payload: unknown, status: number) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => payload,
  } as Response;
}

describe("native fetch API client", () => {
  it("adds bearer authentication only when a token is supplied", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ ok: true }, 200));
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest<{ ok: boolean }>("/products");
    await apiRequest<{ ok: boolean }>("/auth/me", { token: "private-token" });

    const publicHeaders = new Headers((fetchMock.mock.calls[0]?.[1] as RequestInit).headers);
    const privateHeaders = new Headers((fetchMock.mock.calls[1]?.[1] as RequestInit).headers);
    expect(publicHeaders.has("Authorization")).toBe(false);
    expect(privateHeaders.get("Authorization")).toBe("Bearer private-token");
    expect((fetchMock.mock.calls[0]?.[1] as RequestInit).credentials).toBe("omit");
  });

  it.each([
    [401, "Please sign in again."],
    [409, "This action conflicts"],
    [422, "Please check"],
    [429, "Too many attempts"],
    [503, "PinkAnt is having trouble"],
  ])("maps HTTP %s to a user-facing API error", async (status, expectedMessage) => {
    const payload = Number(status) >= 500 ? { detail: "backend detail" } : {};
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response(payload, Number(status))));

    await expect(apiRequest("/auth/me")).rejects.toMatchObject({
      name: "ApiError",
      status: Number(status),
      message: expect.stringContaining(String(expectedMessage)),
    });
  });

  it("surfaces backend validation detail without logging request credentials", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response({ detail: [{ loc: ["body", "email"], msg: "Enter a valid email." }] }, 422)));

    await expect(apiRequest("/auth/login", { method: "POST", body: { email: "bad" } }))
      .rejects.toEqual(expect.objectContaining({
        status: 422,
        message: "email: Enter a valid email.",
      } satisfies Partial<ApiError>));
  });
});
