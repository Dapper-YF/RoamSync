import { appStorage } from "../auth/runtime";
import { Briefcase, Compass, Heart, House, Search, SlidersHorizontal, Sparkles, Users } from "lucide-react";
import { createContext, useContext, useState, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import mark from "./assets/mark.webp";
import { useAccount } from "../auth/AccountProvider";

const destinations = [
  { to: "/", label: "AI 聊天", mobile: "聊天", icon: House, matches: /^\/(assistant)?$/ },
  { to: "/explore", label: "探索", mobile: "探索", icon: Compass, matches: /^\/(explore|nearby|places)(\/|$)/ },
  { to: "/discover", label: "发现", mobile: "发现", icon: Users, matches: /^\/discover(\/|$)/ },
  { to: "/trips", label: "我的行程", mobile: "行程", icon: Briefcase, matches: /^\/(trips|drafts|arrangements)(\/|$)/ },
  { to: "/favorites", label: "收藏", mobile: "收藏", icon: Heart, matches: /^\/favorites/ },
  { to: "/preferences", label: "偏好设置", mobile: "我的", icon: SlidersHorizontal, matches: /^\/preferences/ },
] as const;

const avatarChoices = ["晴山", "晚霞", "青林"] as const;
const avatarKey = "roamsync.workspace.avatar.v1";
type AvatarIndex = 0 | 1 | 2;

export function useWorkspaceAvatar() {
  const [value, setValue] = useState<AvatarIndex>(() => {
    try {
      const saved = Number(appStorage("local").getItem(avatarKey));
      return saved === 1 || saved === 2 ? saved : 0;
    } catch {
      return 0;
    }
  });
  function change(index: AvatarIndex) {
    setValue(index);
    try {
      appStorage("local").setItem(avatarKey, String(index));
    } catch {
      // The choice remains available in the current session.
    }
  }
  return { value, change };
}

const ActiveAvatar = createContext<AvatarIndex>(0);
export function WorkspaceAvatar({ value, children }: { value: AvatarIndex; children: ReactNode }) {
  return <ActiveAvatar.Provider value={value}>{children}</ActiveAvatar.Provider>;
}

export function useActiveAvatar() {
  return useContext(ActiveAvatar);
}

export function Avatar({ value }: { value: AvatarIndex }) {
  return <span className="v6-avatar" data-tone={value} aria-hidden="true" />;
}

export function WorkspaceNavigation({ avatar }: { avatar: AvatarIndex }) {
  const account = useAccount();
  const location = useLocation();
  const { pathname } = location;
  const exploreState = /^\/(?:explore|nearby)(?:\/|$)/.test(pathname)
    ? { preferencesReturnTo: pathname + location.search, preferencesReturnState: location.state }
    : undefined;
  return (
    <aside className="v6-sidebar">
      <Link className="v6-brand" to="/"><img src={mark} width="31" height="31" alt="" />RoamSync</Link>
      <nav className="v6-navigation" aria-label="主导航">
        {destinations.map(({ to, label, mobile, icon: Icon, matches }) => {
          const active = matches.test(pathname);
          return (
            <Link key={to} to={to} state={to === "/preferences" ? exploreState : undefined} className="v6-nav-link" aria-current={active ? "page" : undefined} aria-label={label}>
              <Icon size={18} aria-hidden="true" />
              <span className="v6-nav-desktop">{label}</span>
              <span className="v6-nav-mobile">{mobile}</span>
            </Link>
          );
        })}
      </nav>
      {account && !account.state?.user ? <button className="v6-sidebar-profile auth-secondary" type="button" onClick={() => account.requireLogin()}>登录</button> :
        <Link className="v6-sidebar-profile" to={account ? "/account" : "/preferences#avatar-settings"} aria-label={account ? "账号与安全" : "我的头像"}><Avatar value={avatar} /></Link>}
    </aside>
  );
}

export function WorkspaceTopbar({ avatar, onAsk }: { avatar: AvatarIndex; onAsk: () => void }) {
  const account = useAccount();
  const { pathname, search } = useLocation();
  const tripList = pathname === "/trips" || pathname === "/drafts";
  const tripSearchOpen = tripList && new URLSearchParams(search).has("search");
  const destination = destinations.find(item => item.matches.test(pathname));
  const Icon = destination?.icon;
  return (
    <header className="v6-topbar">
      {Icon && <span className="v6-page-crumb"><Icon size={16} aria-hidden="true" />{destination?.label}</span>}
      <div className="v6-topbar-actions">
        <button className="v6-round-action" type="button" onClick={onAsk} aria-label="旅行助手" title="旅行助手"><Sparkles size={17} /></button>
        <NavLink className="v6-round-action" to={tripList ? (tripSearchOpen ? pathname : pathname + "?search=1") : "/explore/search"}
          aria-label={tripList ? "搜索行程" : "搜索目的地"} title={tripList ? "搜索行程" : "搜索目的地"}>
          <Search size={17} />
        </NavLink>
        {account && !account.state?.user ? <button className="auth-secondary v6-topbar-account" type="button" onClick={() => account.requireLogin()}>登录</button> :
          <Link className="v6-round-action v6-topbar-profile" to={account ? "/account" : "/preferences#avatar-settings"} aria-label={account ? "账号与安全" : "我的头像"}><Avatar value={avatar} /></Link>}
      </div>
    </header>
  );
}

export function AvatarSettings({ avatar }: { avatar: ReturnType<typeof useWorkspaceAvatar> }) {
  return (
    <section className="v6-avatar-settings" id="avatar-settings" aria-labelledby="avatar-heading">
      <h2 id="avatar-heading">我的头像</h2>
      <p>选择一款山景插画。</p>
      <div className="v6-avatar-options">
        {avatarChoices.map((choice, index) => (
          <button key={choice} onClick={() => avatar.change(index as AvatarIndex)} aria-pressed={avatar.value === index}>
            <Avatar value={index as AvatarIndex} />{choice}
          </button>
        ))}
      </div>
    </section>
  );
}
