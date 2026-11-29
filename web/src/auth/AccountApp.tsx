import { Route, Routes } from "react-router-dom";
import { DiscoveryApp } from "../discovery/DiscoveryApp";
import { AccountForm, AccountSettings, TestPolicy } from "./AccountPages";
import { AccountProvider, GuestOnly, PrivatePage, useAccount } from "./AccountProvider";

function AccountRoutes() {
  const account = useAccount()!;
  if (!account.state && !account.bootError) return <main className="auth-boot" aria-live="polite"><p>正在打开 RoamSync…</p></main>;
  return <>
    {account.bootError && <div className="auth-boot" role="status">暂时无法核对登录状态。<button type="button" onClick={account.reload}>重试</button></div>}
    <Routes>
      <Route path="/login" element={<GuestOnly><AccountForm key="login" mode="login" /></GuestOnly>} />
      <Route path="/register" element={<GuestOnly><AccountForm key="register" mode="register" /></GuestOnly>} />
      <Route path="/password/forgot" element={<GuestOnly><AccountForm key="forgot" mode="forgot" /></GuestOnly>} />
      <Route path="/password/reset" element={<GuestOnly><AccountForm key="reset" mode="reset" /></GuestOnly>} />
      <Route path="/terms" element={<TestPolicy privacy={false} />} />
      <Route path="/privacy" element={<TestPolicy privacy />} />
      <Route path="/account" element={<PrivatePage><AccountSettings /></PrivatePage>} />
      <Route path="*" element={<DiscoveryApp key={account.state?.user?.id ?? "guest"} />} />
    </Routes>
  </>;
}

export function AccountApp() { return <AccountProvider><AccountRoutes /></AccountProvider>; }
