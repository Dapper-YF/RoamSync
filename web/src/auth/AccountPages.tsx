import { ArrowRight, Eye, EyeOff, LoaderCircle, LockKeyhole, Mail, Plane, Smartphone } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import mark from "../discovery/assets/mark.webp";
import nature from "../product/assets/starter-nature.webp";
import sea from "../product/assets/starter-sea.webp";
import kyoto from "../product/assets/starter-kyoto.webp";
import { accountRequest, AuthError, type AccountKind, type AuthState, type Identity } from "./api";
import { useAccount } from "./AccountProvider";
import { clearPrivateState } from "./runtime";
import "./account.css";

function AccountLayout({ title, children }: { title: string; children: ReactNode }) {
  return <main className="auth-background">
    <div className="auth-shell">
      <header className="auth-brand"><Link to="/"><img src={mark} width="38" height="38" alt="" />RoamSync</Link><Link to="/explore">返回探索</Link></header>
      <div className="auth-grid">
        <div className="auth-journey">
          <Plane size={34} strokeWidth={1.25} aria-hidden="true" />
          <p>每一段旅程，<br />都从这里开始。</p>
          <div className="auth-inspiration">
            {[[nature, "山野之间"], [sea, "海岸漫游"], [kyoto, "城市漫步"]].map(([src, label]) => (
              <span key={label}><img src={src} alt="" />{label}</span>
            ))}
          </div>
        </div>
        <section className="auth-card" aria-labelledby="auth-title"><h1 id="auth-title">{title}</h1>{children}</section>
      </div>
      <footer className="auth-footer"><Link to="/terms">用户协议</Link><Link to="/privacy">隐私说明</Link></footer>
    </div>
  </main>;
}

function normalizeIdentifier(kind: AccountKind, raw: string): string | undefined {
  const value = raw.trim();
  if (kind === "email") return value.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value) ? value : undefined;
  const number = value.replace(/^\+86/, "");
  return /^1[3-9]\d{9}$/.test(number) ? `+86${number}` : undefined;
}

type Field = "identifier" | "password" | "new_password" | "code" | "token" | "accepted_terms";
type Mode = "login" | "register" | "forgot" | "reset";
const passwordTip = "密码须为 8 至 128 个字符，并含英文大写、小写、数字和标点符号。";
const allowedPassword = (value: string) => value.length >= 8 && value.length <= 128 && !/[^!-~]/.test(value) && /[A-Z]/.test(value)
  && /[a-z]/.test(value) && /[0-9]/.test(value) && /[^A-Za-z0-9]/.test(value);

export function AccountForm({ mode }: { mode: Mode }) {
  const account = useAccount()!;
  const verifiesEmail = account.state?.verification_mode === "email";
  const navigate = useNavigate();
  const location = useLocation();
  const [kind, setKind] = useState<AccountKind>("email");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [changeRequired, setChangeRequired] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const [code, setCode] = useState(verifiesEmail ? "" : "111111");
  const [token, setToken] = useState("");
  const [agreed, setAgreed] = useState(false);
  const challenge = useRef<(Identity & { id: string; ends: number }) | undefined>(undefined);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const controller = useRef<AbortController | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<Field, string>>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const isRegistration = mode === "register";
  const needsPassword = mode !== "forgot";
  const reset = mode === "reset";
  const isNewPassword = isRegistration || reset;
  const canRecover = account.state?.recovery_enabled;
  const canRegister = account.state?.registration_enabled !== false;
  const title = { login: "欢迎回来", register: "创建账号", forgot: "找回密码", reset: "设置新密码" }[mode];

  useEffect(() => () => controller.current?.abort(), []);

  function updateIdentifier(value: string) {
    setChangeRequired(false);
    setNewPassword("");
    setIdentifier(value);
    if (challenge.current?.identifier !== normalizeIdentifier(kind, value)) {
      challenge.current = undefined;
      if (verifiesEmail) setCode("");
    }
    setNotice("");
    setFieldErrors(previous => ({ ...previous, identifier: undefined, code: undefined }));
  }

  function showErrors(errors: Partial<Record<Field, string>>) {
    setFieldErrors(errors);
    const first = Object.keys(errors)[0];
    if (first) document.getElementById(`auth-${first}`)?.focus();
  }

  function actionFailure(reason: unknown) {
    if (reason instanceof Error && reason.name === "AbortError") return;
    if (reason instanceof AuthError && reason.code === "password_expired") {
      setChangeRequired(true);
      setNotice(reason.message);
    } else if (reason instanceof AuthError && ["identifier", "password", "new_password", "code", "token", "accepted_terms"].includes(reason.field ?? "")) {
      showErrors({ [reason.field!]: reason.code === "invalid_challenge" ? "验证码不正确或已失效，请检查后重试。" : reason.message });
    } else {
      setError(reason instanceof AuthError ? reason.message : "连接失败，请检查网络后重试。");
    }
  }

  function validatedIdentity(): Identity | undefined {
    const normalized = normalizeIdentifier(kind, identifier);
    if (!normalized) {
      showErrors({ identifier: kind === "email" ? "请输入完整的邮箱地址。" : "请输入有效的中国大陆手机号。" });
      return undefined;
    }
    return { kind, identifier: normalized };
  }

  async function registrationChallenge(identity: Identity, signal: AbortSignal) {
    const now = Date.now();
    const current = challenge.current;
    if (current?.kind === identity.kind && current.identifier === identity.identifier && current.ends > now) return current.id;
    return sendChallenge(identity, signal);
  }

  async function sendChallenge(identity: Identity, signal: AbortSignal) {
    const now = Date.now();
    const result = await accountRequest<{ challenge_id: string; expires_in: number }>("challenges", identity, signal);
    challenge.current = { ...identity, id: result.challenge_id, ends: now + result.expires_in * 1000 };
    return result.challenge_id;
  }

  async function sendEmailCode() {
    if (inFlight.current || !canRegister) return;
    setError(""); setNotice(""); setFieldErrors({});
    const identity = validatedIdentity();
    if (!identity) return;
    inFlight.current = true;
    setBusy(true);
    const pending = new AbortController(); controller.current = pending;
    try {
      await sendChallenge(identity, pending.signal);
      setCode("");
      setNotice("验证码已发送，请查看收件箱或垃圾邮件。");
    } catch (reason) {
      actionFailure(reason);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current || (isRegistration && !canRegister)) return;
    setError(""); setNotice(""); setFieldErrors({});
    const identity = validatedIdentity();
    if (!identity) return;
    const errors: Partial<Record<Field, string>> = {};
    if (isRegistration && !/^\d{6}$/.test(code)) errors.code = "请输入 6 位验证码。";
    const issued = challenge.current;
    if (isRegistration && verifiesEmail && (!issued || issued.identifier !== identity.identifier || issued.ends <= Date.now())) {
      errors.code = "请先发送邮箱验证码。";
    }
    if (reset && !token.trim()) errors.token = "请输入一次性重置凭据。";
    if (needsPassword && !password) errors.password = "请输入密码。";
    else if (isNewPassword && !allowedPassword(password)) errors.password = passwordTip;
    if (mode === "login" && changeRequired && !allowedPassword(newPassword)) errors.new_password = passwordTip;
    if (isRegistration && !agreed) errors.accepted_terms = "请阅读并同意用户协议和隐私说明。";
    if (Object.keys(errors).length) { showErrors(errors); return; }

    inFlight.current = true;
    setBusy(true);
    const pending = new AbortController(); controller.current = pending;
    try {
      if (mode === "forgot") {
        await accountRequest("password/forgot", identity, pending.signal);
        setNotice("如果该标识存在且支持找回，你会收到重置凭据。");
      } else if (reset) {
        await accountRequest("password/reset", { ...identity, token: token.trim(), password }, pending.signal);
        navigate("/login", { replace: true, state: { notice: "密码已重置，请重新登录。" } });
      } else {
        const endpoint = mode === "login" && changeRequired ? "password/change" : mode;
        const next = await accountRequest<AuthState>(endpoint, isRegistration ? {
          ...identity, challenge_id: verifiesEmail ? issued?.id : await registrationChallenge(identity, pending.signal), code, password, accepted_terms: true,
        } : { ...identity, password, ...(changeRequired ? { new_password: newPassword } : {}) }, pending.signal);
        account.completeLogin(next);
      }
    } catch (reason) {
      actionFailure(reason);
    } finally {
      inFlight.current = false;
      setBusy(false);
      if (!isRegistration) setPassword("");
      setRevealed(false);
    }
  }

  const fieldError = (key: Field) => fieldErrors[key] && <span className="auth-field-error" id={`auth-${key}-error`} role="alert">{fieldErrors[key]}</span>;
  const inputError = (key: Field) => ({ "aria-invalid": fieldErrors[key] ? true : undefined, "aria-describedby": fieldErrors[key] ? `auth-${key}-error` : undefined });
  const loginNotice = mode === "login" ? account.intent?.message ?? (account.state?.expired ? "登录已过期，请重新登录。" : (location.state as { notice?: string } | undefined)?.notice) : undefined;
  if ((mode === "forgot" || reset) && !canRecover) return <AccountLayout title={title}>
    <p className="auth-subtitle">公网测试账号暂不支持自助找回密码。</p>
    <p>若忘记密码，可创建一个新的测试账号。</p>
    <Link className="auth-primary" to="/login">返回登录 <ArrowRight size={18} /></Link>
  </AccountLayout>;

  return <AccountLayout title={title}>
    {(mode === "forgot" || reset) && <p className="auth-subtitle">{verifiesEmail ? "使用注册时填写的邮箱。" : "使用注册时填写的邮箱或手机号。"}</p>}
    {loginNotice && <p className="auth-notice" role="status">{loginNotice}</p>}
    {!canRegister && isRegistration && <p className="auth-notice" role="status">注册暂时关闭。</p>}
    <form className="auth-form" noValidate onSubmit={submit} onKeyDown={event => {
      if (event.key === "Enter" && (event.nativeEvent.isComposing || event.keyCode === 229)) event.preventDefault();
    }}>
      {!verifiesEmail && <fieldset className="auth-method" disabled={!!busy}>
        <legend className="auth-visually-hidden">账号类型</legend>
        {(["email", "phone"] as const).map(value => <label key={value}>
          <input type="radio" name="account-kind" checked={kind === value} onChange={() => { setKind(value); updateIdentifier(""); }} />
          {value === "email" ? "邮箱" : "手机号"}
        </label>)}
      </fieldset>}
      <div className="auth-field">
        <label htmlFor="auth-identifier">{kind === "email" ? "邮箱地址" : "手机号"}</label>
        <div className="auth-input">
          {kind === "email" ? <Mail size={18} aria-hidden="true" /> : <><Smartphone size={18} aria-hidden="true" /><span aria-hidden="true">+86</span></>}
          <input id="auth-identifier" name="username" autoComplete={mode === "login" ? "username" : kind === "email" ? "email" : "tel-national"}
            type={kind === "email" ? "email" : "tel"} inputMode={kind === "email" ? "email" : "tel"} aria-label={kind === "phone" ? "手机号（+86）" : undefined}
            value={identifier} onChange={event => updateIdentifier(event.currentTarget.value)} required maxLength={kind === "email" ? 254 : 14} readOnly={!!busy}
            placeholder={kind === "email" ? "请输入邮箱地址" : "请输入手机号"} {...inputError("identifier")} />
        </div>
        {fieldError("identifier")}
      </div>
      {isRegistration && <div className="auth-field">
        <label htmlFor="auth-code">验证码</label>
        <div className="auth-input"><input id="auth-code" name="code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]*"
          maxLength={6} value={code} onChange={event => setCode(event.currentTarget.value)} placeholder="输入 6 位验证码" required readOnly={busy} {...inputError("code")} />
          {verifiesEmail && <button className="auth-secondary" type="button" onClick={() => void sendEmailCode()} disabled={busy || !canRegister}>发送验证码</button>}
        </div>
        {fieldError("code")}
      </div>}
      {reset && <div className="auth-field"><label htmlFor="auth-token">重置凭据</label>
        <div className="auth-input"><input id="auth-token" value={token} onChange={event => setToken(event.currentTarget.value)} autoComplete="one-time-code" required readOnly={!!busy} {...inputError("token")} /></div>{fieldError("token")}</div>}
      {needsPassword && <div className="auth-field">
        <label htmlFor="auth-password">{isNewPassword ? "设置密码" : changeRequired ? "当前密码" : "密码"}</label>
        <div className="auth-input"><LockKeyhole size={18} aria-hidden="true" />
          <input id="auth-password" name="password" autoComplete={isNewPassword ? "new-password" : "current-password"} type={revealed ? "text" : "password"}
            value={password} onChange={event => { setPassword(event.currentTarget.value); setFieldErrors(previous => ({ ...previous, password: undefined })); }}
            required maxLength={128} readOnly={!!busy} placeholder={isNewPassword ? "至少 8 个字符，包含四类字符" : "请输入密码"} {...inputError("password")} />
          <button className="auth-show" type="button" aria-label={revealed ? "隐藏密码" : "显示密码"} aria-pressed={revealed} onMouseDown={event => event.preventDefault()} onClick={() => setRevealed(value => !value)}>
            {revealed ? <EyeOff size={18} /> : <Eye size={18} />}
          </button>
        </div>
        {fieldError("password")}
      </div>}
      {mode === "login" && changeRequired && <div className="auth-field">
        <label htmlFor="auth-new_password">新密码</label>
        <div className="auth-input"><input id="auth-new_password" type="password" autoComplete="new-password"
          value={newPassword} onChange={event => setNewPassword(event.currentTarget.value)} maxLength={128}
          required readOnly={busy} {...inputError("new_password")} /></div>
        {fieldError("new_password")}
      </div>}
      {mode === "login" && <Link className="auth-forgot" to="/password/forgot">忘记密码？</Link>}
      {isRegistration && <div><label className="auth-consent">
        <input id="auth-accepted_terms" type="checkbox" checked={agreed} onChange={event => setAgreed(event.currentTarget.checked)} disabled={!!busy} {...inputError("accepted_terms")} />
        <span>我已阅读并同意 <Link to="/terms" target="_blank" rel="noopener">用户协议</Link> 和 <Link to="/privacy" target="_blank" rel="noopener">隐私说明</Link></span>
      </label>{fieldError("accepted_terms")}</div>}
      {error && <p className="auth-field-error" role="alert">{error}</p>}
      {notice && <p className="auth-notice" role="status">{notice}</p>}
      <button className="auth-primary" type="submit" disabled={!!busy || (isRegistration && !canRegister)}>
        {busy ? <><LoaderCircle className="auth-spinner" size={18} />处理中…</> : <>{changeRequired ? "换密并登录" : { login: "登录", register: "创建账号", forgot: "获取重置凭据", reset: "保存新密码" }[mode]}<ArrowRight size={18} /></>}
      </button>
    </form>
    <div className="auth-links">
      {mode === "login" ? <span>还没有账号？ <Link to="/register">创建账号</Link></span>
        : isRegistration ? <span>已有账号？ <Link to="/login">去登录</Link></span>
        : <><Link to="/login">返回登录</Link>{mode === "forgot" && <Link to="/password/reset">已有重置凭据</Link>}</>}
    </div>
  </AccountLayout>;
}

export function AccountSettings() {
  const account = useAccount()!;
  const isTestAccount = account.state?.user?.test_account !== false;
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function clear(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!confirm || !password || busy) return;
    setError(""); setNotice(""); setBusy(true);
    try {
      await accountRequest("clear-data", { password });
      clearPrivateState();
      setNotice("旅行和社区数据清理已提交，账号仍可使用。");
      setConfirm(false);
    } catch (reason) { setError(reason instanceof AuthError ? reason.message : "暂时无法清空，请稍后重试。"); }
    finally { setPassword(""); setBusy(false); }
  }

  return <AccountLayout title="账号与安全">
    <p className="auth-notice">{isTestAccount ? "测试账号 · 联系方式未验证" : "邮箱已验证"}</p>
    <div className="auth-links"><Link to="/discover/me">我的社区</Link>
      {!!account.state?.staff_roles?.length && <Link to="/admin/community">社区管理后台</Link>}
    </div>
    {error && <p role="alert" className="auth-field-error">{error}</p>}
    {notice && <p role="status" className="auth-notice">{notice}</p>}
    {account.state?.clear_data_enabled && (confirm ? <form className="auth-form" onSubmit={clear}>
      <p>清空后，你的行程、收藏和社区帖子将被清理，当前账号仍可登录。</p>
      <div className="auth-field"><label htmlFor="clear-password">确认账号密码</label>
        <div className="auth-input"><input id="clear-password" name="password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.currentTarget.value)} required readOnly={busy} /></div>
      </div>
      <button className="auth-primary" disabled={busy} type="submit">确认清空</button>
      <button className="auth-secondary" disabled={busy} type="button" onClick={() => { setConfirm(false); setPassword(""); }}>取消</button>
    </form> : <button className="auth-secondary" type="button" onClick={() => setConfirm(true)}>{isTestAccount ? "清空测试数据" : "清空旅行和社区数据"}</button>)}
    <div className="auth-links"><button className="auth-primary" disabled={busy} type="button" onClick={async () => {
      setError(""); setBusy(true);
      try { await account.logout(); }
      catch { setError("暂时无法退出，请检查网络后重试。"); setBusy(false); }
    }}>退出登录</button></div>
  </AccountLayout>;
}

export function TestPolicy({ privacy }: { privacy: boolean }) {
  const account = useAccount();
  if (account?.state?.verification_mode === "email") return <AccountLayout title={privacy ? "隐私说明" : "用户协议"}>
    {privacy ? <><p>邮箱用于注册验证、登录和找回密码。社区公开内容展示你填写的昵称和主动分享的信息。</p>
      <p>行程、聊天和账单按账户隔离。使用路线查询或旅行助手时，相关请求会提交给地图或模型服务。</p>
      <p>你可以在「账号与安全」提交清理旅行和社区数据的请求。</p></>
      : <><p>发布前请确认你有权分享文字和图片，避免公开他人身份、住址或联系方式。</p>
        <p>帖子发布后公开展示。你可以举报有问题的内容，或在「我的社区」查看处理决定并申诉。</p></>}
    <Link to="/">返回首页</Link>
  </AccountLayout>;
  return <AccountLayout title={privacy ? "测试版隐私说明" : "测试版用户协议"}>
    {privacy ? <><p>注册仅收集测试邮箱或手机号以及登录所需的凭据。测试联系方式不会通过邮件或短信核验。</p>
      <p>行程、聊天、收藏和费用存放在测试环境中。查询路线或发送旅行问题时，相关请求会提交给地图或模型服务。请勿输入真实行程、证件、住宿或财务资料。</p>
      <p>主动使用附近定位时，定位用于查询。登录后可从「账号与安全」清空测试旅行数据。</p></>
      : <><p>RoamSync 公网测试版用于体验地点探索、旅行规划和跨设备接续。</p>
      <p>请使用专用测试账号和密码。示例与规划建议用于体验产品，请出发前核对实际开放时间、路线和费用。</p></>}
    <Link to="/">返回首页</Link>
  </AccountLayout>;
}
