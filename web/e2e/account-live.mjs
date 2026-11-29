// Real browser smoke for an isolated local account deployment.
import assert from "node:assert/strict";
import { randomBytes, randomInt } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { chromium, expect } from "@playwright/test";

const base = new URL(process.env.ROAMSYNC_SCOPE_TEST_URL ?? "http://127.0.0.1:4194/roamsync/");
assert.equal(base.hostname, "127.0.0.1");
assert.ok(base.pathname === "/roamsync/" || base.pathname === "/");
const evidence = process.env.ROAMSYNC_AUTH_SCREENSHOTS;
if (evidence) await mkdir(evidence, { recursive: true });

const browser = await chromium.launch({ channel: "msedge" });
try {
  const desktop = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const a = await desktop.newPage();
  const b = await phone.newPage();
  const api = path => new URL(`api/v1/${path}`, base).href;
  const page = path => new URL(path, base).href;
  const password = () => randomBytes(24).toString("base64url");
  const email = `${randomBytes(12).toString("hex")}@example.test`;
  const mobile = `138${String(randomInt(100_000_000)).padStart(8, "0")}`;
  const secretA = password();
  const secretB = password();
  const capability = await desktop.request.get(api("auth/me"));
  assert.equal(capability.status(), 200);
  assert.equal((await capability.json()).registration_enabled, true);

  await a.goto(page("login"));
  await expect(a.getByRole("heading", { name: "欢迎回来" })).toBeVisible();
  await expect(a.getByText("登录后，继续你的旅行计划。", { exact: true })).toHaveCount(0);
  await expect(a.getByRole("link", { name: "查看示例行程" })).toHaveCount(0);
  if (evidence) await a.screenshot({ path: join(evidence, "login-desktop.png"), fullPage: true });
  await b.goto(page("register"));
  await expect(b.getByRole("heading", { name: "创建账号" })).toBeVisible();
  await expect(b.getByText("收藏灵感，在电脑和手机上接续行程。", { exact: true })).toHaveCount(0);
  await expect(b.getByText(/请使用测试联系方式/)).toHaveCount(0);
  await expect(b.getByLabel("验证码")).toHaveValue("111111");
  if (evidence) await b.screenshot({ path: join(evidence, "register-mobile.png"), fullPage: true });

  async function register(tab, identifier, secret, kind) {
    await tab.goto(page("register"));
    await expect(tab.getByRole("heading", { name: "创建账号" })).toBeVisible();
    if (kind === "phone") await tab.getByText("手机号", { exact: true }).first().click();
    await tab.locator("#auth-identifier").fill(identifier);
    await expect(tab.getByLabel("验证码")).toHaveValue("111111");
    await expect(tab.getByRole("button", { name: "获取测试码" })).toHaveCount(0);
    await tab.getByLabel("设置密码").fill(secret);
    await tab.getByRole("checkbox").check();
    const getChallenge = tab.waitForResponse(response => response.url() === api("auth/challenges"));
    await tab.getByRole("button", { name: "创建账号" }).click();
    assert.equal((await getChallenge).status(), 201);
    await expect(tab).toHaveURL(page(""));
  }

  await register(a, email, secretA, "email");
  const readMe = async context => (await context.request.get(api("auth/me"))).json();
  const owner = await readMe(desktop);
  assert.equal(owner.user.identifier, email);
  await a.reload();
  assert.equal((await readMe(desktop)).user.id, owner.user.id);
  const headers = { Origin: base.origin, "X-CSRF-Token": owner.csrf_token };
  const tripResponse = await desktop.request.post(api("trips"), {
    headers, data: { title: "浏览器账号隔离", destination: "杭州", start_date: "2030-08-01", end_date: "2030-08-02" },
  });
  assert.equal(tripResponse.status(), 201);
  const trip = await tripResponse.json();
  const sessionResponse = await desktop.request.post(api("assistant/sessions"), {
    headers, data: { trip_id: trip.id },
  });
  assert.equal(sessionResponse.status(), 200);
  const session = await sessionResponse.json();

  await register(b, mobile, secretB, "phone");
  assert.notEqual((await readMe(phone)).user.id, owner.user.id);
  assert.equal((await phone.request.get(api(`trips/${trip.id}`))).status(), 404);
  assert.equal((await phone.request.get(api(`assistant/sessions/${session.id}`))).status(), 404);
  await b.goto(page(`trips/${trip.id}`));
  await expect(b.getByText("浏览器账号隔离")).toHaveCount(0);

  await a.goto(page("account"));
  await a.getByRole("button", { name: "退出登录" }).click();
  await expect.poll(async () => (await readMe(desktop)).user).toBeNull();
  assert.equal((await desktop.request.get(api(`trips/${trip.id}`))).status(), 401);
  await a.goto(page(`trips/${trip.id}`));
  await expect(a.getByRole("heading", { name: "登录后继续" })).toBeVisible();
  await a.getByRole("button", { name: "登录", exact: true }).last().click();
  await a.getByLabel("邮箱地址").fill(email);
  await a.getByLabel("密码", { exact: true }).fill(secretA);
  await a.getByLabel("密码", { exact: true }).press("Enter");
  await expect(a).toHaveURL(page(`trips/${trip.id}`));
  assert.equal((await readMe(desktop)).user.id, owner.user.id);
  process.stdout.write(`PASS ${base.pathname} browser registration, refresh, A/B isolation, logout and source return\n`);
} finally {
  await browser.close();
}
