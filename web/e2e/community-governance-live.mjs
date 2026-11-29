// Real browser acceptance; use a dedicated, migrated PostgreSQL database.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHmac, randomUUID } from "node:crypto";
import { mkdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const base = new URL(process.env.ROAMSYNC_SCOPE_TEST_URL ?? "http://127.0.0.1:4401/");
const database = new URL(process.env.DATABASE_URL ?? "postgresql://localhost/missing");
assert.equal(base.hostname, "127.0.0.1");
assert.match(database.pathname, /^\/roamsync_test_governance(?:_\w+)?$/);
assert.equal(process.env.ROAMSYNC_AUTH_MODE, "isolated_test");
const backend = fileURLToPath(new URL("../../backend/", import.meta.url));
const python = process.env.ROAMSYNC_TEST_PYTHON ?? join(backend, ".venv", "Scripts", "python.exe");
const output = process.env.ROAMSYNC_GOVERNANCE_SCREENSHOTS;
if (output) await mkdir(output, { recursive: true });
const image = await readFile(join(backend, "app", "place_content", "media", "xiamen-baicheng-beach-0-480.jpg"));
const path = suffix => new URL(suffix, base).href;
const api = suffix => path("api/v1/" + suffix);

async function json(response) {
  assert.ok(response.ok(), `${response.status()} ${await response.text()}`);
  return response.json();
}

async function register(context) {
  const identity = { kind: "email", identifier: `${randomUUID()}@example.test` };
  const password = randomUUID();
  const origin = { Origin: base.origin };
  const challenge = await json(await context.request.post(api("auth/challenges"), { headers: origin, data: identity }));
  const session = await json(await context.request.post(api("auth/register"), {
    headers: origin, data: { ...identity, challenge_id: challenge.challenge_id, code: "111111",
      password, accepted_terms: true, channel: "web" },
  }));
  return { context, id: session.user.id, password, headers: { ...origin, "X-CSRF-Token": session.csrf_token } };
}

function enroll(member, role) {
  // Explicit fixture-only provisioning. The separate staff test exercises the
  // production authorization path for granting and revoking these roles.
  return execFileSync(python, ["-c", `
import asyncio
from datetime import datetime, UTC
import sys
from uuid import UUID
from app.auth.community_access import enroll_staff
from app.auth.config import AuthConfig
from app.auth.models import AuthStaffGrant
from app.auth.service import AuthService
from app.database import session_factory

async def fixture():
    account = UUID(sys.argv[1])
    assert AuthConfig.from_env().mode == "isolated_test"
    async with session_factory.begin() as db:
        db.add(AuthStaffGrant(account_id=account, role=sys.argv[2], granted_at=datetime.now(UTC)))
    print(await enroll_staff(AuthService(AuthConfig.from_env()), account))

with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
    runner.run(fixture())
`, member.id, role], { cwd: backend, encoding: "utf8" }).trim();
}

function totp(secret) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let carry = 0;
  let bits = 0;
  const bytes = [];
  for (const char of secret.replace(/=+$/, "")) {
    carry = carry << 5 | alphabet.indexOf(char);
    bits += 5;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((carry >> bits) & 255);
    }
  }
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const digest = createHmac("sha1", Buffer.from(bytes)).update(counter).digest();
  const start = digest[digest.length - 1] & 15;
  return String(((digest.readUInt32BE(start) & 0x7fffffff) % 1_000_000)).padStart(6, "0");
}

async function get(context, suffix) {
  return context.request.get(api(suffix));
}
async function send(member, method, suffix, data) {
  return member.context.request[method](api(suffix), { headers: member.headers, data });
}

const browser = await chromium.launch({ channel: "msedge" });
try {
  const guest = await browser.newContext();
  const a = await register(await browser.newContext({ viewport: { width: 1440, height: 900 } }));
  const b = await register(await browser.newContext({ viewport: { width: 390, height: 844 } }));
  const moderator = await register(await browser.newContext({ viewport: { width: 1440, height: 900 } }));
  const reviewer = await register(await browser.newContext());
  const system = await register(await browser.newContext());
  const moderatorKey = enroll(moderator, "community_moderator");
  const reviewerKey = enroll(reviewer, "community_moderator");
  const systemKey = enroll(system, "system_admin");

  assert.equal((await get(guest, "admin/community/posts")).status(), 401);
  assert.equal((await get(b.context, "admin/community/posts")).status(), 403);
  assert.equal((await get(moderator.context, "admin/community/cases")).status(), 403);
  await json(await send(a, "put", "community/me/profile", { nickname: "内测作者", avatar: 2 }));

  const staged = await json(await a.context.request.post(api("community/media"), {
    headers: { ...a.headers, "Content-Type": "image/jpeg" }, data: image,
  }));
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 404);
  assert.equal((await get(b.context, `community/media/${staged.id}`)).status(), 404);
  assert.equal((await get(a.context, `community/media/${staged.id}`)).status(), 200);
  const invalid = await a.context.request.post(api("community/media"), {
    headers: { ...a.headers, "Content-Type": "image/jpeg" }, data: Buffer.from("<svg/>"),
  });
  assert.equal(invalid.status(), 422);

  const title = "社区审核演示 " + randomUUID().slice(0, 8);
  const postSpec = { kind: "journal", title, body: "第一版公开内容。", author: "不公开此昵称", city: "厦门", media_ids: [staged.id] };
  assert.equal((await send(b, "post", "community/share/preview", postSpec)).status(), 422);
  const preview = await json(await send(a, "post", "community/share/preview", postSpec));
  const submission = { ...postSpec, fingerprint: preview.fingerprint, request_id: randomUUID() };
  const post = await json(await send(a, "post", "community/posts", submission));
  assert.equal(post.id, (await json(await send(a, "post", "community/posts", submission))).id);
  assert.equal(post.author, "内测作者");
  assert.equal(post.avatar, 2);
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 200);
  assert.equal((await send(b, "put", `community/posts/${post.id}`, { title, body: "越权", expected_version: post.version })).status(), 404);

  const visitor = await b.context.newPage();
  await visitor.goto(path(`discover/${post.id}`));
  await expect(visitor.getByRole("heading", { name: title })).toBeVisible();
  await visitor.getByRole("button", { name: "举报", exact: true }).click();
  await visitor.getByLabel("举报原因").selectOption("privacy");
  await visitor.getByLabel("补充说明").fill("需要核查第一版的公开信息。");
  await visitor.getByRole("button", { name: "提交举报" }).click();
  await expect(visitor.getByText(/举报已受理/)).toBeVisible();
  const reportData = { category: "privacy", description: "重复请求", expected_revision: post.revision };
  const repeated = await json(await send(b, "post", `community/posts/${post.id}/reports`, reportData));
  assert.equal((await json(await get(b.context, "community/me/reports"))).items[0].id, repeated.id);

  await json(await send(a, "put", `community/posts/${post.id}`, {
    title, body: "第二版公开内容。", expected_version: post.version,
  }));
  const operator = await moderator.context.newPage();
  await operator.goto(path("admin/community?view=cases"));
  await expect(operator.getByRole("heading", { name: "管理员二次验证" })).toBeVisible();
  await operator.getByLabel("动态验证码").fill(totp(moderatorKey));
  await operator.getByRole("button", { name: "验证并进入后台" }).click();
  const card = operator.getByRole("listitem").filter({ hasText: title }).first();
  await card.getByRole("button", { name: "查看案件" }).click();
  await operator.getByText("查看当时的分享", { exact: true }).first().click();
  await expect(operator.getByText("第一版公开内容。", { exact: true }).first()).toBeVisible();
  await operator.getByLabel("处理决定").selectOption("hide");
  await operator.getByLabel("处理原因").fill("测试下架，请联系社区团队复核。");
  await operator.getByRole("button", { name: "下架帖子", exact: true }).click();
  await expect.poll(async () => (await get(guest, `community/posts/${post.id}`)).status()).toBe(404);
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 404);
  assert.equal((await get(moderator.context, `admin/community/media/${staged.id}`)).status(), 200);
  if (output) await operator.screenshot({ path: join(output, "moderator-case.png") });

  const author = await a.context.newPage();
  await author.goto(path("discover/me?view=notifications"));
  await author.getByRole("button", { name: "提交申诉" }).click();
  await author.getByLabel("申诉理由").fill("第二版已经更新，申请另一位管理员复核。");
  await author.getByRole("button", { name: "确认申诉" }).click();
  await expect(author.getByText(/申诉状态/)).toBeVisible();
  const appeal = (await json(await get(moderator.context, "admin/community/appeals"))).items.find(item => item.owner_id === a.id);
  assert.equal(appeal.original_reason, "测试下架，请联系社区团队复核。");
  const reverse = { action: "reverse", reason: "复核通过", expected_version: appeal.version };
  assert.equal((await send(moderator, "post", `admin/community/appeals/${appeal.id}/decision`, reverse)).status(), 403);
  await json(await send(reviewer, "post", "auth/staff/verify", { code: totp(reviewerKey) }));
  await json(await send(reviewer, "post", `admin/community/appeals/${appeal.id}/decision`, reverse));
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 200);

  const trip = await json(await send(a, "post", "trips", {
    title: "私人验收行程", destination: "厦门", start_date: "2035-08-01", end_date: "2035-08-01",
  }));
  const [day] = await json(await get(a.context, `trips/${trip.id}/days`));
  assert.equal((await get(moderator.context, `trips/${trip.id}`)).status(), 404);
  const route = (await json(await get(guest, "community/posts?kind=route&city=厦门"))).items.find(item => item.sample);
  const firstStop = { day_id: day.id, start_time: "14:00", stop_indices: [0] };
  const firstPreview = await json(await send(a, "post", `community/posts/${route.id}/import-preview`, firstStop));
  const previousImport = { ...firstStop, expected_version: firstPreview.version, request_id: randomUUID() };
  await json(await send(a, "post", `community/posts/${route.id}/imports`, previousImport));
  const nextStop = { ...firstStop, start_time: "16:00", stop_indices: [1] };
  const nextPreview = await json(await send(a, "post", `community/posts/${route.id}/import-preview`, nextStop));
  const pendingImport = { ...nextStop, expected_version: nextPreview.version, request_id: randomUUID() };
  const hidden = await json(await send(moderator, "post", `admin/community/posts/${route.id}/decision`, {
    action: "hide", reason: "验收导入权限", expected_version: route.version,
  }));
  assert.equal((await send(a, "post", `community/posts/${route.id}/imports`, pendingImport)).status(), 404);
  assert.equal((await json(await send(a, "post", `community/posts/${route.id}/imports`, previousImport))).count, 1);
  assert.equal((await json(await get(a.context, `trips/${trip.id}/days`)))[0].activities.length, 1);
  await json(await send(reviewer, "post", `admin/community/posts/${route.id}/decision`, {
    action: "restore", reason: "已完成导入验收", expected_version: hidden.version,
  }));
  await json(await send(moderator, "put", `admin/community/users/${a.id}/restriction`, { days: 1, reason: "验收禁发范围" }));
  assert.equal((await send(a, "post", "community/share/preview", postSpec)).status(), 403);
  assert.equal((await get(a.context, `trips/${trip.id}`)).status(), 200);
  await json(await send(moderator, "put", `admin/community/users/${a.id}/restriction`, { days: 0, reason: "验收解除禁发" }));

  await json(await send(system, "post", "auth/staff/verify", { code: totp(systemKey) }));
  assert.equal((await get(system.context, "admin/community/posts")).status(), 403);
  const stats = await json(await get(system.context, "admin/community/stats"));
  assert.equal(typeof stats.posts, "number");
  await json(await send(system, "put", "admin/community/settings", { read_only: true }));
  assert.equal((await send(a, "post", "community/share/preview", postSpec)).status(), 503);
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 200);
  await json(await send(system, "put", "admin/community/settings", { read_only: false }));
  const audit = await json(await get(system.context, "admin/community/audit?q=post_hidden"));
  assert.ok(audit.items.some(row => row.target_id === post.id));
  assert.equal((await send(a, "delete", `community/posts/${post.id}`)).status(), 204);
  assert.equal((await get(guest, `community/media/${staged.id}`)).status(), 404);
  assert.equal((await send(a, "post", "community/posts", submission)).status(), 409);

  const sample = (await json(await get(guest, "community/posts?kind=journal"))).items.find(item => item.sample);
  await json(await send(moderator, "post", `community/posts/${sample.id}/reports`, {
    category: "other", description: "验收清理账号资料后的审核回避。",
  }));
  const recusal = (await json(await get(moderator.context, "admin/community/cases?status=open"))).items
    .find(item => item.post_id === sample.id);
  assert.equal((await send(moderator, "post", "auth/clear-data", { password: moderator.password })).status(), 204);
  assert.equal((await json(await get(moderator.context, "community/me/reports"))).items.length, 0);
  const dismiss = { action: "dismiss", reason: "验收回避机制", expected_version: recusal.version };
  assert.equal((await send(moderator, "post", `admin/community/cases/${recusal.id}/decision`, dismiss)).status(), 403);
  await json(await send(reviewer, "post", `admin/community/cases/${recusal.id}/decision`, dismiss));
  console.log("Community governance acceptance passed: staff login, posting, upload visibility, evidence, appeal, restrictions, audit and read-only mode.");
} finally {
  await browser.close();
}
