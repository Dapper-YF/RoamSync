import { ArrowLeft, ChevronDown, Map, MessageCircle, Plus, Search, X } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar, useActiveAvatar } from "../discovery/WorkspaceNavigation";
import mark from "../discovery/assets/mark.webp";
import { useAccount } from "../auth/AccountProvider";

const fields = ["目的地", "时间", "同行人", "预算"] as const;
type TravelField = typeof fields[number];

export function AssistantTopbar({ title, draft, setDraft, busy, canUseHistory, historyOpen, onHistory, onNew,
  mapOpen, mapId, onMap, returnTo }: {
  title?: string;
  draft: string;
  setDraft: (text: string) => void;
  busy: boolean;
  canUseHistory: boolean;
  historyOpen: boolean;
  onHistory: () => void;
  onNew: () => void;
  mapOpen: boolean;
  mapId: string;
  onMap: () => void;
  returnTo?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const avatar = useActiveAvatar();
  const account = useAccount();
  const [field, setField] = useState<TravelField>("目的地");
  const [value, setValue] = useState("");
  const fromDraft = (name: TravelField) => draft.split("\n").find(line => line.startsWith(name + "："))?.slice(name.length + 1) ?? "";
  function openField(name: TravelField) {
    setField(name);
    setValue(fromDraft(name));
    dialog.current?.showModal();
  }
  function applyField() {
    const parts = draft.split("\n").filter(line => !line.startsWith(field + "："));
    if (value.trim()) parts.push(field + "：" + value.trim());
    setDraft(parts.join("\n").trim());
    dialog.current?.close();
  }
  return <header className="v6-chat-topbar">
    <div className="v6-chat-topbar-leading">
      <Link className="v6-chat-brand" to="/"><img src={mark} alt="" />RoamSync</Link>
      {canUseHistory && <>
        <button className="v6-chat-history-trigger" type="button" disabled={busy} aria-expanded={historyOpen} aria-label="历史对话" onClick={onHistory}>
          <MessageCircle size={15} aria-hidden="true" /><span>{title || "新对话"}</span><ChevronDown size={13} aria-hidden="true" />
        </button>
        <button className="v6-chat-icon" type="button" disabled={busy} aria-label="新对话" title="新对话" onClick={onNew}>
          <Plus size={17} />
        </button>
      </>}
    </div>
    <div className="v6-chat-trip-fields" role="group" aria-label="出行信息">
      {fields.map(name => {
        const current = fromDraft(name);
        return <button type="button" className={current ? "is-set" : undefined} key={name} title={current || name} aria-label={current ? `${name}：${current}` : name} disabled={busy} onClick={() => openField(name)}>
          {current || name}
        </button>;
      })}
    </div>
    <div className="v6-chat-topbar-actions">
      <button type="button" className="v6-chat-dock-toggle" aria-controls={mapId} aria-expanded={mapOpen} aria-label={mapOpen ? "收起地图" : "展开地图"} onClick={onMap}><Map size={17} /><span>地图</span></button>
      <Link className="v6-chat-icon v6-chat-search" to="/explore/search" aria-label="搜索目的地" title="搜索目的地"><Search size={17} /></Link>
      {returnTo && <Link className="assistant-page-return" to={returnTo} aria-label="返回浏览"><ArrowLeft size={15} aria-hidden="true" /><span>返回浏览</span></Link>}
      <Link className="v6-chat-avatar" to={account ? "/account" : "/preferences#avatar-settings"} aria-label={account ? "账号与安全" : "我的头像"}><Avatar value={avatar} /></Link>
    </div>
    <dialog ref={dialog} className="v6-chat-field-dialog" aria-labelledby="v6-chat-field-heading">
      <form onSubmit={event => { event.preventDefault(); applyField(); }}>
        <div className="v6-chat-dock-heading">
          <h2 id="v6-chat-field-heading">{field}</h2>
          <button type="button" aria-label="取消编辑" onClick={() => dialog.current?.close()}><X size={18} /></button>
        </div>
        <label htmlFor="v6-chat-field">输入{field}</label>
        <input id="v6-chat-field" autoFocus maxLength={120} value={value} onChange={event => setValue(event.target.value)} />
        <p>填写的出行信息会放进消息，发送后助手才会读取。</p>
        <button type="submit" className="v6-chat-field-submit">更新消息</button>
      </form>
    </dialog>
  </header>;
}
