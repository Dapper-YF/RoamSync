import { apiFetch, appStorage } from "../auth/runtime";
import { createRequestId } from "../utils/createRequestId";
import { suggestionFollowup } from "./suggestionFollowup";
import { AssistantPlaceMap } from "./AssistantPlaceMap";
import { PlaceCover } from '../components/PlacePhotos';
import { approvedPhotos } from '../data/placeContentRepository';
import { AssistantComposer } from "./AssistantComposer";
import {
  ArrowUpRight,
  Compass,
  MapPin,
  Sparkles,
  History,
  Pencil,
  X,
} from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Link, useLocation } from "react-router-dom";
import {
  CompanionThinking,
  WorkProgress,
  companionAnswer,
} from "../components/CompanionThinking";
import { ApiTripPlanningRepository } from "../data/apiTripPlanningRepository";
import { createExploreRepository } from "../data/exploreRepository";
import { readAssistantStream } from "../data/assistantStream";
import {
  assistantTopic,
  newAssistantTopic,
  productAssistantContext,
  selectAssistantTopic,
  type AssistantProductReadContext,
} from "../data/productAssistantContext";
import type { ExploreRepository } from "../domain/explore";
import type { AssistantSession, CandidatePresentation, TripPlanningRepository, PublicProgress } from "../domain/types";
import "./TravelAssistant.css";
import { createStreamBuffer } from "../data/streamBuffer";
import { AssistantRequestError, CandidateDecisionError, decideConversationCandidate, assistantRequest, arrangementAction,adoptReviewedRevision, type Arrangement, type Revision, type Run } from "./arrangementApi";
import { AssistantDecisions } from "./AssistantDecisions";
import { rememberIntentionSession } from '../journeys/savedIntentions';
import { AssistantAnswer, type AnswerSearch, type AnswerVisuals } from "../components/AssistantAnswer";
import { Avatar, useActiveAvatar } from "../discovery/WorkspaceNavigation";
import mark from "../discovery/assets/mark.webp";
import { AssistantTopbar } from "./AssistantTopbar";
import { AssistantMobileInspiration, AssistantWelcome } from "./AssistantWelcome";
import { AssistantWorkspaceMap, assistantPlaceId, candidateMapPoints, messageMapPlaces, messagePlaceCards, useCandidateMapPlaces } from "./AssistantWorkspaceMap";
import { AssistantPlaceRow } from "./AssistantPlaceRow";
import { useEditorialPlacePhotos } from "./useEditorialPlacePhotos";
import { PlacePreviewDialog, type PlacePreviewTarget } from "../components/PlacePreviewDialog";
import type { MapFocus } from "./ExploreMap";

interface RouteReadRequest {
  origin_place_id: string;
  destination_place_id: string;
  mode: "walk" | "driving";
}

export interface TravelAssistantContext extends AssistantProductReadContext {
  prompt?: string;
  returnTo?: string;
  sendImmediately?: boolean;
}

type SessionRepository = Pick<TripPlanningRepository, "getAssistantSession">;
interface AssistantState {
  returnTo: string;
  openAssistant: (context?: TravelAssistantContext) => void;
  closeAssistant: () => void;
  continueDiscussion: () => void;
  isOpen: boolean;
  context: TravelAssistantContext;
  resetContext: () => void;
  startNewConversation: () => Promise<void>;
  history: ConversationSummary[];
  historyMore: boolean;
  loadHistory: (more?: boolean) => Promise<void>;
  selectConversation: (id: string) => Promise<void>;
  refreshCandidate: ()=>Promise<void>;
  candidateFocus: number;
  openDraftCandidate: (id:string, version:number, changes?:string)=>Promise<void>;
  editQuestion: (id: string, text: string) => Promise<void>;
  stop: () => Promise<void>;
  session?: AssistantSession;
  draft: string;
  setDraft: (value: string) => void;
  busy: boolean;
  loading: boolean;
  error: string;
  submission: string;
  submissionId?: string;
  stream: string;
  analysis: string;
  progress: PublicProgress[];
  arrangement?: Arrangement;
  revision?: Revision;
  run?: Run;
  refreshArrangement: () => Promise<void>;
  decidePreview: (accept: boolean) => Promise<void>;
  saveCandidate: () => Promise<void>;
  candidateSaving: boolean;
  candidateInvalidated: boolean;
  candidateUpdateNotice: string;
  decideRevision: (accept: boolean) => Promise<void>;
  status: string;
  send: (
    routeRequest?: RouteReadRequest,
    routeMessage?: string,
    freshAttempt?: boolean,
    placeChoice?: { question_message_id: string; place_id: string },
  ) => Promise<void>;
  retrySession: () => void;
  exploreRepository: ExploreRepository;
}
interface ConversationSummary { id: string; title: string; updated_at: string; trip_id: string | null; parent?: {session_id: string; title: string} | null }
const AssistantContext = createContext<AssistantState | null>(null);
const defaultTripRepository = new ApiTripPlanningRepository();
const defaultExploreRepository = createExploreRepository();

function topicMessages(session?: AssistantSession, topic = assistantTopic()) {
  const messages = session?.messages ?? [];
  return import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT ===
    "assistant-context-v1"
    ? messages.filter(
        (message) => message.context?.topic_id === topic,
      )
    : messages;
}

function itineraryReceipt(text: string, candidate?: CandidatePresentation | null) {
  if (candidate?.stage !== "ready" || candidate.blockers.length ||
      (candidate.evidence_expires_at && Date.parse(candidate.evidence_expires_at) <= Date.now()) ||
      (!candidate.stops.length && !candidate.windows.some(window => window.kind !== "optional"))) return false;
  return /^(?:已准备(?:好|了)?一份(?:[0-9一二两三四五六七八九十]+(?:日|天))?行程(?:预览|候选)，请核对(?:后保存|再保存|后再保存)|已准备需要核对的行程)[。！]?$/u.test(text.trim());
}

export function useTravelAssistant() {
  const value = useContext(AssistantContext);
  if (!value) throw new Error("TravelAssistantProvider is required");
  return value;
}
export function useOptionalTravelAssistant() { return useContext(AssistantContext); }

export function TravelAssistantProvider({
  children,
  tripRepository = defaultTripRepository,
  exploreRepository = defaultExploreRepository,
  initialDraft,
}: {
  children: ReactNode;
  tripRepository?: SessionRepository;
  exploreRepository?: ExploreRepository;
  initialDraft?: string;
}) {
  const location = useLocation();
  const [opened, setOpened] = useState(false);
  const [compact, setCompact] = useState(() => window.innerWidth <= 900);
  useEffect(() => {
    const root = document.documentElement;
    const previous = root.style.getPropertyValue("--roamsync-visible-height");
    const resize = () => { setCompact(window.innerWidth <= 900); root.style.setProperty("--roamsync-visible-height", `${window.visualViewport?.height || window.innerHeight}px`); };
    resize();
    window.addEventListener("resize", resize);
    window.visualViewport?.addEventListener("resize", resize);
    return () => { window.removeEventListener("resize", resize); window.visualViewport?.removeEventListener("resize", resize); if (previous) root.style.setProperty("--roamsync-visible-height", previous); else root.style.removeProperty("--roamsync-visible-height"); };
  }, []);
  useEffect(() => {
    if (!opened || !compact) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = previous; };
  }, [opened, compact]);
  const [entryRequest, setEntryRequest] = useState<{ context: TravelAssistantContext; scope: string; text: string } | null>(null);
  const [context, setContext] = useState<TravelAssistantContext>(() => {
    try {
      return JSON.parse(
        appStorage("session").getItem("roamsync.assistant.context") || "{}",
      );
    } catch {
      return {};
    }
  });
  const [returnTo, setReturnTo] = useState(
    () => appStorage("session").getItem("roamsync.assistant.return") || "/",
  );
  useEffect(() => {
    try {
      appStorage("session").setItem(
        "roamsync.assistant.context",
        JSON.stringify(context),
      );
      appStorage("session").setItem("roamsync.assistant.return", returnTo);
    } catch {
      /* Optional browser recovery. */
    }
  }, [context, returnTo]);
  const [sessions, setSessions] = useState<Record<string, AssistantSession>>(
    {},
  );
  const [draft, setDraft] = useState(
    () => initialDraft ?? appStorage("session").getItem("roamsync.assistant.draft") ?? "",
  );
  useEffect(() => {
    try {
      appStorage("session").setItem("roamsync.assistant.draft", draft);
    } catch {
      /* Keep conversation in memory. */
    }
  }, [draft]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submission, setSubmission] = useState("");
  const [optimisticSubmission, setOptimisticSubmission] = useState<{scope:string;sessionId:string;id:string;message:string}|null>(null);
  const [stream, setStream] = useState("");
  const [status, setStatus] = useState("");
  const [analysis, setAnalysis] = useState("");
  const [progress, setProgress] = useState<PublicProgress[]>([]);
  const [arrangement, setArrangement] = useState<Arrangement>();
  const [revision, setRevision] = useState<Revision>();
  const [run, setRun] = useState<Run>();
  const [runRefresh, setRunRefresh] = useState(0);
  const [retry, setRetry] = useState(0);
  const [candidateFocus,setCandidateFocus]=useState(0);
  const [candidateSaving, setCandidateSaving] = useState(false);
  const [candidateUpdate, setCandidateUpdate] = useState<{sessionId:string; binding:string; messageId:string; notice:string}|null>(null);
  const [invalidCandidate, setInvalidCandidate] = useState('');
  const candidateRequest = useRef<{binding:string;id:string}|null>(null);
  const currentSessionId = useRef<string|undefined>(undefined);
  const retryMessage = useRef<{
    scope: string;
    message: string;
    id: string;
    placeChoice?: { question_message_id: string; place_id: string };
  } | null>(null);
  const sending = useRef(false);
  const activeTurn = useRef<{controller: AbortController; sessionId: string; messageId: string; message: string} | null>(null);
  const queuedQuestion = useRef<{sessionId: string; text: string} | null>(null);
  const [history, setHistory] = useState<ConversationSummary[]>([]);
  const [historyMore, setHistoryMore] = useState(false);
  const sendingScope = useRef<string | null>(null);
  const unified = import.meta.env.VITE_DISCOVERY_PRODUCT === "true";
  const sessionTripId = context.tripId;
  const scope = sessionTripId ?? "global";
  const currentScope = useRef(scope);
  currentScope.current = scope;
  const arrangementRead = useRef(0);
  const routeTripSeen = useRef<string | undefined>(undefined);
  const session = sessions[scope];
  currentSessionId.current = session?.id;
  useEffect(() => {
    const turn = activeTurn.current;
    if (turn && turn.sessionId !== session?.id) turn.controller.abort();
  }, [session?.id]);
  useEffect(() => () => activeTurn.current?.controller.abort(), []);
  const candidateBinding = session?.candidate ? `${session.id}:${session.candidate.prepared_id}:${session.candidate.presentation_hash}` : "";
  const active = opened || location.pathname === "/assistant" || (unified && (location.pathname === "/" || /^\/trips\/[^/]+$/.test(location.pathname)));
  useEffect(() => {
    const trip = location.pathname.match(/^\/trips\/([^/]+)(?:\/planner)?$/)?.[1];
    if (unified && trip && routeTripSeen.current !== trip) { routeTripSeen.current = trip; setContext(old => old.tripId === trip ? old : { tripId: trip }); }
    if (!trip) { if (routeTripSeen.current && unified) setContext({}); routeTripSeen.current = undefined; }
  }, [unified, location.pathname, context.tripId]);
  const refreshArrangement = useCallback(async () => {
    if (currentScope.current !== (sessionTripId ?? "global")) return;
    const request = ++arrangementRead.current;
    if (!unified || !sessionTripId) { setArrangement(undefined); return; }
    const next = await assistantRequest<Arrangement>(`/trips/${sessionTripId}/arrangement-items`);
    if (currentScope.current === sessionTripId && arrangementRead.current === request) { setArrangement(next); setRunRefresh(value => value + 1); }
  }, [unified, sessionTripId]);
  useEffect(() => { setArrangement(undefined); void refreshArrangement().catch(e => setError(messageOf(e))); }, [refreshArrangement]);
  const receive = (next: AssistantSession) => {
    rememberIntentionSession(next.id);
    const nextScope = next.trip_id ?? "global";
    setSessions(values => { const copy = { ...values, [nextScope]: next }; if (next.trip_id && scope === "global") delete copy.global; return copy; });
    if (unified) {
      appStorage("local").setItem(`roamsync.assistant.session.${nextScope}`, next.id);
      if (next.trip_id && next.trip_id !== sessionTripId && currentScope.current === scope) { appStorage("local").removeItem("roamsync.assistant.session.global"); setContext({ tripId: next.trip_id }); }
    }
  };
  const runId = session?.latest_run_id;
  useEffect(() => {
    if (!unified || !runId || !active) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await assistantRequest<Run>(`/planning-runs/${runId}`);
        if (cancelled) return;
        setRun(next);
        if (next.status === "awaiting_confirmation") {
          const candidate = await assistantRequest<Revision>(`/planning-runs/${runId}/revision`);
          if (!cancelled) setRevision(candidate);
        } else setRevision(undefined);
        if (["queued", "researching", "planning", "validating"].includes(next.status)) timer = setTimeout(() => void poll(), 2500);
      } catch (e) { if (!cancelled) setError(messageOf(e)); }
    };
    void poll();
    return () => { cancelled = true; clearTimeout(timer); setRun(undefined); setRevision(undefined); };
  }, [unified, runId, active, runRefresh]);
  const refreshCandidate = async()=>{
    const c=session?.candidate;if(!c||busy||sending.current)return;
    const target=session.id,ownerScope=scope;setBusy(true);sending.current=true;setError("");
    try{
      const next=await assistantRequest<AssistantSession>('/assistant/sessions/'+target+'/candidate-refresh',{method:"POST",body:JSON.stringify({request_id:createRequestId(),prepared_id:c.prepared_id,prepared_hash:c.prepared_hash,presentation_hash:c.presentation_hash})});
      if(currentScope.current===ownerScope&&currentSessionId.current===target){receive(next);setInvalidCandidate("");}
    }catch(e){setError(messageOf(e));}finally{setBusy(false);sending.current=false;}
  };
  const saveCandidate = async () => {
    const candidate=session?.candidate;
    if (!candidate || candidate.stage!=='ready' || candidate.blockers.length || busy || sending.current || invalidCandidate===candidateBinding) return;
    const selectedScope=scope, selectedSession=session.id;
    if (candidateRequest.current?.binding!==candidateBinding) candidateRequest.current={binding:candidateBinding,id:createRequestId()};
    sending.current=true; setBusy(true); setCandidateSaving(true); setError('');
    try {
      const next=await decideConversationCandidate(session.id,candidate,candidateRequest.current.id);
      if (currentScope.current===selectedScope && currentSessionId.current===selectedSession) {
        receive(next);
        if (next.trip_id===sessionTripId) await refreshArrangement();
      }
    } catch (cause) {
      if (currentScope.current===selectedScope && currentSessionId.current===selectedSession) {
        setError(`保存未完成：${messageOf(cause)}`);
        if (cause instanceof CandidateDecisionError && [409,410,422].includes(cause.status)) {
          setInvalidCandidate(candidateBinding);
          try {
            const next=await assistantRequest<AssistantSession>('/assistant/sessions',{method:'POST',body:JSON.stringify({session_id:selectedSession})});
            if (currentScope.current===selectedScope && currentSessionId.current===selectedSession) receive(next);
          } catch { /* Keep the precise save error and disable this old binding. */ }
        }
      }
    } finally { sending.current=false; setBusy(false); setCandidateSaving(false); }
  };
  const retrySession = () => {
    if (busy || sending.current) return;
    if (!session) { setRetry(value=>value+1); return; }
    const selectedScope=scope, selectedSession=session.id;
    setLoading(true);
    void assistantRequest<AssistantSession>('/assistant/sessions',{method:'POST',body:JSON.stringify({session_id:selectedSession,trip_id:sessionTripId??null})})
      .then(async next=>{
        if (currentScope.current!==selectedScope || currentSessionId.current!==selectedSession) return;
        if (next.id !== selectedSession) throw new Error('返回的对话不匹配，请重新读取当前状态。');
        receive(next); setError(''); await refreshArrangement();
      })
      .catch(cause=>{if(currentScope.current===selectedScope&&currentSessionId.current===selectedSession)setError(messageOf(cause));})
      .finally(()=>{if(currentScope.current===selectedScope&&currentSessionId.current===selectedSession)setLoading(false);});
  };
  const decidePreview = async (accept: boolean) => {
    if (!session?.pending_action || session.candidate || busy || sending.current) return;
    setBusy(true); setError("");
    try {
      const next = await assistantRequest<AssistantSession>(`/assistant/sessions/${session.id}/decision`, { method: "POST", body: JSON.stringify({ action_id: session.pending_action.id, accept }) });
      receive(next);
      // Creation changes scope and reloads through the existing effect; a date
      // change retains the Trip and must explicitly refresh its protected version.
      if (accept && next.trip_id === sessionTripId && currentScope.current === scope) await refreshArrangement();
    }
    catch (e) { setError(messageOf(e)); }
    finally { setBusy(false); }
  };
  const decideRevision = async (accept: boolean) => {
    if (!revision || busy || sending.current) return;
    setBusy(true); setError("");
    try {
      if (accept) {
        if (!session || !arrangement) return;
        const requestContext=productAssistantContext(context,import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT);
        const next=await adoptReviewedRevision(session.id,arrangement,revision,{...requestContext.context,prefer_flexible:true});
        if (currentScope.current===scope) receive(next);
      } else await assistantRequest(`/plan-revisions/${revision.id}/reject`,{method:'POST'});
      if (currentScope.current === scope) { setRevision(undefined); setRun(undefined); await refreshArrangement(); }
    } catch (e) { setError(messageOf(e)); }
    finally { setBusy(false); }
  };
  useEffect(() => {
    setOpened(false);
    setEntryRequest(null);
  }, [location.pathname]);

  const openAssistant = useCallback(
    (next?: TravelAssistantContext) => {
      if (next) {
        // Place entry always starts from global scope unless a Trip was explicitly supplied.
        const readContext = { ...next };
        delete readContext.prompt;
        delete readContext.returnTo;
        delete readContext.sendImmediately;
        setContext(readContext);
        setEntryRequest(next.sendImmediately && next.prompt?.trim()
          ? { context: readContext, scope: next.tripId ?? "global", text: next.prompt.trim() } : null);
        if (
          next.prompt !== undefined ||
          next.place?.id !== context.place?.id ||
          next.tripId !== context.tripId ||
          next.selectedDayId !== context.selectedDayId ||
          next.selectedActivityId !== context.selectedActivityId ||
          next.city !== context.city ||
          next.draftContext?.draftId !== context.draftContext?.draftId ||
          JSON.stringify(next.places?.map((p) => p.id)) !==
            JSON.stringify(context.places?.map((p) => p.id))
        )
          setDraft(
            next.prompt ??
              (next.place
                ? `想了解${next.place.name}，有哪些值得留意的地方？`
                : ""),
          );
        setError("");
      }
      if (next?.returnTo) setReturnTo(next.returnTo);
      else if (location.pathname !== "/assistant")
        setReturnTo(location.pathname + location.search);
      setOpened(true);
    },
    [location.pathname, location.search, context],
  );
  const resetContext = () => {
    setEntryRequest(null);
    setContext({});
    setDraft("");
    setError("");
  };
  const startNewConversation = async () => {
    if (busy || loading || sending.current) return;
    setEntryRequest(null);
    setLoading(true); setError("");
    try {
      const next = await assistantRequest<AssistantSession>("/assistant/sessions", {method:"POST",body:JSON.stringify({new_session:true})});
      if(session) rememberIntentionSession(session.id);
      rememberIntentionSession(next.id);
      newAssistantTopic();
      appStorage("local").setItem("roamsync.assistant.session.global", next.id);
      setSessions(values => ({...values,global:next}));
      setContext({}); setDraft(""); setSubmission(""); setStream(""); setAnalysis(""); setStatus("");
      setArrangement(undefined); setRevision(undefined); setRun(undefined); retryMessage.current=null;
    } catch (e) { setError(messageOf(e)); }
    finally { setLoading(false); }
  };
  const loadHistory = async (more = false) => {
    try {
      const result = await assistantRequest<{items: ConversationSummary[]; has_more: boolean}>(`/assistant/sessions?offset=${more ? history.length : 0}&limit=30`);
      setHistory(old => more ? [...old, ...result.items] : result.items); setHistoryMore(result.has_more);
    } catch (cause) { setError(messageOf(cause)); }
  };
  const activateConversation = (next: AssistantSession) => {
    const topic = next.conversation?.topic_id || `discovery-${next.id}`;
    selectAssistantTopic(topic);
    const nextScope = next.trip_id ?? "global";
    appStorage("local").setItem(`roamsync.assistant.session.${nextScope}`, next.id);
    setSessions(values => ({...values, [nextScope]: next}));
    setContext(next.trip_id ? {tripId: next.trip_id} : {});
    setDraft(""); setSubmission(""); setStream(""); setAnalysis(""); setError("");
    retryMessage.current = null;
  };
  const openDraftCandidate = async (id:string, version:number, changes?:string) => {
    if (busy || loading || sending.current) throw Error("请等当前对话处理完再打开候选。");
    setLoading(true);
    try {
      const next=await assistantRequest<AssistantSession>('/assistant/candidate-drafts/'+encodeURIComponent(id)+'/conversation?version='+version);
      if(next.candidate?.draft_id!==id || next.candidate.draft_version!==version)throw Error("这份候选已经变化，请刷新后再试。");
      activateConversation(next); setEntryRequest(null);setReturnTo(location.pathname+location.search);setOpened(true);setCandidateFocus(v=>v+1);
      if(changes)queuedQuestion.current={sessionId:next.id,text:changes};
    }finally{setLoading(false);}
  };
  const selectConversation = async (id: string) => {
    if (busy || loading || sending.current) return;
    setLoading(true);
    try { activateConversation(await assistantRequest<AssistantSession>(`/assistant/sessions/${id}`)); }
    catch (cause) { setError(messageOf(cause)); }
    finally { setLoading(false); }
  };
  const stop = async () => {
    const turn = activeTurn.current;
    if (!turn) {
      if (!session || !run || !['queued','researching','planning','validating'].includes(run.status)) return;
      const selectedScope=scope;
      try {
        const result=await assistantRequest<{status:string}>(`/assistant/sessions/${session.id}/runs/${run.id}/cancel`,{method:'POST'});
        if (currentScope.current===selectedScope) {
          if (result.status==='cancelled') setRun({...run,status:'cancelled'});
          else setRun(await assistantRequest<Run>(`/planning-runs/${run.id}`));
        }
      } catch(cause) {setError(messageOf(cause));}
      return;
    }
    setStatus("正在停止…");
    try {
      await assistantRequest(`/assistant/sessions/${turn.sessionId}/messages/${turn.messageId}/cancel`,
        {method: "POST", signal: AbortSignal.timeout(8000)});
    } catch { /* Disconnect also cancels the server request. */ }
    finally { turn.controller.abort(); }
  };
  const editQuestion = async (id: string, text: string) => {
    if (!session || !text.trim()) return;
    const original = session.id;
    if (sending.current || run && ['queued','researching','planning','validating'].includes(run.status)) await stop();
    setLoading(true); setDraft(text);
    try {
      const fork = await assistantRequest<{session: AssistantSession; topic_id: string}>(`/assistant/sessions/${original}/messages/${id}/fork`, {method:"POST"});
      activateConversation(fork.session);
      queuedQuestion.current = {sessionId: fork.session.id, text: text.trim()};
    } catch (cause) { setError(messageOf(cause)); }
    finally { setLoading(false); }
  };
  const closeAssistant = useCallback(() => { setOpened(false); setEntryRequest(null); }, []);
  const continueDiscussion = () => { setOpened(true); requestAnimationFrame(() => document.querySelector<HTMLTextAreaElement>('.travel-assistant-composer textarea')?.focus()); };

  useEffect(() => {
    if (!active || session) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    (async () => {
      if (!tripRepository.getAssistantSession)
        throw new Error("当前服务暂不支持 AI 对话，请继续浏览探索和收藏。");
      const storage = appStorage("local");
      const key = `roamsync.assistant.session.${scope}`;
      const saved = unified ? storage.getItem(key) : null;
      const requestSession = (payload: { trip_id: string | null; session_id?: string; new_session?: boolean }) =>
        assistantRequest<AssistantSession>("/assistant/sessions", {
          method: "POST", body: JSON.stringify(payload), signal: controller.signal,
        });
      const trip_id = sessionTripId ?? null;
      let next: AssistantSession | undefined;
      if (saved) {
        try {
          next = await requestSession({ session_id: saved, trip_id });
        } catch (cause) {
          if (!(cause instanceof AssistantRequestError) || ![404, 422].includes(cause.status)) throw cause;
        }
        if (cancelled) return;
        if (!next || next.trip_id !== trip_id) {
          if (storage.getItem(key) === saved) storage.removeItem(key);
          next = undefined;
        }
      }
      next ??= unified
        ? await requestSession(saved && !trip_id ? { trip_id, new_session: true } : { trip_id })
        : await tripRepository.getAssistantSession(sessionTripId);
      if (cancelled) return;
      if (next.trip_id !== (sessionTripId ?? null))
        throw new Error("会话关联的行程与当前选择不一致，请重试。");
      if (unified) storage.setItem(key, next.id);
      rememberIntentionSession(next.id);
      setSessions((values) => ({ ...values, [scope]: next }));
    })()
      .catch((cause) => {
        if (!cancelled) setError(messageOf(cause));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [active, sessionTripId, retry, scope, session, tripRepository, unified]);

  const send = async (
    routeRequest?: RouteReadRequest,
    routeMessage?: string,
    freshAttempt = false,
    placeChoice?: { question_message_id: string; place_id: string },
  ) => {
    const message = routeMessage ?? draft.trim();
    if (!message || !session || busy || loading || sending.current) return;
    sending.current = true;
    sendingScope.current = scope;
    const selectedScope = scope;
    const selectedContext = context;
    const previous = retryMessage.current;
    const retrying = !freshAttempt && previous?.scope === scope && previous.message === message;
    if (retrying) placeChoice = previous.placeChoice;
    const id =
      retrying
        ? previous.id
        : createRequestId();
    retryMessage.current = { scope, message, id, placeChoice };
    const controller = new AbortController();
    activeTurn.current = {controller, sessionId: session.id, messageId: id, message};
    const isCurrentTurn = () => currentScope.current === selectedScope &&
      currentSessionId.current === session.id && activeTurn.current?.controller === controller;
    setBusy(true);
    setError("");
    setSubmission(message);
    setCandidateUpdate(null);
    setOptimisticSubmission({scope:selectedScope,sessionId:session.id,id,message});
    setStream("");
    setStatus("正在理解你的问题…");
    setAnalysis("");
    setProgress([]);
    let committedCandidate = false;
    let committedAnswer = false;
    let previewClosed = false;
    let acceptedVersion = session.candidate;
    const bindingOf = (candidate:AssistantSession['candidate']) => candidate &&
      `${candidate.draft_id}:${candidate.draft_version}:${candidate.prepared_id}:${candidate.prepared_hash}:${candidate.presentation_hash}`;
    const acceptSnapshot = (next:AssistantSession, samePublication=false) => {
      if (!isCurrentTurn() || next.id !== session.id) return false;
      if (samePublication && committedCandidate && bindingOf(next.candidate) !== bindingOf(acceptedVersion)) return false;
      if (acceptedVersion && next.candidate?.draft_id === acceptedVersion.draft_id &&
        next.candidate.draft_version < acceptedVersion.draft_version) return false;
      acceptedVersion = next.candidate;
      receive(next);
      return true;
    };
    const answerBuffer = createStreamBuffer(delta => { if (isCurrentTurn()) setStream(value => value + delta); });
    const analysisBuffer = createStreamBuffer(delta => { if (isCurrentTurn()) setAnalysis(value => value + delta); });
    setDraft("");
    try {
      const requestContext = productAssistantContext(
        selectedContext,
        import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT,
      );
      if (placeChoice && !requestContext.context) throw new Error("当前页面未启用地点选择协议，请更新页面后重试。");
      if (requestContext.context) {
        Object.assign(requestContext.context, { place_choice: placeChoice ?? null });
        const shown = session.candidate;
        Object.assign(requestContext.context, { displayed_candidate:
          shown && !shown.trip_id ? {
            draft_id: shown.draft_id, draft_version: shown.draft_version,
            prepared_id: shown.prepared_id, prepared_hash: shown.prepared_hash,
            presentation_hash: shown.presentation_hash,
          } : null });
      }
      if (unified && requestContext.context) {
        Object.assign(requestContext.context, { prefer_flexible: true });
        if (sessionTripId) {
          if (!arrangement || arrangement.trip.id !== sessionTripId) throw new Error("请先重新读取当前安排，再提交修改。");
          Object.assign(requestContext.context, { action_target: arrangementAction(message, arrangement, id, revision) });
        }
        if (/^(?:就按这份来|就这样安排|采用这份方案|确认采用)[。！! ]*$/.test(message) && session.pending_action)
          Object.assign(requestContext.context, { preview_action_id: session.pending_action.id });
      }
      const response = await apiFetch(
        `/api/v1/assistant/sessions/${encodeURIComponent(session.id)}/messages/stream`,
        {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
          },
          body: JSON.stringify({
            message,
            message_id: id,
            ...requestContext,
            ...(context.tripId && context.selectedDayId ? {selected_day_id:context.selectedDayId} : {}),
            ...(context.tripId && context.selectedActivityId ? {selected_activity_id:context.selectedActivityId} : {}),
            ...(routeRequest && "context" in requestContext
              ? {
                  context: {
                    ...requestContext.context,
                    route_request: routeRequest,
                  },
                }
              : {}),
          }),
        },
      );
      const next = await readAssistantStream(response, (event) => {
        if (!isCurrentTurn()) return;
        if (event.type === "answer_delta")
          answerBuffer.push(event.delta);
        if (event.type === 'preview' && !previewClosed && !committedAnswer) setStream(value=>value+event.delta);
        if (event.type === "analysis_delta") analysisBuffer.push(event.delta);
        if (event.type === "status") {
          setStatus(event.message);
          if (event.stage && event.state) setProgress(steps => [...steps.filter(s=>s.stage!==event.stage).slice(-7),
            {stage:event.stage!,state:event.state!,message:event.stage==='candidate_published' && committedCandidate
              ? '候选已更新，尚未正式保存' : event.message}]);
          if (event.message === '正在更新行程候选…' && session.candidate)
            setCandidateUpdate({sessionId:session.id,binding:candidateBinding,messageId:id,notice:'正在更新行程，完成后会替换下方候选。'});
        }
        if (event.type === "reset" || event.type === 'preview_end') {
          if (event.type === 'preview_end') previewClosed = true;
          answerBuffer.reset(); analysisBuffer.reset();
          setStream(""); setAnalysis("");
          setStatus("正在核对回答…");
        }
        if (event.type === 'session_update') {
          if (!event.session.messages.some(m=>m.id===id) || !acceptSnapshot(event.session, event.phase==='answer')) return;
          if (event.phase === 'candidate') {
            committedCandidate = true;
            setProgress(steps=>[...steps.filter(s=>s.stage!=='candidate_published'),
              {stage:'candidate_published',state:'completed' as const,message:event.session.candidate?.stage==='ready'
                ? '候选已更新，尚未正式保存' : '候选已更新，仍有条件需要确认'}].slice(-8));
            setStatus('候选已更新，正在准备结果说明…');
            setCandidateUpdate(null);
          } else {
            committedAnswer = true;
            answerBuffer.reset(); analysisBuffer.reset(); setStream(''); setAnalysis('');
            setProgress(event.session.messages.find(m=>m.id===id)?.public_progress ?? []);
          }
        }
      }, {sessionId:session.id,messageId:id});
      answerBuffer.flush(); analysisBuffer.flush();
      if (!isCurrentTurn()) return;
      if (next.id !== session.id) throw new Error("返回的对话不匹配，请重新读取当前状态。");
      if (!unified && next.trip_id !== (sessionTripId ?? null))
        throw new Error("返回的会话关联发生变化，请前往行程页面确认。");
      if (!acceptSnapshot(next, true)) throw new Error('返回的候选版本已过期，请重新读取当前状态。');
      if (unified) { await refreshArrangement(); window.dispatchEvent(new Event("roamsync:intentions-changed")); }
      retryMessage.current = null;
      setCandidateUpdate(value => value?.messageId === id ? {...value,notice:next.candidate?.prepared_id !== session.candidate?.prepared_id ? '' : '这次尚未更新行程，下方仍是上一版。请根据聊天中的提示继续调整。'} : value);
    } catch (cause) {
      if (isCurrentTurn()) { answerBuffer.reset(); analysisBuffer.reset(); setStream(''); setAnalysis(''); }
      if (isCurrentTurn()) setCandidateUpdate(value => value?.messageId === id ? {...value,notice:committedCandidate ? '候选已提交；结果说明未完成。请重新读取当前状态。' : '本次连接已结束，请重新读取当前状态确认候选是否更新。'} : value);
      if (isCurrentTurn()) {
        if (controller.signal.aborted || committedCandidate || committedAnswer) {
          answerBuffer.reset(); analysisBuffer.reset();
          try {
            const restored = await assistantRequest<AssistantSession>(`/assistant/sessions/${session.id}`);
            if (isCurrentTurn() && restored.id === session.id) acceptSnapshot(restored);
          }
          catch { if (isCurrentTurn()) { setError("已停止。连接恢复后可重新读取这次对话。"); setDraft(value => value || message); } }
          retryMessage.current = null;
        } else { setError(messageOf(cause)); setDraft((value) => value || message); }
      }
    } finally {
      answerBuffer.reset(); analysisBuffer.reset();
      if (activeTurn.current?.controller === controller) {
        sending.current = false;
        sendingScope.current = null;
        setBusy(false);
        setSubmission("");
        setStream("");
        setStatus("");
        activeTurn.current = null;
      }
    }
  };
  useEffect(() => {
    const pending = queuedQuestion.current;
    if (pending && pending.sessionId === session?.id && !busy && !loading && !sending.current) {
      queuedQuestion.current = null;
      void send(undefined, pending.text, true);
    }
  }, [session?.id, busy, loading]);
  useEffect(() => {
    if (!entryRequest || !active || !session || busy || loading || sending.current) return;
    if (entryRequest.context !== context || entryRequest.scope !== scope || session.trip_id !== (context.tripId ?? null)) return;
    setEntryRequest(null);
    void send(undefined, entryRequest.text, true);
  }, [entryRequest, context, scope, session?.id, busy, loading, active]);
  const value: AssistantState = {
    continueDiscussion,
    isOpen: opened,
    returnTo,
    openAssistant,
    closeAssistant,
    context,
    resetContext,
    startNewConversation,
    history, historyMore, loadHistory, selectConversation, candidateFocus, refreshCandidate, openDraftCandidate, editQuestion, stop,
    session,
    draft,
    setDraft,
    busy,
    loading,
    error,
    submission: sendingScope.current === scope && activeTurn.current?.sessionId === session?.id ? submission
      : optimisticSubmission?.scope === scope && optimisticSubmission.sessionId === session?.id
      ? session?.messages.some(message => message.id === optimisticSubmission.id) ? "" : optimisticSubmission.message
      : sendingScope.current === scope ? submission : "",
    submissionId: optimisticSubmission?.scope === scope && optimisticSubmission.sessionId === session?.id ? optimisticSubmission.id : undefined,
    stream,
    analysis, progress, arrangement, revision, run, refreshArrangement, decidePreview, decideRevision, saveCandidate, candidateSaving, candidateInvalidated: !!candidateBinding && invalidCandidate===candidateBinding,
    candidateUpdateNotice: candidateUpdate && candidateUpdate.sessionId === session?.id && candidateUpdate.binding === candidateBinding ? candidateUpdate.notice : '',
    status,
    send,
    retrySession,
    exploreRepository,
  };
  return (
    <AssistantContext.Provider value={value}>
      {children}
      {opened && location.pathname !== "/assistant" && !(unified && location.pathname === "/") && (
        <div className="travel-assistant-overlay">
          {compact && <button
            className="travel-assistant-scrim"
            aria-label="关闭 AI 旅行助手"
            onClick={() => setOpened(false)}
          />}
          <section
            className="travel-assistant-drawer"
            role="dialog"
            aria-modal={compact ? true : undefined}
            aria-label="AI 旅行助手"
            onKeyDown={(event) => {
              if (event.key === "Escape") setOpened(false);
            }}
          >
            <AssistantConversation drawer compact={compact} />
          </section>
        </div>
      )}
    </AssistantContext.Provider>
  );
}

export function AssistantPage() {
  return (
    <main className="travel-assistant-page">
      <AssistantConversation />
    </main>
  );
}

function AssistantConversation({ drawer = false, compact = false }: { drawer?: boolean; compact?: boolean }) {
  const location = useLocation();
  const assistant = useTravelAssistant();
  const end = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const following = useRef(true);
  const scrollPosition = useRef(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  useEffect(() => {
    if (!assistant.candidateFocus) return;
    following.current = true;
    const frame = requestAnimationFrame(() => end.current?.scrollIntoView?.({ block: "nearest" }));
    return () => cancelAnimationFrame(frame);
  }, [assistant.candidateFocus]);
  const [mapChoice, setMapChoice] = useState<{ trigger: string; source?: string | null; open: boolean; focus?: MapFocus }>();
  const [previewPlace, setPreviewPlace] = useState<{ target: PlacePreviewTarget; locate?: () => void }>();
  const dockId = useId();
  const avatar = useActiveAvatar();
  const [editing, setEditing] = useState<{id: string; text: string} | null>(null);
  const { context, session, loading, busy, error, draft, closeAssistant } =
    assistant;
  const activeTopic = assistantTopic();
  const savedMessages = useMemo(() => topicMessages(session, activeTopic), [session, activeTopic]);
  const messages:AssistantSession['messages'] = assistant.submission && assistant.submissionId && !savedMessages.some(m=>m.id===assistant.submissionId)
    ? [...savedMessages, {id:assistant.submissionId,user:assistant.submission,assistant:assistant.stream}]
    : savedMessages;
  const itinerary = session?.candidate;
  const messagePlaces = useMemo(() => new Map(session?.messages.map(message => {
    const cards = messagePlaceCards(message);
    const rows = cards.filter(card => !card.selection_question &&
      (card.reason_kind === "retrieved_reference" || !message.presentation?.suppress_suggestions));
    const choices = cards.filter(card => card.selection_question);
    return [message.id, { cards, rows, points: messageMapPlaces([...rows, ...choices]) }] as const;
  }) ?? []), [session?.messages]);
  const latestMapMessage = [...savedMessages].reverse().find(message => messagePlaces.get(message.id)?.points.length);
  const candidateMap = useCandidateMapPlaces(drawer ? null : itinerary, assistant.exploreRepository);
  const candidatePoints = useMemo(() => candidateMapPoints(drawer ? null : itinerary, candidateMap.points,
    savedMessages.flatMap(message => messagePlaces.get(message.id)?.cards ?? [])),
  [drawer, itinerary, candidateMap.points, savedMessages, messagePlaces]);
  const photoCities = drawer ? [] : [
    ...(itinerary?.stops.some(stop => stop.place_ref && assistantPlaceId.test(stop.place_ref.place_id) && !stop.images?.length) ? [itinerary.city] : []),
    ...savedMessages.slice().reverse().flatMap(message => messagePlaces.get(message.id)?.rows
      .filter(card => !card.place.images?.length)
      .map(card => card.place.city) ?? []),
  ];
  const cataloguePhotos = useEditorialPlacePhotos(photoCities);
  const candidateHasMap = candidateMap.loading || candidatePoints.length > 0;
  const mapTrigger = [session?.id, latestMapMessage?.id, itinerary?.draft_id, itinerary?.draft_version].join(":");
  const currentMapChoice = mapTrigger === mapChoice?.trigger ? mapChoice : undefined;
  const latestReplyOwnsMap = latestMapMessage?.id === savedMessages.at(-1)?.id &&
    (latestMapMessage?.goal_routing?.target_runtime === "companion" ||
      latestMapMessage?.place_cards?.some(card => card.selection_question));
  const mapSource = currentMapChoice ? currentMapChoice.source
    : !candidateHasMap || latestReplyOwnsMap ? latestMapMessage?.id : undefined;
  const mapPlaces = (mapSource ? messagePlaces.get(mapSource)?.points : candidatePoints.length ? candidatePoints : latestMapMessage ? messagePlaces.get(latestMapMessage.id)?.points : undefined) ?? [];
  const mapOpen = currentMapChoice?.open ?? (!!latestMapMessage || candidateHasMap);
  const workbenchOpen = !drawer && mapOpen;
  const historyAvailable = import.meta.env.VITE_DISCOVERY_PRODUCT === "true";
  const pageReturn = location.pathname === "/assistant"
    ? (location.state as { from?: string } | null)?.from || assistant.returnTo || "/explore"
    : undefined;
  const hasContext = !!(context.place || context.tripId || context.places?.length || context.draftContext || context.discovery);
  function chooseMap(open: boolean, source = mapSource, id?: string) {
    setMapChoice(previous => ({
      trigger: mapTrigger,
      source,
      open,
      focus: id
        ? { id, request: (previous?.focus?.request ?? 0) + 1 }
        : previous?.trigger === mapTrigger && previous.source === source ? previous.focus : undefined,
    }));
  }
  function renderCandidateStop(stop: CandidatePresentation["stops"][number], timing: string) {
    const ref = stop.place_ref;
    if (drawer || !ref || !assistantPlaceId.test(ref.place_id)) return undefined;
    const initialPlace = candidateMap.details.get(ref.place_id);
    const images = approvedPhotos(stop.images ?? [], ref.place_id, ref.external_ref.provider_place_id);
    const target: PlacePreviewTarget = {
      id: ref.place_id, name: stop.name, providerPlaceId: ref.external_ref.provider_place_id, initialPlace,
      description: stop.note?.trim() || initialPlace?.experience?.summary || stop.address || undefined,
      photos: images.length ? images : initialPlace?.photos?.length ? initialPlace.photos
        : itinerary ? cataloguePhotos(itinerary.city, ref.place_id, ref.external_ref.provider_place_id) : undefined,
    };
    const locate = candidatePoints.some(point => point.id === ref.place_id)
      ? () => chooseMap(true, null, ref.place_id) : undefined;
    return <AssistantPlaceRow place={target} timing={timing} onLocate={locate}
      onPreview={() => setPreviewPlace({ target, locate })} />;
  }
  function toggleHistory() {
    setHistoryOpen(!historyOpen);
    if (!historyOpen) void assistant.loadHistory();
  }
  function beginConversation() {
    setHistoryOpen(false);
    void assistant.startNewConversation();
  }
  function addPrompt(prompt: string) {
    assistant.setDraft(draft.trim() ? `${prompt}\n${draft.trim()}` : prompt);
    composer.current?.focus();
  }
  useEffect(() => {
    if (assistant.submission && busy) {
      setHistoryOpen(false);
      following.current = true;
      requestAnimationFrame(() => end.current?.scrollIntoView?.({block:"nearest"}));
    }
  }, [assistant.submissionId, busy]);
  useEffect(() => {
    if (following.current) end.current?.scrollIntoView?.({ block: "nearest" });
  }, [session?.messages.length, messages.at(-1)?.assistant, assistant.stream, assistant.submission]);
  useEffect(() => {
    const turns = end.current?.parentElement?.querySelectorAll('.travel-assistant-turn');
    const lastTurn = turns?.item(turns.length - 1);
    if (!lastTurn || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      if (following.current) end.current?.scrollIntoView?.({block:'nearest'});
    });
    observer.observe(lastTurn);
    return () => observer.disconnect();
  }, [messages.at(-1)?.id]);
  useEffect(() => {
    if (!drawer || !compact) return;
    const previous =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const dialog = document.querySelector<HTMLElement>(
      ".travel-assistant-drawer",
    );
    dialog?.querySelector<HTMLTextAreaElement>("textarea")?.focus();
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") closeAssistant();
      if (event.key !== "Tab" || !dialog) return;
      const targets = Array.from(
        dialog.querySelectorAll<HTMLElement>(
          "a[href],button:not(:disabled),input:not(:disabled),textarea:not(:disabled),summary",
        ),
      );
      const first = targets[0];
      const last = targets.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", keydown);
    return () => {
      document.removeEventListener("keydown", keydown);
      previous?.focus();
    };
  }, [drawer, compact, closeAssistant]);
  return (<>
    {!drawer && <AssistantTopbar title={savedMessages[0]?.user} draft={draft} setDraft={assistant.setDraft}
      busy={busy || loading} canUseHistory={historyAvailable} historyOpen={historyOpen} onHistory={toggleHistory} onNew={beginConversation}
      mapId={dockId + "-map"} mapOpen={mapOpen} onMap={() => chooseMap(!mapOpen)}
      returnTo={pageReturn} />}
    <div className={drawer
      ? "travel-assistant-workspace"
      : `v6-chat-workbench${workbenchOpen ? ' has-dock' : ''}${messages.length || historyOpen ? ' has-messages' : ''}${hasContext ? ' has-context' : ''}`}>
    <div className="travel-assistant-conversation">
      {drawer && <header className="travel-assistant-header">
        <span className="travel-assistant-symbol">
          <Sparkles size={22} />
        </span>
        <div>
          <strong>AI 旅行助手</strong>
          <span>聊灵感，找去处，把旅行慢慢想清楚</span>
        </div>
        <Link
              className="travel-assistant-icon"
              to="/assistant"
              aria-label="展开完整对话"
            >
              <ArrowUpRight size={20} />
            </Link>
        <button
              className="travel-assistant-icon"
              onClick={assistant.closeAssistant}
              aria-label="关闭助手"
            >
              <X size={20} /><span className="assistant-return-label">返回浏览</span>
            </button>
      </header>}
      {(drawer || hasContext) && <div className="travel-assistant-context">
        {context.place ? (
          <>
            <MapPin size={15} />
            <span>
              正在讨论：
              <Link
                state={{ from: "/assistant" }}
                to={`/places/${encodeURIComponent(context.place.id)}`}
              >
                {context.place.name}
              </Link>{" "}
              · {context.place.city}
            </span>
          </>
        ) : (
          <>
            <Compass size={15} />
            <span>{context.tripId ? `${context.tripTitle || assistant.arrangement?.trip.title || "这趟旅行"}${context.selectedDayDate ? " · " + context.selectedDayDate : ""}${context.selectedActivityName ? " · " + context.selectedActivityName : ""}` : "自由聊 · 一起探索下一段旅程"}</span>
          </>
        )}
        {hasContext && (
          <button onClick={assistant.resetContext} disabled={busy}>
            回到自由聊
          </button>
        )}
        {drawer && historyAvailable && <>
          <button disabled={busy || loading} onClick={toggleHistory} aria-expanded={historyOpen}><History size={14}/>历史对话</button>
          <button onClick={beginConversation} disabled={busy || loading}>新对话</button>
        </>}
      </div>}
      {session?.conversation?.parent && <div className="travel-assistant-address">已编辑提问，后续回答在此继续。<button disabled={busy} onClick={() => void assistant.selectConversation(session.conversation!.parent!.session_id)}>返回原对话</button></div>}
      {context.place && (
        <div className="travel-assistant-address">
          {context.place.address} · 浏览的地点
        </div>
      )}
      {context.places?.length ? (
        <div className="travel-assistant-context">
          <MapPin size={15} />
          <span>
            正在比较 {context.places.length} 个地点：
            {context.places.map((p) => p.name).join("、")}
          </span>
        </div>
      ) : null}
      {context.discovery && (
        <div className="travel-assistant-address">
          所选区域 · {context.discovery.radius_meters / 1000} 公里内 ·
          比较已知信息，缺失信息保持未知
        </div>
      )}
      {context.draftContext && (
        <div className="travel-assistant-trip">
          正在讨论已保存草稿{" "}
          <Link to={`/drafts/${context.draftContext.draftId}`}>
            返回继续筹划 <ArrowUpRight size={13} />
          </Link>
          <small>未保存编辑请先保存；聊天不会采用方案。</small>
        </div>
      )}
      {context.tripId && (
        <div className="travel-assistant-trip">
          已关联行程{" "}
          <Link to={`/trips/${encodeURIComponent(context.tripId)}`}>
            查看已确认安排 <ArrowUpRight size={13} />
          </Link>
        </div>
      )}
      <div
        className="travel-assistant-messages"
        aria-live="polite"
        aria-busy={busy || loading}
        onScroll={event => {
          const element = event.currentTarget;
          if (element.scrollHeight - element.scrollTop - element.clientHeight < 100) following.current = true;
          else if (element.scrollTop < scrollPosition.current - 1) following.current = false;
          scrollPosition.current = element.scrollTop;
        }}
      >
      {historyOpen && <div className="assistant-history" aria-label="历史对话"><button type="button" onClick={() => setHistoryOpen(false)}>返回当前对话</button>
        {!assistant.history.length && <p>还没有其他对话。</p>}
        {assistant.history.map(item => <button key={item.id} disabled={busy || loading} aria-current={item.id === session?.id ? "true" : undefined}
          onClick={() => {void assistant.selectConversation(item.id); setHistoryOpen(false);}}>
          <strong>{item.title}</strong><small>{new Date(item.updated_at).toLocaleString("zh-CN")}{item.parent ? " · 编辑分支" : ""}</small>
        </button>)}
        {assistant.historyMore && <button onClick={() => void assistant.loadHistory(true)}>更多对话</button>}
      </div>}
        {!historyOpen && <>
        {!messages.length && !assistant.submission && <AssistantWelcome place={context.place?.name} trip={!!context.tripId}
          day={context.selectedDayDate} disabled={busy || loading} onPrompt={addPrompt} />}
        {loading && (
          <p className="travel-assistant-status" role="status">
            正在读取对话…
          </p>
        )}
        {messages.map((message) => {
          const latest = message.id === messages.at(-1)?.id;
          const replyText = companionAnswer(message.dialogue_status === "pending" ? "" : message.companion_result?.response_text || message.assistant);
          const presentedText = message.presentation?.text_blocks.map(block => block.markdown).join("\n\n") ?? replyText;
          const placeData = messagePlaces.get(message.id);
          const placeRows = drawer ? [] : placeData?.rows ?? [];
          const independentReply = message.goal_routing?.target_runtime === "companion" &&
            !message.place_cards?.some(card => card.selection_question);
          const hideBoilerplate = latest && !independentReply && !assistant.candidateInvalidated && message.status !== "cancelled" &&
            message.dialogue_status !== "failed" && message.execution_summary?.answer_status !== "failed" &&
            itineraryReceipt(presentedText, itinerary);
          return <div className="travel-assistant-turn" key={message.id} data-message-id={message.id}>
            <div className="v6-chat-user-row">
              {!drawer && <Avatar value={avatar} />}
              <div className="travel-assistant-user">
              {!drawer && <span className="v6-chat-speaker">你</span>}
              {editing?.id === message.id ? <form className="assistant-question-edit" onSubmit={event => {event.preventDefault(); const changed=editing; setEditing(null); void assistant.editQuestion(changed.id, changed.text);}}>
                <textarea aria-label="编辑提问" value={editing.text} maxLength={4000} onChange={event => setEditing({...editing,text:event.target.value})}/>
                <button type="button" onClick={() => setEditing(null)}>取消</button><button disabled={!editing.text.trim() || loading}>重新发送</button>
              </form> : <><span>{message.user}</span><button type="button" className="assistant-edit-question" aria-label="编辑此提问" disabled={loading || assistant.candidateSaving} onClick={() => setEditing({id:message.id,text:message.user})}><Pencil size={13}/></button></>}
              </div>
            </div>
            <div className="travel-assistant-reply">
              {drawer ? <Sparkles size={17} /> : <img className="v6-chat-assistant-avatar" src={mark} alt="" width={34} height={34} />}
              <div>
                {!drawer && <span className="v6-chat-speaker">RoamSync</span>}
                <div className="travel-assistant-text">
                  {busy && message.id===assistant.submissionId && <WorkProgress steps={assistant.progress}
                    active={busy && message.id===assistant.submissionId && !message.presentation && message.dialogue_status !== 'complete'}
                    pending={message.dialogue_status==='pending'} cancelled={message.status==='cancelled'}
                    failed={message.dialogue_status==='failed' || message.execution_summary?.answer_status==='failed'}/>}
                  {busy && message.id===assistant.submissionId && !message.assistant && !assistant.progress.length && <p role="status">{assistant.status || '正在准备回复…'}</p>}
                  <AssistantAnswer messageKey={`${session?.id}:${message.id}`} text={replyText}
                    search={(message.read_tools as { web_search?: AnswerSearch } | undefined)?.web_search}
                    visuals={(message.read_tools as { visuals?: AnswerVisuals } | undefined)?.visuals} presentation={message.presentation}
                    showMapInserts={drawer}
                    resolvePhotoLocation={drawer ? undefined : placeId => {
                      const point = placeData?.points.find(item => item.id === placeId);
                      if (point) return { label: point.label, locate: () => chooseMap(true, message.id, point.id) };
                    }}
                    hideBoilerplate={hideBoilerplate}>
                    {placeRows.length > 0 && <div className="assistant-place-rows">
                      {placeRows.map(card => {
                        const place = card.place;
                        const recommendation = message.companion_result?.suggestions.find(item => card.suggestion_ids.includes(item.suggestion_id));
                        const providerId = place.external_ref?.provider_place_id;
                        const approved = approvedPhotos(place.images ?? [], place.place_id, providerId);
                        const detail = candidateMap.details.get(place.place_id);
                        const initialPlace = detail && (!providerId || detail.provider_place_id === providerId) ? detail : undefined;
                        const target: PlacePreviewTarget = {
                          id: place.place_id, name: place.name, providerPlaceId: providerId, initialPlace,
                          description: recommendation?.summary?.trim() || initialPlace?.experience?.summary ||
                            place.provider_tags?.filter(Boolean).slice(0, 2).join(" · ") || place.address || place.city,
                          photos: approved.length ? approved : initialPlace?.photos?.length ? initialPlace.photos
                            : cataloguePhotos(place.city, place.place_id, providerId),
                        };
                        const locate = placeData?.points.some(point => point.id === place.place_id)
                          ? () => chooseMap(true, message.id, place.place_id) : undefined;
                        return <AssistantPlaceRow key={target.id} place={target} onLocate={locate}
                          onPreview={() => setPreviewPlace({ target, locate })}>
                          {context.place && card.reason_kind !== "retrieved_reference" && place.place_id !== context.place.id &&
                            import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT === "assistant-context-v1" &&
                            <button type="button" className="assistant-place-route" disabled={busy}
                              onClick={() => void assistant.send({ origin_place_id: context.place!.id,
                                destination_place_id: place.place_id, mode: "walk" },
                                `查询从${context.place!.name}到${place.name}的步行路线`)}>
                              从讨论地点步行去这里
                            </button>}
                        </AssistantPlaceRow>;
                      })}
                    </div>}
                    {latest && <AssistantDecisions inline foldPreview={independentReply} replyText={presentedText} renderStop={renderCandidateStop} />}
                  </AssistantAnswer>
                  {(message.execution_summary?.answer_status === "failed" ||
                    message.companion_result?.information_gaps?.some(g =>
                      g.code === "answer_incomplete" || (!message.execution_summary && g.code === "provider_unavailable"))) &&
                    ((message.read_tools as {write_result?: {reason?: string}} | undefined)?.write_result?.reason === 'candidate_binding_changed'
                      ? <button type="button" disabled={busy || loading} onClick={() => { assistant.setDraft(message.user); assistant.retrySession(); }}>重新读取候选</button>
                      : <button type="button" disabled={busy || loading} onClick={() => void assistant.send(undefined, message.user, true)}>重试回答</button>)}
                </div>
                {drawer && !message.presentation && !!message.place_cards?.some(c => c.reason_kind === "retrieved_reference") && <AssistantPlaceMap cards={message.place_cards} />}
                {!!message.place_cards?.some(c => c.selection_question || (drawer && !message.presentation?.suppress_suggestions && c.reason_kind !== "retrieved_reference")) && (
                  <div className="travel-assistant-suggestions">
                    {message.place_cards
                      .filter((card) =>
                        assistantPlaceId.test(card.place.place_id) && (card.selection_question ||
                          (drawer && !message.presentation?.suppress_suggestions && card.reason_kind !== "retrieved_reference")),
                      )
                      .map((card) => {
                        const placeChoices = message.place_cards?.filter((option) => option.selection_question) ?? [];
                        const choiceNumber = placeChoices.length > 1 && card.selection_question
                          ? placeChoices.indexOf(card) + 1 : undefined;
                        const placePath = `/places/${encodeURIComponent(card.place.place_id)}`;
                        return (
                          <span key={card.place.place_id}>
                            {card.selection_question && <button type="button" disabled={busy || loading || session?.messages.at(-1)?.id !== message.id}
                              onClick={() => void assistant.send(undefined, card.selection_question!, true, {question_message_id: message.id, place_id: card.place.place_id})}>
                              {choiceNumber ? `选择第${choiceNumber}项 ` : "选择"}{card.place.name} · {card.place.address || card.place.city}
                            </button>}
                            {choiceNumber && (!drawer && placeData?.points.some(point => point.id === card.place.place_id)
                              ? <button type="button" onClick={() => chooseMap(true, message.id, card.place.place_id)}>
                                  <MapPin size={13} />查看第{choiceNumber}项地图
                                </button>
                              : <Link state={{ from: "/assistant" }} to={`${placePath}/map`}>
                                  <MapPin size={13} />查看第{choiceNumber}项地图
                                </Link>)}
                            <PlaceCover photos={approvedPhotos(card.place.images ?? [], card.place.place_id)} />
                            <Link state={{ from: "/assistant" }} to={placePath}>
                              <MapPin size={13} />
                              {card.place.name} · {card.place.city}
                              <ArrowUpRight size={13} />
                            </Link>
                            {context.place &&
                              card.place.place_id !== context.place.id &&
                              import.meta.env.VITE_ASSISTANT_CONTEXT_CONTRACT ===
                                "assistant-context-v1" && (
                                <button
                                  disabled={busy}
                                  onClick={() =>
                                    void assistant.send(
                                      {
                                        origin_place_id: context.place!.id,
                                        destination_place_id: card.place.place_id,
                                        mode: "walk",
                                      },
                                      `查询从${context.place!.name}到${card.place.name}的步行路线`,
                                    )
                                  }
                                >
                                  从讨论地点步行去这里
                                </button>
                              )}
                          </span>
                        );
                      })}
                  </div>
                )}
                {message.read_tools?.comparison && (
                  <div className="travel-assistant-comparison" aria-label="已核实的地点比较">
                    <strong>本次选中地点的已知信息</strong>
                    <p>高德参考信息，非实时报价。缺失字段保持未知。</p>
                    {message.read_tools.comparison.items.map((item) => (
                      <article key={item.place_id}>
                        <Link state={{ from: "/assistant" }} to={`/places/${item.place_id}`}>
                          {item.name} · {item.city}
                        </Link>
                        <p>
                          {item.rating == null ? "暂无评分" : `参考评分 ${item.rating}/5`} · {" "}
                          {item.reference_cost_yuan == null
                            ? "暂无参考消费"
                            : `参考消费约 ¥${item.reference_cost_yuan}/人`}
                        </p>
                        <small>{item.address || "地址暂无"}</small>
                      </article>
                    ))}
                    {message.read_tools.comparison.missing_count > 0 && (
                      <p>有{message.read_tools.comparison.missing_count}个所选地点暂时无法核实，没有以其他地点替代。</p>
                    )}
                  </div>
                )}
                {message.read_tools?.route && (
                  <div className="travel-assistant-route" role="status">
                    {message.read_tools.route.status === "available" &&
                    message.read_tools.route.result ? (
                      <>
                        <strong>
                          高德
                          {message.read_tools.route.result.mode === "walk"
                            ? "步行"
                            : message.read_tools.route.result.mode === "transit" ? "公交" : "驾车"}
                          路线
                        </strong>
                        <p>
                          {message.read_tools.route.result.distance_meters <
                          1000
                            ? `${message.read_tools.route.result.distance_meters} 米`
                            : `${(message.read_tools.route.result.distance_meters / 1000).toFixed(1)} 公里`}{" "}
                          · 预计{" "}
                          {Math.ceil(
                            message.read_tools.route.result.duration_seconds /
                              60,
                          )}{" "}
                          分钟
                        </p>
                        <small>供应商估计用时 · 非实时导航</small>
                        {message.context?.route_request && (
                          <Link
                            state={{ from: "/assistant" }}
                            to={`/places/${encodeURIComponent(message.context.route_request.destination_place_id)}/route?origin_place_id=${encodeURIComponent(message.context.route_request.origin_place_id)}&mode=${message.context.route_request.mode}`}
                          >
                            打开路线地图 <ArrowUpRight size={13} />
                          </Link>
                        )}
                      </>
                    ) : (
                      <p>路线暂不可用，请稍后重试或在地点详情中查询路线。</p>
                    )}
                  </div>
                )}
                {message.companion_result && (
                  <CompanionThinking result={message.companion_result} />
                )}
                {message.status === "cancelled" && <p className="travel-assistant-status">已停止生成</p>}
                {!message.presentation?.suppress_suggestions && !!message.companion_result?.suggestions.length &&
                  !message.place_cards?.length && (
                    <div className="travel-assistant-suggestions">
                      {message.companion_result.suggestions
                        .slice(0, 4)
                        .map((suggestion) => (
                          <button
                            key={suggestion.suggestion_id}
                            disabled={busy}
                            onClick={() =>
                              void assistant.send(undefined, suggestionFollowup(suggestion), true)
                            }
                          >
                            {suggestion.title}
                            <ArrowUpRight size={13} />
                          </button>
                        ))}
                    </div>
                  )}
              </div>
            </div>
          </div>
        })}
        {!messages.length && <AssistantAnswer text=""><AssistantDecisions inline renderStop={renderCandidateStop} /></AssistantAnswer>}
        {error && (
          <div className="travel-assistant-error" role="alert">
            <p>{error}</p>
            {!session && (
              <button onClick={assistant.retrySession}>重新连接</button>
            )}
            {session && <button onClick={assistant.retrySession}>重新读取当前状态</button>}
            <p>
              你仍可以<Link to="/explore">继续探索</Link>，或查看
              <Link to="/favorites">我的收藏</Link>。
            </p>
          </div>
        )}
        <div ref={end} />
        </>}
      </div>
      <AssistantComposer draft={draft} onChange={assistant.setDraft} inputRef={composer}
        drawer={drawer} loading={loading} disabled={busy || !session}
        onSubmit={() => { setHistoryOpen(false); void assistant.send(); }}
        onStop={(busy && assistant.submission) || assistant.run && ['queued','researching','planning','validating'].includes(assistant.run.status)
          ? () => void assistant.stop() : undefined} />
      {!drawer && !hasContext && !workbenchOpen && !messages.length && !historyOpen && !busy && !loading &&
        <AssistantMobileInspiration onPrompt={addPrompt} />}
      {drawer && <footer className="travel-assistant-footer">
        行程可以继续调整，保存由你决定
      </footer>}
    </div>
    {!drawer && <div className="v6-chat-dock" hidden={!workbenchOpen}>
      <AssistantWorkspaceMap id={dockId + "-map"} key={session?.id} places={mapPlaces}
        loading={candidateMap.loading && !mapPlaces.length} visible={mapOpen} onClose={() => chooseMap(false)}
        focus={currentMapChoice?.focus} onFocus={id => chooseMap(true, mapSource, id)} />
    </div>}
    </div>
    {previewPlace && <PlacePreviewDialog target={previewPlace.target} repository={assistant.exploreRepository}
      onDismiss={() => setPreviewPlace(undefined)} onLocate={previewPlace.locate} returnTo={location.pathname + location.search} />}
    </>
  );
}


function messageOf(cause: unknown) {
  return cause instanceof Error
    ? cause.message
    : "助手暂时无法回答，请稍后重试。";
}
