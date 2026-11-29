import { useState, type FormEvent } from "react";
import { CommunityError, postJson, readError, reportCategories, type ReportCategory } from "./communityApi";

export function CommunityReportForm({ postId, revision, close, refresh }: {
  postId: string; revision?: number; close: () => void; refresh: () => void;
}) {
  const [category, setCategory] = useState<ReportCategory | "">("");
  const [description, setDescription] = useState("");
  const [reportId, setReportId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !category || !description.trim() || stale) return;
    setBusy(true);
    setError("");
    try {
      const result = await postJson<{ id: string }>(`/posts/${encodeURIComponent(postId)}/reports`, {
        category, description: description.trim(), expected_revision: revision,
      });
      setReportId(result.id);
    } catch (failure) {
      setError(readError(failure));
      setStale(failure instanceof CommunityError && failure.status === 409);
    }
    finally { setBusy(false); }
  }

  return <section className="community-review" aria-label="举报这篇分享">
    <h2>举报这篇分享</h2>
    {reportId ? <>
      <p role="status">举报已受理。处理编号 {reportId}</p>
      <button type="button" className="community-button" onClick={close}>完成</button>
    </> : <form className="community-form community-stack" onSubmit={submit}>
      <label>举报原因<select required value={category} onChange={event => setCategory(event.currentTarget.value as ReportCategory | "")}>
        <option value="">请选择原因</option>
        {Object.entries(reportCategories).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select></label>
      <label>补充说明<textarea rows={3} required maxLength={800} value={description} onChange={event => setDescription(event.currentTarget.value)} /></label>
      {error && <p role="alert">{error}</p>}
      <div className="community-actions">
        <button type="button" className="community-button" disabled={busy} onClick={close}>取消</button>
        {stale ? <button type="button" className="community-button primary" onClick={() => { close(); refresh(); }}>查看最新版本</button>
          : <button className="community-button primary" type="submit" disabled={busy || !category || !description.trim()}>提交举报</button>}
      </div>
    </form>}
  </section>;
}
