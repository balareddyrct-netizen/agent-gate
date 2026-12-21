import { useState } from "react";
import { HelpCircle, Send, X } from "lucide-react";
import { sendAssistantMessage } from "../api/client";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  meta?: string;
}

interface HelpDrawerProps {
  open: boolean;
  onClose: () => void;
}

const QUICK_PROMPTS = [
  "Explain my last run",
  "Generate scenario YAML",
  "List installed plugins",
  "How do I set up GitHub CI?",
  "How do I connect Neon or OpenRouter?",
];

export function HelpDrawer({ open, onClose }: HelpDrawerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      content:
        "Hi! Ask me anything about AgentGate Studio — explain failing assertions, generate scenario YAML, connect multi-agent workflows, create plugins, or configure OpenRouter/Neon.",
      meta: "builtin",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [modeLabel, setModeLabel] = useState("BUILT-IN");

  if (!open) return null;

  const submitQuery = async (text: string) => {
    const clean = text.trim();
    if (!clean || busy) return;
    const nextHistory = [...messages, { role: "user" as const, content: clean }];
    setMessages(nextHistory);
    setInput("");
    setBusy(true);
    try {
      const res = await sendAssistantMessage(
        clean,
        nextHistory.slice(-8).map((m) => ({ role: m.role, content: m.content }))
      );
      setModeLabel(res.mode.toUpperCase());
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: res.reply,
          meta: res.fallback_reason
            ? `${res.mode} · ${res.model} (fallback: ${res.fallback_reason})`
            : `${res.mode} · ${res.model}`,
        },
      ]);
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
            err instanceof Error
              ? `Could not reach assistant: ${err.message}`
              : "Could not reach assistant.",
          meta: "error",
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="help-drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="AgentGate AI Help Bar"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <aside className="help-drawer">
        <div className="help-drawer-head">
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <HelpCircle size={17} aria-hidden="true" />
            <div>
              <strong style={{ display: "block", fontSize: 14 }}>Ask AgentGate AI</strong>
              <span className="mono muted" style={{ fontSize: 10 }}>
                MODE: {modeLabel}
              </span>
            </div>
          </div>
          <button
            type="button"
            className="btn-ghost"
            aria-label="Close help drawer"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        </div>

        <div className="help-chips">
          {QUICK_PROMPTS.map((q) => (
            <button
              key={q}
              type="button"
              className="btn help-chip"
              disabled={busy}
              onClick={() => void submitQuery(q)}
            >
              {q}
            </button>
          ))}
        </div>

        <div className="help-messages">
          {messages.map((m, idx) => (
            <div key={idx} className={`help-bubble ${m.role === "user" ? "is-user" : "is-bot"}`}>
              <pre className="help-bubble-text">{m.content}</pre>
              {m.meta && (
                <span className="mono muted" style={{ fontSize: 10 }}>
                  {m.meta}
                </span>
              )}
            </div>
          ))}
          {busy && (
            <div className="help-bubble is-bot">
              <span className="mono muted" style={{ fontSize: 11 }}>
                Thinking...
              </span>
            </div>
          )}
        </div>

        <form
          className="help-input-row"
          onSubmit={(e) => {
            e.preventDefault();
            void submitQuery(input);
          }}
        >
          <textarea
            className="tester-input"
            rows={2}
            placeholder="Ask a question... (Enter to send)"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void submitQuery(input);
              }
            }}
          />
          <button
            type="submit"
            className="btn btn-primary"
            disabled={busy || !input.trim()}
            aria-label="Send question"
          >
            <Send size={14} />
          </button>
        </form>
      </aside>
    </div>
  );
}
