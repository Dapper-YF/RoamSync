import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { accountRequest, type AuthState } from "./api";
import { clearPrivateState, setRequestSession } from "./runtime";

type Intent = { destination: string; message?: string; draft?: string; favorite?: string; previousUser?: string };
type AccountContextValue = {
  state?: AuthState;
  bootError: boolean;
  reload: () => void;
  intent: Intent | null;
  resume: Intent | null;
  requireLogin: (message?: string, action?: Pick<Intent, "draft" | "favorite">) => boolean;
  completeLogin: (state: AuthState) => void;
  logout: () => Promise<void>;
  takeFavorite: (placeId: string) => boolean;
  markResumed: () => void;
};

const AccountContext = createContext<AccountContextValue | null>(null);
export const useAccount = () => useContext(AccountContext);

const destinations = /^\/(?:$|(?:assistant|explore|discover|nearby|places|preferences|trips|drafts|arrangements|favorites|example|account|admin\/community)(?:\/|$))/;
export function safeDestination(value: string) {
  try {
    const parsed = new URL(value, "https://roamsync.invalid");
    const path = decodeURIComponent(parsed.pathname);
    const invalidCharacters = Array.from(path).some(character => character.charCodeAt(0) <= 32 || character.charCodeAt(0) === 127);
    if (!value.startsWith("/") || value.startsWith("//") || parsed.origin !== "https://roamsync.invalid"
      || invalidCharacters || path.includes("\\") || path.includes("//") || !destinations.test(path)) return "/";
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch { return "/"; }
}

export function AccountProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>();
  const [bootError, setBootError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [intent, setIntent] = useState<Intent | null>(null);
  const [resume, setResume] = useState<Intent | null>(null);
  const favoriteClaimed = useRef(false);
  const channel = useRef<BroadcastChannel | undefined>(undefined);
  const location = useLocation();
  const latest = useRef(location);
  latest.current = location;
  const navigate = useNavigate();
  const currentPath = () => latest.current.pathname + latest.current.search + latest.current.hash;

  function applyState(next: AuthState) {
    if (next.user && !next.csrf_token) throw new Error("登录会话返回不完整，请重新登录。");
    setRequestSession(next.user ? next.csrf_token : undefined, () => {
      setRequestSession();
      clearPrivateState();
      setResume(null);
      setIntent({ destination: safeDestination(currentPath()), previousUser: next.user?.id, message: "登录已过期，重新登录后可继续刚才的操作。" });
      setState({ ...next, user: null, csrf_token: undefined, expired: true });
      navigate("/login", { replace: true });
    });
    setBootError(false);
    setState(next);
  }

  useEffect(() => {
    const controller = new AbortController();
    accountRequest<AuthState>("me", undefined, controller.signal).then(next => {
      if (!controller.signal.aborted) applyState(next);
    }).catch(() => { if (!controller.signal.aborted) setBootError(true); });
    return () => controller.abort();
    // session revalidation deliberately runs on demand or an account event
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const transport = new BroadcastChannel("roamsync-account:" + import.meta.env.BASE_URL);
    channel.current = transport;
    transport.onmessage = () => {
      setRequestSession();
      clearPrivateState();
      setState(undefined);
      setIntent(null);
      setResume(null);
      setAttempt(value => value + 1);
    };
    return () => { transport.close(); channel.current = undefined; };
  }, []);

  function requireLogin(message?: string, action?: Pick<Intent, "draft" | "favorite">) {
    if (state?.user) return true;
    setIntent({ destination: safeDestination(currentPath()), message, ...action });
    navigate("/login");
    return false;
  }

  function completeLogin(next: AuthState) {
    if (!next.user || !next.csrf_token) throw new Error("登录会话返回不完整，请重新登录。");
    const follow = !intent?.previousUser || intent.previousUser === next.user.id ? intent : null;
    clearPrivateState();
    favoriteClaimed.current = false;
    setResume(follow);
    setIntent(null);
    applyState(next);
    channel.current?.postMessage("changed");
  }

  async function logout() {
    await accountRequest<void>("logout", {});
    setRequestSession();
    clearPrivateState();
    setIntent(null);
    setResume(null);
    setState(current => current ? { ...current, user: null, csrf_token: undefined, expired: false } : current);
    channel.current?.postMessage("changed");
    navigate("/", { replace: true });
  }

  function takeFavorite(placeId: string) {
    if (favoriteClaimed.current || resume?.favorite !== placeId) return false;
    favoriteClaimed.current = true;
    return true;
  }

  return <AccountContext.Provider value={{ state, bootError, reload: () => setAttempt(value => value + 1), intent,
    resume, requireLogin, completeLogin, logout, takeFavorite,
    markResumed: () => setResume(current => current && (current.draft || current.destination !== "/")
      ? { ...current, draft: undefined, destination: "/" } : current) }}>{children}</AccountContext.Provider>;
}

export function PrivatePage({ children }: { children: ReactNode }) {
  const account = useAccount();
  return !account || account.state?.user ? children : <PrivatePagePrompt />;
}

function PrivatePagePrompt() {
  const account = useAccount()!;
  return <main className="auth-guest-panel" aria-labelledby="private-page-heading">
    <h1 id="private-page-heading">登录后继续</h1>
    <p>{account.state?.expired ? "登录已过期。请重新登录查看你的旅行内容。" : "登录后即可查看和接续你的个人旅行内容。"}</p>
    <button className="auth-primary" type="button" onClick={() => account.requireLogin("登录后可继续查看这一页。")}>登录</button>
  </main>;
}

export function GuestOnly({ children }: { children: ReactNode }) {
  const account = useAccount();
  return account?.state?.user ? <Navigate to={account.resume?.destination ?? "/"} replace /> : children;
}
