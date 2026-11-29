import { useState, type FormEvent } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Avatar } from "../discovery/WorkspaceNavigation";
import { CommunityBack } from "./CommunityPage";
import { CommunityImagesField } from "./CommunityMedia";
import { dateLabel, useCommunityData } from "./communityData";
import {
  CommunityError, decisionLabels, jsonBody, kindLabel, postJson, postStatusLabel, readError, reportCategories, request,
  type CommunityAvatar, type Page, type Post, type ReportCategory,
} from "./communityApi";
import "./communityGovernance.css";

export interface CommunityProfile {
  nickname: string;
  avatar: CommunityAvatar;
  can_publish: boolean;
  restricted_until: string | null;
  restriction_reason: string | null;
  read_only: boolean;
  uploads_enabled: boolean;
}

interface OwnReport {
  id: string;
  post_id: string;
  category: ReportCategory;
  description: string;
  created_at: string;
  status: string;
  resolution: string | null;
}

interface Notice {
  id: string;
  action_id: string | null;
  title: string;
  message: string;
  read_at: string | null;
  created_at: string;
  can_appeal: boolean;
  appeal_status: string | null;
}

const avatarChoices = [0, 1, 2] as const;
const views = [["profile", "社区资料"], ["posts", "我的发布"], ["reports", "我的举报"], ["notifications", "通知与申诉"]] as const;
type CenterView = typeof views[number][0];

export function DataStatus({ loading, error, reload }: { loading: boolean; error?: Error; reload: () => void }) {
  if (loading) return <p role="status">正在读取内容…</p>;
  if (error) return <div className="community-actions"><p role="alert">{readError(error)}</p>
    <button type="button" className="community-button" onClick={reload}>重新加载</button>
  </div>;
  return null;
}

export function PageControls({ offset, next, onChange, pageSize = 24 }: {
  offset: number; next: number | null; onChange: (offset: number) => void; pageSize?: number;
}) {
  if (offset === 0 && next === null) return null;
  return <nav className="community-actions community-pager" aria-label="分页">
    <button type="button" className="community-button" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - pageSize))}>上一页</button>
    <button type="button" className="community-button" disabled={next === null} onClick={() => { if (next !== null) onChange(next); }}>下一页</button>
  </nav>;
}

export function CommunityCenter() {
  const [params, setParams] = useSearchParams();
  const requested = params.get("view");
  const view: CenterView = views.find(([key]) => key === requested)?.[0] ?? "profile";
  return <main className="community community-narrow">
    <CommunityBack />
    <section className="community-panel">
      <div className="community-heading">
        <h1>我的社区</h1>
        <Link className="community-button" to="/discover/share">分享见闻</Link>
      </div>
      <nav className="community-filters" aria-label="社区中心">
        {views.map(([key, label]) => <button type="button" key={key} aria-pressed={view === key} onClick={() => setParams({ view: key })}>{label}</button>)}
      </nav>
      {view === "profile" ? <CommunityProfileView /> : <CommunityCenterList key={view} view={view} />}
    </section>
  </main>;
}

function CommunityProfileView() {
  const profile = useCommunityData<CommunityProfile>(request, "/me");
  return <>
    <DataStatus {...profile} />
    {profile.data && <ProfileForm profile={profile.data} />}
  </>;
}

function ProfileForm({ profile }: { profile: CommunityProfile }) {
  const [nickname, setNickname] = useState(profile.nickname);
  const [avatar, setAvatar] = useState<CommunityAvatar>(profile.avatar);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    setSaved(false);
    try {
      await request("/me/profile", jsonBody("PUT", { nickname: nickname.trim(), avatar }));
      setSaved(true);
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <form className="community-form community-stack" onSubmit={save}>
    {profile.restricted_until && <div className="community-review">
      <strong>发帖受限至 {dateLabel(profile.restricted_until)}</strong>
      {profile.restriction_reason && <p>{profile.restriction_reason}</p>}
    </div>}
    <fieldset disabled={busy}>
      <label>公开昵称<input required maxLength={30} value={nickname} onChange={event => { setSaved(false); setNickname(event.target.value); }} /></label>
      <div>
        <strong>公开头像</strong>
        <div className="community-avatar-picker">{avatarChoices.map(value => <button key={value} type="button"
          className="community-button" aria-label={`头像 ${value + 1}`} aria-pressed={value === avatar}
          onClick={() => { setSaved(false); setAvatar(value); }}><Avatar value={value} /></button>)}</div>
      </div>
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {saved && <p role="status">社区资料已保存。</p>}
    <div><button className="community-button primary" disabled={busy || !nickname.trim()}>保存社区资料</button></div>
  </form>;
}

function CommunityCenterList({ view }: { view: Exclude<CenterView, "profile"> }) {
  const [offset, setOffset] = useState(0);
  const path = `/me/${view}?offset=${offset}`;
  const posts = useCommunityData<Page<Post>>(request, view === "posts" ? path : null);
  const reports = useCommunityData<Page<OwnReport>>(request, view === "reports" ? path : null);
  const notices = useCommunityData<Page<Notice>>(request, view === "notifications" ? path : null);
  const current = view === "posts" ? posts : view === "reports" ? reports : notices;

  return <>
    <DataStatus {...current} />
    {current.data && !current.data.items.length && <p>这里还没有记录。</p>}
    <ul className="community-records">
      {posts.data?.items.map(post => <OwnPost key={post.id} post={post} refresh={posts.reload} />)}
      {reports.data?.items.map(report => <li key={report.id}>
        <div className="community-record-heading">
          <strong>{reportCategories[report.category] ?? report.category}</strong>
          <span className="community-status">{decisionLabels[report.status] ?? report.status}</span>
        </div>
        <small>处理编号 {report.id} · {dateLabel(report.created_at)}</small>
        {report.description && <p>{report.description}</p>}
        {report.resolution && <p>结果 {decisionLabels[report.resolution] ?? report.resolution}</p>}
      </li>)}
      {notices.data?.items.map(notice => <Notification key={notice.id} notice={notice} refresh={notices.reload} />)}
    </ul>
    {current.data && <PageControls offset={offset} next={current.data.next_offset} onChange={setOffset} />}
  </>;
}

function OwnPost({ post, refresh }: { post: Post; refresh: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = post.status ?? "published";

  async function withdraw() {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      await request(`/posts/${encodeURIComponent(post.id)}`, { method: "DELETE" });
      refresh();
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <li>
    <div className="community-record-heading">
      <strong>{post.title}</strong><span className="community-status" data-status={status}>{postStatusLabel[status]}</span>
    </div>
    <small>{post.city} · {kindLabel[post.kind]}{post.revision !== undefined && ` · 版本 ${post.revision}`}</small>
    <div className="community-actions">
      {status === "published" && <>
        <Link to={`/discover/${post.id}`}>查看分享</Link>
        <Link className="community-button" to={`/discover/${post.id}/edit`}>编辑分享</Link>
      </>}
      {status === "hidden" && <Link to="/discover/me?view=notifications">查看处理通知</Link>}
      {status !== "withdrawn" && post.can_withdraw && !confirming
        && <button type="button" className="community-button" onClick={() => setConfirming(true)}>撤回分享</button>}
    </div>
    {confirming && <div className="community-review">
      <p>撤回后，分享和图片将停止公开显示。</p>
      <div className="community-actions">
        <button type="button" className="community-button" onClick={() => setConfirming(false)} disabled={busy}>取消</button>
        <button type="button" className="community-button primary" disabled={busy} onClick={() => void withdraw()}>确认撤回</button>
      </div>
    </div>}
    {error && <p role="alert">{error}</p>}
  </li>;
}

function Notification({ notice, refresh }: { notice: Notice; refresh: () => void }) {
  const [appealing, setAppealing] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function act(action: "read" | "appeal") {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      if (action === "read") await postJson(`/notifications/${encodeURIComponent(notice.id)}/read`, {});
      else if (notice.action_id && reason.trim()) {
        await postJson(`/actions/${encodeURIComponent(notice.action_id)}/appeals`, { reason: reason.trim() });
        setAppealing(false);
      }
      refresh();
    } catch (failure) { setError(readError(failure)); }
    finally { setBusy(false); }
  }

  return <li>
    <div className="community-record-heading"><strong>{notice.title}</strong>
      <span className="community-status">{notice.read_at ? "已读" : "未读"}</span></div>
    <small>{dateLabel(notice.created_at)}</small>
    <p>{notice.message}</p>
    {notice.appeal_status && <p>申诉状态 {decisionLabels[notice.appeal_status] ?? notice.appeal_status}</p>}
    <div className="community-actions">
      {!notice.read_at && <button type="button" className="community-button" disabled={busy} onClick={() => void act("read")}>标为已读</button>}
      {notice.action_id && notice.can_appeal && !appealing && <button type="button" className="community-button" onClick={() => setAppealing(true)}>提交申诉</button>}
    </div>
    {appealing && <form className="community-form community-stack" onSubmit={event => { event.preventDefault(); void act("appeal"); }}>
      <label>申诉理由<textarea rows={3} required maxLength={800} disabled={busy} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <div className="community-actions">
        <button className="community-button primary" disabled={busy || !reason.trim()}>确认申诉</button>
        <button type="button" className="community-button" disabled={busy} onClick={() => setAppealing(false)}>取消</button>
      </div>
    </form>}
    {error && <p role="alert">{error}</p>}
  </li>;
}

export function CommunityEditPage() {
  const { postId = "" } = useParams();
  const path = `/posts/${encodeURIComponent(postId)}`;
  const post = useCommunityData<Post>(request, path);
  const profile = useCommunityData<CommunityProfile>(request, "/me");
  return <main className="community community-narrow">
    <CommunityBack to="/discover/me?view=posts">返回我的发布</CommunityBack>
    <section className="community-panel">
      <h1>编辑分享</h1>
      <DataStatus {...post} />
      <DataStatus {...profile} />
      {post.data && profile.data && (post.data.can_withdraw && post.data.version !== undefined && profile.data.can_publish
        ? <EditForm post={post.data} profile={profile.data} path={path} />
        : <p role="status">当前无法编辑这篇分享。</p>)}
    </section>
  </main>;
}

function EditForm({ post, path, profile }: { post: Post; path: string; profile: CommunityProfile }) {
  const [title, setTitle] = useState(post.title);
  const [body, setBody] = useState(post.body);
  const [ids, setIds] = useState(post.media_ids ?? []);
  const [version, setVersion] = useState(post.version);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [changed, setChanged] = useState(false);

  async function publish(event: FormEvent) {
    event.preventDefault();
    if (saving || uploading || !changed || version === undefined) return;
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      const replacement = await request<Post>(path, jsonBody("PUT", {
        title: title.trim(), body: body.trim(), expected_version: version, media_ids: ids,
      }));
      setVersion(replacement.version);
      setChanged(false);
      setSaved(true);
    } catch (failure) {
      setError(failure instanceof CommunityError && failure.status === 409
        ? "分享状态已变化。请复制本次修改，返回「我的发布」核对后再试。" : readError(failure));
    } finally { setSaving(false); }
  }

  function changedNow() { setChanged(true); setSaved(false); }

  return <form className="community-form community-stack" onSubmit={publish}>
    <fieldset disabled={saving}>
      <label>标题<input required maxLength={80} value={title} onChange={event => { setTitle(event.target.value); changedNow(); }} /></label>
      <label>分享内容<textarea required rows={7} maxLength={2400} value={body} onChange={event => { setBody(event.target.value); changedNow(); }} /></label>
      {(profile.uploads_enabled || ids.length > 0) && <CommunityImagesField ids={ids} setIds={next => { setIds(next); changedNow(); }}
        canUpload={profile.uploads_enabled} onBusy={setUploading} />}
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {saved && <p role="status">修改已发布。</p>}
    <div className="community-actions">
      <button type="submit" className="community-button primary" disabled={saving || uploading || !changed || !title.trim() || !body.trim()}>发布修改</button>
      {saved && <Link to={`/discover/${post.id}`}>查看更新后的分享</Link>}
    </div>
  </form>;
}
