import { useEffect, useState } from "react";
import { CommunityError, readError } from "./communityApi";

type Fetcher = <T>(path: string, init?: RequestInit) => Promise<T>;

export function useCommunityData<T>(fetcher: Fetcher, path: string | null) {
  const [result, setResult] = useState<{ path: string; data?: T; error?: CommunityError | Error }>();
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (path === null) return;
    const controller = new AbortController();
    setResult(undefined);
    fetcher<T>(path, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setResult({ path, data });
    }).catch(failure => {
      if (!controller.signal.aborted) setResult({ path, error: failure instanceof Error ? failure : new Error(readError(failure)) });
    });
    return () => controller.abort();
  }, [fetcher, path, revision]);
  const latest = result?.path === path ? result : undefined;
  return { ...latest, loading: path !== null && !latest, reload: () => setRevision(value => value + 1) };
}

export function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "—" : new Intl.DateTimeFormat("zh-CN", {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Shanghai",
  }).format(date);
}
