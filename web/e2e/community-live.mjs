// Real browser and PostgreSQL acceptance for the isolated account deployment.
import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { chromium, expect } from "@playwright/test";

const base = new URL(process.env.ROAMSYNC_SCOPE_TEST_URL ?? "http://127.0.0.1:4399/");
assert.equal(base.hostname, "127.0.0.1");
assert.ok(["/", "/roamsync/"].includes(base.pathname));
const evidence = process.env.ROAMSYNC_COMMUNITY_SCREENSHOTS;
if (evidence) await mkdir(evidence, { recursive: true });

const url = path => new URL(path, base).href;
const api = path => url("api/v1/" + path);
const sampleTitle = "厦门半日，从展厅走到海边";
const museum = "厦门市博物馆";
const beach = "白城沙滩";

async function json(response) {
  assert.ok(response.ok(), `${response.status()} ${await response.text()}`);
  return response.json();
}

async function register(context) {
  const identity = { kind: "email", identifier: `${randomUUID()}@example.test` };
  const origin = { Origin: base.origin };
  const challenge = await json(await context.request.post(api("auth/challenges"), { headers: origin, data: identity }));
  const session = await json(await context.request.post(api("auth/register"), {
    headers: origin, data: { ...identity, challenge_id: challenge.challenge_id, code: "111111",
      password: randomUUID(), accepted_terms: true, channel: "web" },
  }));
  return { ...origin, "X-CSRF-Token": session.csrf_token };
}

async function trip(context, headers, title) {
  const record = await json(await context.request.post(api("trips"), { headers, data: {
    title, destination: "厦门", start_date: "2035-08-01", end_date: "2035-08-02",
    accommodation: "演示住宿私密地址", total_budget_fen: 12000, daily_budget_fen: 6000,
  } }));
  const days = await json(await context.request.get(api(`trips/${record.id}/days`)));
  return { ...record, days };
}

async function preview(context, headers, postId, data) {
  return json(await context.request.post(api(`community/posts/${postId}/import-preview`), { headers, data }));
}

const browser = await chromium.launch({ channel: "msedge" });
try {
  const guest = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const contextA = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const contextB = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  const newTraveller = await browser.newContext();
  const front = await guest.newPage();
  await front.goto(url("discover"));
  await expect(front.getByRole("heading", { name: "发现", exact: true })).toBeVisible();
  await expect(front.getByRole("link", { name: new RegExp(sampleTitle) })).toBeVisible();
  const feed = await json(await guest.request.get(api("community/posts")));
  const sample = feed.items.find(post => post.title === sampleTitle);
  assert.ok(sample);
  assert.equal((await guest.request.get(api("community/posts?mine=true"))).status(), 401);
  for (const post of feed.items.filter(post => post.cover)) {
    assert.equal((await guest.request.get(api(`media/place-images/${post.cover.filename}`))).status(), 200);
  }
  if (evidence) {
    await front.locator(".community-card-photo img").first().evaluate(img => img.decode());
    await front.screenshot({ path: join(evidence, "discover-desktop.png") });
  }
  await front.getByRole("button", { name: "路线", exact: true }).click();
  await expect(front.getByRole("link", { name: new RegExp(sampleTitle) })).toBeVisible();
  await expect(front.getByRole("heading", { name: "在宽窄巷子慢走一下午" })).toHaveCount(0);
  await front.getByRole("button", { name: "半天", exact: true }).click();
  await expect(front.getByRole("link", { name: new RegExp(sampleTitle) })).toBeVisible();
  await expect(front.getByRole("button", { name: "半天", exact: true })).toHaveAttribute("aria-pressed", "true");

  await register(newTraveller);
  const c = await newTraveller.newPage();
  await c.goto(url(`discover/${sample.id}/import`));
  await expect(c.getByText(/还没有可用行程/)).toBeVisible();
  await c.getByLabel("出发日期").fill("2035-09-01");
  await c.getByRole("button", { name: "创建行程" }).click();
  await expect(c.getByLabel("日期").locator("option", { hasText: "2035-09-01" })).toHaveCount(1);
  await c.getByRole("button", { name: "预览安排" }).click();
  await expect(c.getByRole("button", { name: "确认加入" })).toBeEnabled();
  await c.getByRole("button", { name: "确认加入" }).click();
  await expect(c.getByRole("heading", { name: "已加入 2 个站点" })).toBeVisible();

  const headersA = await register(contextA);
  const headersB = await register(contextB);
  const tripA = await trip(contextA, headersA, "小禾的演示行程");
  const tripB = await trip(contextB, headersB, "小林的演示行程");
  const source = { day_id: tripA.days[1].id, start_time: "14:00", stop_indices: [0, 1] };
  const sourcePreview = await preview(contextA, headersA, sample.id, source);
  assert.deepEqual(sourcePreview.conflicts, []);
  assert.equal(sourcePreview.unknown_costs, 2);
  await json(await contextA.request.post(api(`community/posts/${sample.id}/imports`), {
    headers: headersA, data: { ...source, expected_version: sourcePreview.version, request_id: randomUUID() },
  }));
  const sourceDays = await json(await contextA.request.get(api(`trips/${tripA.id}/days`)));
  const museumActivity = sourceDays[1].activities[0];
  await json(await contextA.request.put(api(`activities/${museumActivity.id}`), {
    headers: headersA, data: { version: museumActivity.version, estimated_cost_fen: 8050, note: "私密活动备注" },
  }));
  const attempt = { day_id: tripB.days[1].id, start_time: "14:00", stop_indices: [1] };
  const targetPreview = await preview(contextB, headersB, sample.id, attempt);
  await json(await contextB.request.post(api(`community/posts/${sample.id}/imports`), {
    headers: headersB, data: { ...attempt, expected_version: targetPreview.version, request_id: randomUUID() },
  }));

  const a = await contextA.newPage();
  await a.goto(url(`trips/${tripA.id}?day=${tripA.days[1].id}`));
  await expect(a.getByRole("link", { name: "看看当地分享" })).toHaveAttribute("href", /\/discover\?city=/);
  await a.getByRole("link", { name: "分享当天路线" }).click();
  await expect(a.getByRole("heading", { name: "分享见闻" })).toBeVisible();
  await expect(a.getByLabel("日期")).toHaveValue(tripA.days[1].id);
  const title = `小禾的厦门下午 ${randomUUID().slice(0, 8)}`;
  await a.getByLabel("公开昵称").fill("小禾");
  await a.getByLabel("标题").fill(title);
  await a.getByLabel("想分享什么？").fill("记得给看展和换乘留时间。");
  await a.getByRole("checkbox", { name: new RegExp(museum) }).check();
  await a.getByRole("checkbox", { name: new RegExp(beach) }).check();
  await a.getByRole("button", { name: "预览分享" }).click();
  await expect(a.getByRole("heading", { name: "发布预览" })).toBeVisible();
  await expect(a.getByText(/¥/)).toHaveCount(0);
  await a.getByRole("button", { name: "返回编辑" }).click();
  await a.getByRole("checkbox", { name: /公开站点的计划花费/ }).check();
  await a.getByRole("button", { name: "厦门白城沙滩", exact: true }).click();
  await a.getByRole("button", { name: "预览分享" }).click();
  await expect(a.getByRole("heading", { name: "发布预览" })).toBeVisible();
  const publishing = a.waitForResponse(response => response.url() === api("community/posts") && response.request().method() === "POST");
  await a.getByRole("button", { name: "确认发布" }).click();
  const postId = (await json(await publishing)).id;
  await expect(a).toHaveURL(url(`discover/${postId}`));
  await expect(a.getByRole("heading", { name: title })).toBeVisible();
  const published = await json(await guest.request.get(api(`community/posts/${postId}`)));
  assert.equal(published.stops.length, 2);
  assert.equal(published.stops[0].cost_fen, 8100);
  assert.equal(published.stops[1].cost_fen, null);
  for (const privateValue of [tripA.id, tripA.days[1].id, "演示住宿私密地址", "小禾的演示行程", "私密活动备注"]) {
    assert.equal(JSON.stringify(published).includes(privateValue), false);
  }

  const b = await contextB.newPage();
  await b.goto(url("discover?city=" + encodeURIComponent("厦门")));
  await expect(b.getByRole("link", { name: title })).toBeVisible();
  if (evidence) await b.screenshot({ path: join(evidence, "discover-mobile.png") });
  assert.equal(await b.evaluate(() => document.documentElement.scrollWidth), 390);
  await b.getByRole("link", { name: title }).click();
  await b.getByRole("button", { name: new RegExp("收藏.*" + title) }).click();
  await expect(b.getByRole("button", { name: /取消收藏/ })).toBeVisible();
  await b.reload();
  await expect(b.getByRole("button", { name: /取消收藏/ })).toBeVisible();
  assert.equal((await json(await contextA.request.get(api(`community/posts/${postId}`)))).bookmarked, false);
  assert.equal((await contextB.request.delete(api(`community/posts/${postId}`), { headers: headersB })).status(), 404);
  assert.equal((await contextB.request.post(api(`community/posts/${postId}/import-preview`), {
    headers: headersB, data: source,
  })).status(), 404);

  await b.getByRole("link", { name: "加入我的行程" }).click();
  await b.getByLabel("目标行程").selectOption(tripB.id);
  await b.getByLabel("日期").selectOption(tripB.days[1].id);
  await b.getByRole("checkbox", { name: new RegExp(beach) }).uncheck();
  await b.getByRole("button", { name: "预览安排" }).click();
  await expect(b.getByRole("alert").getByText(/时间重叠/)).toBeVisible();
  await expect(b.getByRole("button", { name: "确认加入" })).toBeDisabled();
  await b.getByLabel("开始时间").fill("16:00");
  await b.getByRole("button", { name: "预览安排" }).click();
  await expect(b.getByText(/当天已知计划花费.*预算/)).toBeVisible();
  await expect(b.getByText("已知计划花费超出当天预算。")).toBeVisible();
  const beforeConfirm = await json(await contextB.request.get(api(`trips/${tripB.id}/days`)));
  const beachActivity = beforeConfirm[1].activities[0];
  await json(await contextB.request.put(api(`activities/${beachActivity.id}`), {
    headers: headersB, data: { version: beachActivity.version, estimated_cost_fen: 600 },
  }));
  await b.getByRole("button", { name: "确认加入" }).click();
  await expect(b.getByRole("alert").getByText(/重新预览/)).toBeVisible();
  const afterStale = await json(await contextB.request.get(api(`trips/${tripB.id}/days`)));
  assert.deepEqual(afterStale[1].activities.map(item => item.name), [beach]);
  await b.getByRole("button", { name: "预览安排" }).click();
  await expect(b.getByText("已知计划花费超出当天预算。")).toBeVisible();
  if (evidence) await b.screenshot({ path: join(evidence, "import-preview-mobile.png") });
  const submitted = b.waitForRequest(request => request.url().endsWith(`/${postId}/imports`));
  await b.getByRole("button", { name: "确认加入" }).click();
  const data = (await submitted).postDataJSON();
  await expect(b.getByRole("heading", { name: "已加入 1 个站点" })).toBeVisible();
  const duplicate = await json(await contextB.request.post(api(`community/posts/${postId}/imports`), { headers: headersB, data }));
  assert.equal(duplicate.count, 1);
  const targetDays = await json(await contextB.request.get(api(`trips/${tripB.id}/days`)));
  assert.equal(targetDays[0].activities.length, 0);
  assert.deepEqual(targetDays[1].activities.map(item => [item.name, item.scheduled_time.slice(0, 5)]), [[beach, "14:00"], [museum, "16:00"]]);
  const budget = await json(await contextB.request.get(api(`trips/${tripB.id}/planning-budget`)));
  assert.equal(budget.days[1].planned_fen, 8700);
  await b.getByRole("link", { name: "查看当天行程" }).click();
  await expect(b).toHaveURL(new RegExp(`/trips/${tripB.id}\\?day=${tripB.days[1].id}$`));
  await expect(b.getByText(museum, { exact: true }).first()).toBeVisible();
  await a.getByRole("button", { name: "撤回分享", exact: true }).click();
  await a.getByRole("button", { name: "确认撤回" }).click();
  await expect(a.getByRole("heading", { name: "发现", exact: true })).toBeVisible();
  assert.equal((await guest.request.get(api(`community/posts/${postId}`))).status(), 404);
  const afterWithdraw = await json(await contextB.request.get(api(`trips/${tripB.id}/days`)));
  assert.deepEqual(afterWithdraw[1].activities.map(item => item.name), [beach, museum]);
  console.log("Community acceptance passed: filters, private data, two-account publish / bookmark / import, time conflict, stale preview, replay and formal budget.");
} finally {
  await browser.close();
}
