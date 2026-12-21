import { useEffect, useState } from "react";
import { Check, Copy, HelpCircle, Send, Trash2, X } from "lucide-react";
import { sendAssistantMessage } from "../api/client";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

interface HelpDrawerProps {
  open: boolean;
  onClose: () => void;
}

const STORAGE_KEY = "agentgate.help_drawer.history.v1";

const WELCOME_MSG: ChatMessage = {
  role: "assistant",
  content:
    "Hi! Ask me anything about AgentGate Studio — explain failing assertions, generate scenario YAML, connect multi-agent workflows, create plugins, or configure your workspace.",
};

const QUICK_PROMPTS = [
  "Explain my last run",
  "Generate scenario YAML",
  "List installed plugins",
  "How do I set up GitHub CI?",
  "How do I connect Neon or OpenRouter?",
];

function loadInitialMessages(): ChatMessage[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [WELCOME_MSG];
    const parsed = JSON.parse(raw) as ChatMessage[];
    return Array.isArray(parsed) && parsed.length > 0 ? parsed : [WELCOME_MSG];
  } catch {
    return [WELCOME_MSG];
  }
}

function FormattedMessage({
  text,
  onCopy,
  copiedKey,
  msgIdx,
}: {
  text: string;
  onCopy: (key: string, value: string) => void;
  copiedKey: string | null;
  msgIdx: number;
}) {
  const parts = text.split(/(```[\s\S]*?```)/g);
  return (
    <div style={{ display: "grid", gap: 6 }}>
      {parts.map((part, idx) => {
        if (part.startsWith("```") && part.endsWith("```")) {
          const inner = part.slice(3, -3);
          const firstNl = inner.indexOf("\n");
          const lang = firstNl >= 0 ? inner.slice(0, firstNl).trim() : "";
          const code = firstNl >= 0 ? inner.slice(firstNl + 1).trimEnd() : inner.trim();
          const key = `${msgIdx}-${idx}`;
          return (
            <div
              key={key}
              style={{
                border: "1px solid var(--border-strong)",
                borderRadius: 4,
                overflow: "hidden",
                background: "var(--paper)",
                color: "var(--ink)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "3px 8px",
                  borderBlockEnd: "1px solid var(--border)",
                  fontSize: 10,
                }}
                className="mono"
              >
                <span>{lang || "code"}</span>
                <button
                  type="button"
                  className="btn-ghost"
                  style={{ padding: "2px 6px", fontSize: 10 }}
                  onClick={() => onCopy(key, code)}
                >
                  {copiedKey === key ? <Check size={10} /> : <Copy size={10} />}
                  <span>{copiedKey === key ? "Copied" : "Copy"}</span>
                </button>
              </div>
              <pre
                className="mono"
                style={{
                  margin: 0,
                  padding: 8,
                  fontSize: 11,
                  overflowX: "auto",
                  whiteSpace: "pre",
                }}
              >
                {code}
              </pre>
            </div>
          );
        }
        const trimmed = part.trim();
        if (!trimmed) return null;
        return (
          <pre key={`${msgIdx}-${idx}`} className="help-bubble-text">
            {trimmed}
          </pre>
        );
      })}
    </div>
  );
}

export function HelpDrawer({ open, onClose }: HelpDrawerProps) {
  const [messages, setMessages] = useState<ChatMessage[]>(loadInitialMessages);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(messages.slice(-24)));
    } catch {
      // Ignore storage quota errors.
    }
  }, [messages]);

  if (!open) return null;

  const handleCopy = (key: string, value: string) => {
    void navigator.clipboard?.writeText(value);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1500);
  };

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
      setMessages((prev) => [...prev, { role: "assistant", content: res.reply }]);
    } catch (err: unknown) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content:
            err instanceof Error
              ? `Could not reach assistant: ${err.message}`
              : "Could not reach assistant.",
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
                ONLINE
              </span>
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <button
              type="button"
              className="btn-ghost"
              aria-label="Clear chat"
              title="Clear chat"
              onClick={() => setMessages([WELCOME_MSG])}
            >
              <Trash2 size={14} />
            </button>
            <button
              type="button"
              className="btn-ghost"
              aria-label="Close help drawer"
              onClick={onClose}
            >
              <X size={16} />
            </button>
          </div>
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
              <FormattedMessage
                text={m.content}
                onCopy={handleCopy}
                copiedKey={copiedKey}
                msgIdx={idx}
              />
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
