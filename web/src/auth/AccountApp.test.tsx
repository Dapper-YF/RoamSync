import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";

const api = "/roamsync/api/v1";
const guest = { user: null, registration_enabled: true, recovery_enabled: false };
const signedIn = { ...guest, user: { id: "alpha", kind: "email", identifier: "test@example.com", test_account: true, verified: false }, csrf_token: "session-csrf" };
let AccountApp: typeof import("./AccountApp").AccountApp;
let runtime: typeof import("./runtime");

function json(body: unknown, status = 200) { return new Response(JSON.stringify(body), { status }); }
const fetcher = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>();

beforeAll(async () => {
  vi.stubEnv("BASE_URL", "/roamsync/");
  vi.stubEnv("VITE_ROAMSYNC_ACCOUNTS", "true");
  ({ AccountApp } = await import("./AccountApp"));
  runtime = await import("./runtime");
});
beforeEach(() => { fetcher.mockReset(); vi.stubGlobal("fetch", fetcher); });
afterEach(() => { cleanup(); runtime.setRequestSession(); runtime.clearPrivateState(); });

function open(route: string) { return render(<StrictMode><MemoryRouter basename="/roamsync/" initialEntries={[`/roamsync${route}`]}><AccountApp /></MemoryRouter></StrictMode>); }

describe("the hosted account workspace", () => {
  it("shows the login gate on a private deep link without requesting private data", async () => {
    fetcher.mockImplementation(async () => json(guest));
    open("/trips/77");
    expect(await screen.findByRole("heading", { name: "登录后继续" })).toBeInTheDocument();
    expect(new Set(fetcher.mock.calls.map(([path]) => path))).toEqual(new Set([`${api}/auth/me`]));
    fireEvent.click(screen.getByRole("main").querySelector("button")!);
    expect(await screen.findByRole("heading", { name: "欢迎回来" })).toBeInTheDocument();
  });

  it("keeps the email on a failed login and never persists the password", async () => {
    fetcher.mockImplementation(async path => path.endsWith("/auth/me") ? json(guest) : json({ detail: { message: "账号或密码不正确。" } }, 401));
    open("/login");
    const email = await screen.findByLabelText("邮箱地址");
    const password = screen.getByLabelText("密码", { exact: true });
    fireEvent.change(email, { target: { value: "test@example.com" } });
    fireEvent.change(password, { target: { value: "a test-only passphrase" } });
    fireEvent.click(screen.getByRole("button", { name: "显示密码" }));
    expect(password).toHaveAttribute("type", "text");
    fireEvent.submit(screen.getByRole("button", { name: "登录" }).closest("form")!);
    expect(await screen.findByRole("alert")).toHaveTextContent("账号或密码不正确");
    expect(email).toHaveValue("test@example.com");
    expect(password).toHaveValue("");
    expect(password).toHaveAttribute("type", "password");
    expect(Object.values(localStorage)).not.toContain("a test-only passphrase");
  });

  it("keeps a guest AI draft in memory and restores it without sending it after login", async () => {
    fetcher.mockImplementation(async (path, init) => {
      if (path.endsWith("/auth/me")) return json(guest);
      if (path.endsWith("/auth/login")) return json(signedIn);
      if (path.endsWith("/assistant/sessions") && init?.method === "POST") return json({ id: "session", messages: [] });
      return json([]);
    });
    open("/");
    const draft = await screen.findByPlaceholderText("输入你的旅行问题");
    fireEvent.change(draft, { target: { value: "周末想去杭州" } });
    fireEvent.submit(draft.closest("form")!);
    const email = await screen.findByLabelText("邮箱地址");
    expect(new Set(fetcher.mock.calls.map(([path]) => path))).toEqual(new Set([`${api}/auth/me`]));
    fireEvent.change(email, { target: { value: "test@example.com" } });
    fireEvent.change(screen.getByLabelText("密码", { exact: true }), { target: { value: "a test-only passphrase" } });
    fireEvent.submit(screen.getByRole("button", { name: "登录" }).closest("form")!);
    await waitFor(() => expect(screen.getByRole("textbox")).toHaveValue("周末想去杭州"));
    expect(fetcher.mock.calls.some(([path]) => path.includes("/messages"))).toBe(false);
    const sessionCreation = fetcher.mock.calls.find(([path, opts]) => path.endsWith("/assistant/sessions") && opts?.method === "POST");
    if (sessionCreation) expect(new Headers(sessionCreation[1]?.headers).get("X-CSRF-Token")).toBe("session-csrf");
  });

  it("prefills the test code, requires terms, and reuses a challenge when correcting the code", async () => {
    fetcher.mockImplementation(async path => path.endsWith("/auth/me") ? json(guest) : path.endsWith("/auth/challenges")
      ? json({ challenge_id: "phone-challenge", expires_in: 600 })
      : json({ detail: { field: "code", code: "invalid_challenge", message: "测试码无效或已过期，请重新获取。" } }, 422));
    open("/register");
    fireEvent.click(await screen.findByRole("radio", { name: "手机号" }));
    fireEvent.change(screen.getByRole("textbox", { name: "手机号（+86）" }), { target: { value: "13800000019" } });
    const verification = screen.getByLabelText("验证码");
    expect(verification).toHaveValue("111111");
    expect(screen.queryByRole("button", { name: "获取测试码" })).not.toBeInTheDocument();
    fireEvent.change(verification, { target: { value: "111112" } });
    fireEvent.change(screen.getByLabelText("设置密码"), { target: { value: "a test-only passphrase" } });
    const form = screen.getByRole("button", { name: "创建账号" }).closest("form")!;
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("请阅读并同意");
    expect(fetcher.mock.calls.some(([path]) => /\/auth\/(?:register|challenges)$/.test(path))).toBe(false);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("验证码不正确或已失效");
    const [path, request] = fetcher.mock.calls.find(([url]) => url.endsWith("/auth/register"))!;
    expect(path).toBe(`${api}/auth/register`);
    expect(JSON.parse(String(request?.body))).toMatchObject({ kind: "phone", identifier: "+8613800000019", challenge_id: "phone-challenge", accepted_terms: true, code: "111112" });
    fireEvent.change(verification, { target: { value: "111111" } });
    fireEvent.submit(form);
    await waitFor(() => expect(fetcher.mock.calls.filter(([url]) => url.endsWith("/auth/register"))).toHaveLength(2));
    expect(fetcher.mock.calls.filter(([url]) => url.endsWith("/auth/challenges"))).toHaveLength(1);
    expect(JSON.parse(String(fetcher.mock.calls.at(-1)?.[1]?.body))).toMatchObject({ challenge_id: "phone-challenge", code: "111111" });
  });

  it("requires mail verification in the production account environment", async () => {
    fetcher.mockImplementation(async path => {
      if (path.endsWith("/auth/me")) return json({ ...guest, verification_mode: "email" });
      if (path.endsWith("/auth/challenges")) return json({ challenge_id: "email-fixture", expires_in: 600 });
      return json({ ...signedIn, verification_mode: "email" });
    });
    open("/register");
    const address = await screen.findByLabelText("邮箱地址");
    expect(screen.queryByRole("radio", { name: "手机号" })).not.toBeInTheDocument();
    const verification = screen.getByLabelText("验证码");
    expect(verification).toHaveValue("");
    fireEvent.change(address, { target: { value: "member@example.test" } });
    fireEvent.change(screen.getByLabelText("设置密码"), { target: { value: "a production fixture passphrase" } });
    fireEvent.click(screen.getByRole("checkbox"));
    const form = screen.getByRole("button", { name: "创建账号" }).closest("form")!;
    fireEvent.submit(form);
    expect(await screen.findByRole("alert")).toHaveTextContent("请先发送邮箱验证码");
    expect(fetcher.mock.calls.some(([path]) => path.endsWith("/auth/register"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "发送验证码" }));
    expect(await screen.findByRole("status")).toHaveTextContent("验证码已发送");
    fireEvent.change(verification, { target: { value: "723910" } });
    fireEvent.submit(form);
    await waitFor(() => expect(fetcher.mock.calls.filter(([path]) => path.endsWith("/auth/register"))).toHaveLength(1));
    const request = fetcher.mock.calls.find(([path]) => path.endsWith("/auth/register"))?.[1];
    expect(JSON.parse(String(request?.body))).toMatchObject({ identifier: "member@example.test", challenge_id: "email-fixture", code: "723910" });
  });

  it("returns to a public place after login and saves the intended favorite exactly once", async () => {
    const placeId = "81b297d9-18fa-4994-9c41-a41bfee8224d";
    fetcher.mockImplementation(async (path, request) => {
      if (path.endsWith("/auth/me")) return json(guest);
      if (path.endsWith("/auth/login")) return json(signedIn);
      if (path.includes("/me/favorites/")) return json({ is_favorite: request?.method === "PUT" });
      if (path.endsWith(`/places/${placeId}`)) return json({
        ref: { place_id: placeId, external_ref: { provider: "amap", provider_place_id: "test-place" } },
        name: "演示公园", city: "杭州", category: "attraction", location: { longitude: 120.14, latitude: 30.25 },
        source: { source_url: "https://example.com", fetched_at: "2026-11-19", freshness: "fresh" },
      });
      return json({});
    });
    open(`/places/${placeId}`);
    fireEvent.click(await screen.findByText("收藏地点", { selector: "button" }));
    expect(fetcher.mock.calls.some(([path]) => path.includes("/me/favorites/"))).toBe(false);
    fireEvent.change(await screen.findByLabelText("邮箱地址"), { target: { value: "test@example.com" } });
    fireEvent.change(screen.getByLabelText("密码", { exact: true }), { target: { value: "a test-only passphrase" } });
    fireEvent.submit(screen.getByRole("button", { name: "登录" }).closest("form")!);
    expect(await screen.findByText("已收藏", { selector: "button" }, { timeout: 2500 })).toHaveAccessibleName("已收藏");
    const writes = fetcher.mock.calls.filter(([path, init]) => path.includes("/me/favorites/") && init?.method === "PUT");
    expect(writes).toHaveLength(1);
    expect(new Headers(writes[0][1]?.headers).get("X-CSRF-Token")).toBe("session-csrf");
  });

  it("asks for login on session expiry and does not restore a private view to a different account", async () => {
    fetcher.mockImplementation(async path => {
      if (path.endsWith("/auth/me")) return json(signedIn);
      if (path.endsWith("/auth/login")) return json({ ...signedIn, user: { ...signedIn.user, id: "beta" } });
      if (path.endsWith("/me/favorites")) return json({}, 401);
      return json({ id: "session", messages: [] });
    });
    open("/favorites");
    expect(await screen.findByText("登录已过期，重新登录后可继续刚才的操作。")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("邮箱地址"), { target: { value: "other@example.com" } });
    fireEvent.change(screen.getByLabelText("密码", { exact: true }), { target: { value: "another test passphrase" } });
    fireEvent.submit(screen.getByRole("button", { name: "登录" }).closest("form")!);
    await waitFor(() => expect(screen.getByLabelText("AI 聊天")).toHaveAttribute("aria-current", "page"));
    const login = fetcher.mock.calls.findIndex(([path]) => path.endsWith("/auth/login"));
    expect(fetcher.mock.calls.slice(login + 1).some(([path]) => path.endsWith("/me/favorites"))).toBe(false);
  });
});
