import { ArrowUp, Send, Square } from "lucide-react";
import { useId, useRef, type Ref } from "react";

export function AssistantComposer({
  draft, onChange, onSubmit, onStop, inputRef, drawer, loading, disabled,
  placeholder, formLabel,
}: {
  draft: string;
  onChange: (text: string) => void;
  onSubmit: () => void;
  onStop?: () => void;
  inputRef?: Ref<HTMLTextAreaElement>;
  drawer?: boolean;
  loading?: boolean;
  disabled?: boolean;
  placeholder?: string;
  formLabel?: string;
}) {
  const inputId = useId();
  const composing = useRef(false);
  const cannotSend = loading || disabled || !draft.trim();
  function submit() {
    if (!cannotSend && !onStop) onSubmit();
  }

  return (
    <form className="travel-assistant-composer" aria-label={formLabel} onSubmit={event => {
      event.preventDefault();
      submit();
    }}>
      <label className="sr-only" htmlFor={inputId}>告诉助手你的旅行想法</label>
      <textarea
        ref={inputRef}
        id={inputId}
        value={draft}
        disabled={loading}
        onChange={event => onChange(event.target.value)}
        placeholder={placeholder ?? (drawer ? "想去哪，或有什么旅行问题？" : "告诉我你想怎么旅行…")}
        rows={drawer ? 2 : 1}
        maxLength={4000}
        onCompositionStart={() => { composing.current = true; }}
        onCompositionEnd={() => { composing.current = false; }}
        onKeyDown={event => {
          if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing && !composing.current && event.keyCode !== 229) {
            event.preventDefault();
            if (!event.repeat) submit();
          }
        }}
      />
      {onStop ? <button type="button" onClick={onStop} aria-label="停止生成"><Square size={17} /></button>
        : <button type="submit" disabled={cannotSend} aria-label="发送消息">
          {drawer ? <ArrowUp size={20} /> : <Send size={18} />}
        </button>}
    </form>
  );
}
