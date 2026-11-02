// Coalesce network fragments without changing or inventing answer text.
// Punctuation preferred; bounded latency prevents waiting for an entire paragraph.
export function createStreamBuffer(publish: (text: string) => void, delay = 160) {
  let pending = "";
  let timer: ReturnType<typeof setTimeout> | undefined;
  const flush = () => {
    clearTimeout(timer); timer = undefined;
    if (pending) { const value = pending; pending = ""; publish(value); }
  };
  const publishPrefix = () => {
    clearTimeout(timer); timer=undefined;
    // Keep an unfinished Markdown delimiter/structural line in the tail.
    const boundaries = [...pending.matchAll(/[，。！？；：,!?;:\n]/gu)];
    let end = boundaries.at(-1)?.index;
    end = end === undefined ? 0 : end + 1;
    if (!end && pending.length > 1 && !/[\[\]*`|]/.test(pending) && !/^\s*(?:#{1,6}\s|[-+]\s|\d+[.)、]\s)/.test(pending)) end=pending.length;
    const prefix = pending.slice(0,end);
    if ((prefix.match(/\*\*/g)?.length ?? 0) % 2 || /\[[^\]]*$/.test(prefix)) return;
    const lastLine = prefix.slice(prefix.lastIndexOf('\n')+1);
    if (/^\s*(?:#{1,6}\s|[-*+]\s|\d+[.)、]\s|\|)/.test(lastLine) && !prefix.endsWith('\n')) return;
    if (end) { pending=pending.slice(end); publish(prefix); if (pending) schedule(); }
  };
  const schedule = () => { timer ??= setTimeout(() => {timer=undefined;publishPrefix();}, delay); };
  return {
    push(delta: string) {
      pending += delta;
      if (pending.length >= 24 && /[，。！？；：,!?;:\n]/u.test(pending)) publishPrefix();
      else schedule();
    },
    flush,
    reset() { clearTimeout(timer); timer = undefined; pending = ""; },
  };
}
