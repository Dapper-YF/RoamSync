import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { accountRequest } from "../auth/api";
import { useAccount } from "../auth/AccountProvider";
import { CommunityBack } from "./CommunityPage";
import { CommunityImageGallery } from "./CommunityMedia";
import { DataStatus, PageControls } from "./CommunityCenter";
import { dateLabel, useCommunityData } from "./communityData";
import {
  adminRequest, communityRequest, CommunityError, decisionLabels, jsonBody, kindLabel, postStatusLabel, readError, reportCategories,
  type Page, type Post, type ReportCategory, type StaffRole,
} from "./communityApi";
import "./communityGovernance.css";

type AdminPost = Post & { owner_id: string | null; version: number };
interface ModerationCase {
  id: string; post_id: string; title: string; status: string; version: number;
  resolution: string | null; created_at: string; report_count: number; priority?: boolean;
}
interface CaseDetails extends ModerationCase {
  reports: {
    id: string; category: ReportCategory; description: string; revision: number; created_at: string;
    snapshot: Pick<Post, "title" | "body" | "author" | "city" | "kind" | "stops" | "cover" | "media_ids"> | null;
  }[];
  post: AdminPost | null;
}
interface Appeal {
  id: string; action_id: string; owner_id: string; reason: string; status: string;
  version: number; resolution: string | null; created_at: string; action: string; target_id: string;
  original_reason?: string; target_title?: string;
}
interface CommunityUser {
  id: string; nickname: string; avatar: number; restricted_until: string | null; restriction_reason: string | null;
}
interface AuditEvent {
  id: string; actor_id: string; target_id: string; subject_id: string | null; action: string;
  reason: string; before: unknown; after: unknown; created_at: string;
}
interface StaffGrant { account_id: string; role: StaffRole; granted_at: string; totp_enrolled: boolean }
interface StaffAudit { id: string; actor_id: string; account_id: string; action: string; role: StaffRole; reason: string; occurred_at: string }
interface Stats {
  posts: number; open_cases: number; hidden_posts: number; open_appeals: number; imports: number;
  oldest_open_at: string | null; median_resolution_minutes: number | null;
}
interface Settings { read_only: boolean; uploads_enabled: boolean }

const roleLabels: Record<StaffRole, string> = { community_moderator: "社区管理员", system_admin: "系统管理员" };
const views = [
  ["stats", "运营概览"], ["posts", "内容"], ["cases", "举报案件"], ["appeals", "申诉"],
  ["users", "用户"], ["roles", "角色"], ["audit", "操作日志"], ["settings", "社区设置"],
] as const;
type AdminView = typeof views[number][0];
type ListView = Exclude<AdminView, "stats" | "roles" | "settings" | "audit">;
const systemViews: AdminView[] = ["roles", "audit", "settings"];
const openStatus = (status: string) => ["pending", "open"].includes(status);
const statusLabel = (status: string) => decisionLabels[status] ?? status;

export default function CommunityAdminPage() {
  const account = useAccount();
  const roles = account?.state?.staff_roles ?? [];
  return <main className="community community-admin">
    <CommunityBack />
    <div className="community-heading"><h1>社区管理后台</h1></div>
    {!roles.length ? <p role="alert">当前账号没有社区管理权限。</p>
      : !account?.state?.staff_verified ? <StaffVerification onVerified={() => account?.reload()} />
      : <StaffConsole roles={roles} refreshIdentity={() => account.reload()} />}
  </main>;
}

function StaffVerification({ onVerified }: { onVerified: () => void }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function verify(event: FormEvent) {
    event.preventDefault();
    if (busy || !/^\d{6}$/.test(code)) return;
    setBusy(true);
    setError("");
    try {
      await accountRequest("staff/verify", { code });
      setCode("");
      onVerified();
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <form className="community-panel community-form community-stack community-staff-verify" onSubmit={verify}>
    <h2>管理员二次验证</h2>
    <label>动态验证码<input type="text" inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code"
      maxLength={6} required value={code} disabled={busy} onChange={event => setCode(event.target.value.replace(/\D/g, ""))} /></label>
    {error && <p role="alert">{error}</p>}
    <div><button className="community-button primary" disabled={busy || code.length !== 6}>验证并进入后台</button></div>
  </form>;
}

function StaffConsole({ roles, refreshIdentity }: { roles: StaffRole[]; refreshIdentity: () => void }) {
  const [params, setParams] = useSearchParams();
  const system = roles.includes("system_admin");
  const moderator = roles.includes("community_moderator");
  const selectable = views.filter(([key]) => systemViews.includes(key) ? system : key === "stats" || key === "users" || moderator);
  const view = selectable.find(([key]) => key === params.get("view"))?.[0] ?? "stats";
  const activeCase = view === "cases" ? params.get("case") : null;
  const scope = useRef(refreshIdentity);
  scope.current = refreshIdentity;
  useEffect(() => {
    const check = (event: Event) => {
      if ((event as CustomEvent).detail?.status === 403) scope.current();
    };
    window.addEventListener("roamsync:community-auth-denied", check);
    return () => window.removeEventListener("roamsync:community-auth-denied", check);
  }, []);

  function selectView(next: AdminView) { setParams({ view: next }); }

  return <>
    <nav className="community-filters" aria-label="社区后台">
      {selectable.map(([key, label]) => <button type="button" key={key} aria-pressed={key === view} onClick={() => selectView(key)}>{label}</button>)}
    </nav>
    <section className="community-panel community-admin-panel">
      {view === "stats" && <Overview />}
      {view === "settings" && <CommunitySettings />}
      {view === "roles" && <Roles />}
      {view === "audit" && <Audit />}
      {view === "cases" && activeCase && <CaseReview key={activeCase} id={activeCase} back={() => selectView("cases")} />}
      {["posts", "users", "appeals"].includes(view) || view === "cases" && !activeCase
        ? <AdminList key={view} view={view as ListView} canModerate={moderator}
          openCase={id => setParams({ view: "cases", case: id })} /> : null}
    </section>
  </>;
}

async function staffRequest<T>(path: string, init?: RequestInit): Promise<T> {
  try { return await adminRequest<T>(path, init); }
  catch (failure) {
    notifyDenied(failure);
    throw failure;
  }
}

async function grantRequest<T>(path: string, init?: RequestInit): Promise<T> {
  try { return await communityRequest<T>(`/api/v1/auth/staff${path}`, init); }
  catch (failure) {
    notifyDenied(failure);
    throw failure;
  }
}

function notifyDenied(failure: unknown) {
  if (failure instanceof CommunityError && failure.status === 403)
    window.dispatchEvent(new CustomEvent("roamsync:community-auth-denied", { detail: { status: 403 } }));
}

function Overview() {
  const result = useCommunityData<Stats>(staffRequest, "/stats");
  const { data } = result;
  const metrics = data ? [
    ["帖子总数", data.posts], ["待处理举报", data.open_cases], ["已下架", data.hidden_posts],
    ["待复核申诉", data.open_appeals], ["路线导入", data.imports],
  ] as const : [];
  return <>
    <h2>运营概览</h2>
    <DataStatus {...result} />
    {data && <>
      <dl className="community-metrics">{metrics.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      <p>最早待处理举报 {dateLabel(data.oldest_open_at)}</p>
      <p>处理用时中位数 {data.median_resolution_minutes == null ? "—" : `${data.median_resolution_minutes} 分钟`}</p>
    </>}
  </>;
}

function CommunitySettings() {
  const result = useCommunityData<Settings>(staffRequest, "/settings");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const data = result.data;

  async function change() {
    if (busy || !data) return;
    setBusy(true);
    setError("");
    try {
      await staffRequest<Settings>("/settings", jsonBody("PUT", { read_only: !data.read_only }));
      result.reload();
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <>
    <h2>社区设置</h2>
    <DataStatus {...result} />
    {data && <>
      <p>发帖、编辑和上传 {data.read_only ? "已暂停" : "可使用"}</p>
      <p>图片上传开关 {data.uploads_enabled ? "已开启" : "已关闭"}</p>
      <button type="button" className="community-button primary" disabled={busy} onClick={() => void change()}>
        {data.read_only ? "恢复社区写入" : "切换为只读"}
      </button>
      {data.read_only && <p role="status">用户仍可提交举报，管理员仍可处理案件。</p>}
    </>}
    {error && <p role="alert">{error}</p>}
  </>;
}

const listStatuses = {
  posts: [["published", "已发布"], ["hidden", "已下架"], ["withdrawn", "已撤回"]],
  cases: [["open", "待处理"], ["resolved", "已处理"]],
  appeals: [["open", "待处理"], ["uphold", "维持原决定"], ["reverse", "采纳申诉"]],
  users: [],
} as const;

function AdminList({ view, canModerate, openCase }: {
  view: ListView; canModerate: boolean; openCase: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const filter = new URLSearchParams({ offset: String(offset), ...(search ? { q: search } : {}), ...(status ? { status } : {}) });
  const path = `/${view}?${filter}`;
  const posts = useCommunityData<Page<AdminPost>>(staffRequest, view === "posts" ? path : null);
  const cases = useCommunityData<Page<ModerationCase>>(staffRequest, view === "cases" ? path : null);
  const appeals = useCommunityData<Page<Appeal>>(staffRequest, view === "appeals" ? path : null);
  const users = useCommunityData<Page<CommunityUser>>(staffRequest, view === "users" ? path : null);
  const active = view === "posts" ? posts : view === "cases" ? cases : view === "appeals" ? appeals : users;

  return <>
    <h2>{views.find(([key]) => key === view)?.[1]}</h2>
    <form className="community-actions community-admin-filters" onSubmit={event => {
      event.preventDefault();
      setSearch(query.trim());
      setOffset(0);
    }}>
      {view !== "appeals" && <>
        <label>搜索<input type="search" value={query} maxLength={80} onChange={event => setQuery(event.target.value)} /></label>
        <button type="submit" className="community-button">查询</button>
      </>}
      {listStatuses[view].length > 0 && <label>状态<select value={status} onChange={event => {
        setStatus(event.target.value); setOffset(0);
      }}>
        <option value="">全部状态</option>
        {listStatuses[view].map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select></label>}
    </form>
    <DataStatus {...active} />
    {active.data && !active.data.items.length && <p>没有符合条件的记录。</p>}
    <ul className="community-records">
      {posts.data?.items.map(post => <li key={post.id}><PostReview post={post} reload={posts.reload} /></li>)}
      {cases.data?.items.map(item => <li key={item.id}>
        <div className="community-record-heading"><strong>{item.title}</strong><span className="community-status">{statusLabel(item.status)}</span></div>
        <p>{item.report_count} 条举报 · {dateLabel(item.created_at)}{item.priority && " · 优先处理"}</p>
        <button type="button" className="community-button" onClick={() => openCase(item.id)}>查看案件</button>
      </li>)}
      {appeals.data?.items.map(item => <li key={item.id}><AppealReview appeal={item} reload={appeals.reload} /></li>)}
      {users.data?.items.map(user => <li key={user.id}><Restriction user={user} canModerate={canModerate} reload={users.reload} /></li>)}
    </ul>
    {active.data && <PageControls offset={offset} next={active.data.next_offset} onChange={setOffset} />}
  </>;
}

function PostReview({ post, reload }: { post: AdminPost; reload: () => void }) {
  const [expanded, setExpanded] = useState(false);
  const status = post.status ?? "published";
  const action = status === "published" ? "hide" : "restore";
  return <>
    <div className="community-record-heading"><strong>{post.title}</strong><span className="community-status" data-status={status}>{postStatusLabel[status]}</span></div>
    <p>{post.author} · {post.city} · {kindLabel[post.kind]} · 版本 {post.revision ?? 1}</p>
    <button type="button" className="community-button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      {expanded ? "收起内容" : "查看内容"}
    </button>
    {expanded && <>
      <p className="community-body">{post.body}</p>
      <CommunityImageGallery ids={post.media_ids ?? []} staff />
      {status !== "withdrawn" && <DecisionForm key={post.version}
        choices={[[action, action === "hide" ? "下架帖子" : "恢复帖子"]]}
        path={`/posts/${post.id}/decision`} version={post.version} done={reload} />}
    </>}
  </>;
}

function CaseReview({ id, back }: { id: string; back: () => void }) {
  const result = useCommunityData<CaseDetails>(staffRequest, `/cases/${encodeURIComponent(id)}`);
  const item = result.data;
  return <>
    <button type="button" className="community-button" onClick={back}>返回举报案件</button>
    <h2>举报案件</h2>
    <DataStatus {...result} />
    {item && <>
      <h3>{item.title}</h3>
      <p>{item.report_count} 条举报 · {statusLabel(item.status)} · {dateLabel(item.created_at)}</p>
      {item.resolution && <p>处理结果 {statusLabel(item.resolution)}</p>}
      {item.post && <details className="community-review">
        <summary>查看当前分享</summary>
        <p>当前版本 {item.post.revision ?? 1} · {postStatusLabel[item.post.status ?? "published"]}</p>
        <p className="community-body">{item.post.body}</p>
        <CommunityImageGallery ids={item.post.media_ids ?? []} staff />
      </details>}
      <ul className="community-records">{item.reports.map(report => <li key={report.id}>
        <div className="community-record-heading"><strong>{reportCategories[report.category] ?? report.category}</strong>
          <span className="community-status">举报时的帖子版本 {report.revision}</span>
        </div>
        <small>{dateLabel(report.created_at)}</small>
        {report.description && <p>{report.description}</p>}
        {report.snapshot ? <details className="community-review"><summary>查看当时的分享</summary>
          <h3>{report.snapshot.title}</h3>
          <p>{report.snapshot.author} · {report.snapshot.city}</p>
          <p className="community-body">{report.snapshot.body}</p>
          {!!report.snapshot.stops.length && <ol>{report.snapshot.stops.map((stop, index) => <li key={index}>{stop.name}</li>)}</ol>}
          <CommunityImageGallery ids={report.snapshot.media_ids ?? []} staff />
        </details> : <p>该内容版本已按保留期限清理。</p>}
      </li>)}</ul>
      {openStatus(item.status) && <DecisionForm key={item.version}
        choices={item.post?.status === "published" ? [["dismiss", "结案"], ["hide", "下架帖子"]] : [["dismiss", "结案"]]}
        path={`/cases/${encodeURIComponent(id)}/decision`} version={item.version} done={result.reload} />}
    </>}
  </>;
}

function AppealReview({ appeal, reload }: { appeal: Appeal; reload: () => void }) {
  return <>
    <div className="community-record-heading"><strong>申诉 {appeal.id}</strong><span className="community-status">{statusLabel(appeal.status)}</span></div>
    <small>{dateLabel(appeal.created_at)} · 原处理 {statusLabel(appeal.action)}</small>
    {appeal.target_title && <p>{appeal.target_title}</p>}
    {appeal.original_reason && <p>原处理原因 {appeal.original_reason}</p>}
    <p>{appeal.reason}</p>
    {appeal.resolution && <p>复核结果 {statusLabel(appeal.resolution)}</p>}
    {openStatus(appeal.status) && <DecisionForm key={appeal.version}
      choices={[["uphold", "维持原决定"], ["reverse", "采纳申诉"]]}
      path={`/appeals/${appeal.id}/decision`} version={appeal.version} done={reload} />}
  </>;
}

function DecisionForm({ choices, path, version, done }: {
  choices: readonly (readonly [string, string])[]; path: string; version: number; done: () => void;
}) {
  const [action, setAction] = useState(choices[0][0]);
  return <ReasonForm label={choices.find(([key]) => key === action)?.[1] ?? "提交处理"} done={done}
    submit={reason => staffRequest(path, jsonBody("POST", { action, reason, expected_version: version }))}>
    {choices.length > 1 && <label>处理决定<select value={action} onChange={event => setAction(event.target.value)}>
      {choices.map(([key, label]) => <option value={key} key={key}>{label}</option>)}
    </select></label>}
  </ReasonForm>;
}

function Restriction({ user, canModerate, reload }: { user: CommunityUser; canModerate: boolean; reload: () => void }) {
  const [days, setDays] = useState(user.restricted_until ? 0 : 1);
  const [editing, setEditing] = useState(false);
  return <>
    <div className="community-record-heading"><strong>{user.nickname || "未设置昵称"}</strong>
      <span className="community-status">{user.restricted_until && new Date(user.restricted_until) > new Date() ? "发帖受限" : "可发帖"}</span></div>
    <small>社区用户 {user.id}</small>
    {user.restricted_until && <p>结束时间 {dateLabel(user.restricted_until)}{user.restriction_reason && ` · ${user.restriction_reason}`}</p>}
    {canModerate && <button type="button" className="community-button" aria-expanded={editing} onClick={() => setEditing(!editing)}>
      {editing ? "关闭限制表单" : "管理发帖权限"}
    </button>}
    {editing && <ReasonForm label={days ? "限制发帖" : "解除限制"} done={() => { setEditing(false); reload(); }}
      submit={reason => staffRequest(`/users/${user.id}/restriction`, jsonBody("PUT", { days, reason }))}>
      <label>限制时间<select value={days} onChange={event => setDays(Number(event.target.value))}>
        <option value={0}>解除限制</option><option value={1}>1 天</option><option value={7}>7 天</option><option value={30}>30 天</option>
      </select></label>
    </ReasonForm>}
  </>;
}

function ReasonForm({ label, children, submit, done }: {
  label: string; children?: ReactNode; submit: (reason: string) => Promise<unknown>; done: () => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function send(event: FormEvent) {
    event.preventDefault();
    if (busy || !reason.trim()) return;
    setBusy(true);
    setError("");
    try { await submit(reason.trim()); done(); }
    catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <form className="community-form community-stack community-review" onSubmit={send}>
    <fieldset disabled={busy}>
      {children}
      <label>处理原因<textarea rows={2} required maxLength={500} value={reason} onChange={event => setReason(event.target.value)} /></label>
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {error && <button type="button" className="community-button" onClick={done}>重新读取记录</button>}
    <div><button type="submit" className="community-button primary" disabled={busy || !reason.trim()}>{label}</button></div>
  </form>;
}

function Roles() {
  const list = useCommunityData<{ items: StaffGrant[] }>(grantRequest, "/roles");
  const [accountId, setAccountId] = useState("");
  const [role, setRole] = useState<StaffRole>("community_moderator");
  const [enabled, setEnabled] = useState(true);
  const uuidValid = /^[\da-f]{8}-[\da-f]{4}-[\da-f]{4}-[\da-f]{4}-[\da-f]{12}$/i.test(accountId.trim());
  return <>
    <h2>角色授权</h2>
    <DataStatus {...list} />
    <ul className="community-records">{list.data?.items.map(item => <li key={item.account_id + item.role}>
      <div className="community-record-heading"><strong>{roleLabels[item.role]}</strong>
        <span className="community-status">{item.totp_enrolled ? "已设置二次验证" : "待设置二次验证"}</span></div>
      <p>{item.account_id} · {dateLabel(item.granted_at)}</p>
      <button type="button" className="community-button" onClick={() => { setAccountId(item.account_id); setRole(item.role); setEnabled(false); }}>准备撤销授权</button>
    </li>)}</ul>
    <ReasonForm label={enabled ? "确认授予权限" : "确认撤销权限"} done={list.reload} submit={reason => {
      if (!uuidValid) return Promise.reject(new Error("请填写有效的账号编号。"));
      return grantRequest("/roles", jsonBody("PUT", { account_id: accountId.trim(), role, enabled, reason }));
    }}>
      <label>账号编号<input required value={accountId} maxLength={36} onChange={event => setAccountId(event.target.value)} /></label>
      <label>角色<select value={role} onChange={event => setRole(event.target.value as StaffRole)}>
        {Object.entries(roleLabels).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select></label>
      <label>操作<select value={String(enabled)} onChange={event => setEnabled(event.target.value === "true")}>
        <option value="true">授予角色</option><option value="false">撤销角色</option>
      </select></label>
    </ReasonForm>
  </>;
}

function Audit() {
  const [offset, setOffset] = useState(0);
  const [roleOffset, setRoleOffset] = useState(0);
  const [recordType, setRecordType] = useState<"actions" | "roles">("actions");
  const [query, setQuery] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [search, setSearch] = useState({ q: "", from: "", to: "" });
  const filter = new URLSearchParams({
    offset: String(offset),
    ...(search.q ? { q: search.q } : {}),
    ...(search.from ? { from_date: search.from } : {}),
    ...(search.to ? { to_date: search.to } : {}),
  });
  const invalidDates = !!dateFrom && !!dateTo && dateFrom > dateTo;
  const result = useCommunityData<Page<AuditEvent>>(staffRequest, recordType === "actions" ? `/audit?${filter}` : null);
  const grants = useCommunityData<{ items: StaffAudit[]; next_offset?: number | null }>(
    grantRequest, recordType === "roles" ? `/audit?offset=${roleOffset}&limit=20` : null,
  );
  return <>
    <h2>操作日志</h2>
    <div className="community-filters">
      <button type="button" aria-pressed={recordType === "actions"} onClick={() => setRecordType("actions")}>内容与用户操作</button>
      <button type="button" aria-pressed={recordType === "roles"} onClick={() => setRecordType("roles")}>授权记录</button>
    </div>
    {recordType === "actions" && <form className="community-actions community-admin-filters" onSubmit={event => {
      event.preventDefault();
      if (invalidDates) return;
      setSearch({ q: query.trim(), from: dateFrom, to: dateTo });
      setOffset(0);
    }}>
      <label>动作或操作人编号<input type="search" maxLength={80} value={query} onChange={event => setQuery(event.target.value)} /></label>
      <label>起始日期<input type="date" value={dateFrom} onChange={event => setDateFrom(event.target.value)} /></label>
      <label>结束日期<input type="date" value={dateTo} onChange={event => setDateTo(event.target.value)} /></label>
      <button type="submit" className="community-button" disabled={invalidDates}>查询</button>
      {invalidDates && <p role="alert">结束日期须等于或晚于起始日期。</p>}
    </form>}
    <DataStatus {...(recordType === "actions" ? result : grants)} />
    <ul className="community-records">{result.data?.items.map(item => <li key={item.id}>
      <div className="community-record-heading"><strong>{statusLabel(item.action)}</strong><small>{dateLabel(item.created_at)}</small></div>
      <p>操作人 {item.actor_id || "系统"} · 目标 {item.target_id}</p>
      <p>{item.reason}</p>
      <details><summary>查看状态变化</summary><pre>{JSON.stringify({ before: item.before, after: item.after }, null, 2)}</pre></details>
    </li>)}
    {grants.data?.items.map(item => <li key={item.id}>
      <div className="community-record-heading"><strong>{item.action === "grant" ? "授予" : item.action === "revoke" ? "撤销" : item.action}{roleLabels[item.role]}</strong>
        <small>{dateLabel(item.occurred_at)}</small></div>
      <p>操作人 {item.actor_id || "系统"} · 账号 {item.account_id}</p><p>{item.reason}</p>
    </li>)}</ul>
    {result.data && <PageControls offset={offset} next={result.data.next_offset} onChange={setOffset} />}
    {grants.data && <PageControls offset={roleOffset} next={grants.data.next_offset ?? (grants.data.items.length === 20 ? roleOffset + 20 : null)} pageSize={20} onChange={setRoleOffset} />}
  </>;
}
