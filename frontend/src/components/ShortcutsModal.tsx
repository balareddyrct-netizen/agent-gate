import { Keyboard, X } from "lucide-react";

interface ShortcutsModalProps {
  open: boolean;
  onClose: () => void;
}

const SHORTCUTS: Array<{ keys: string; desc: string }> = [
  { keys: "Ctrl / ⌘ + K", desc: "Open Command Palette" },
  { keys: "Ctrl / ⌘ + B", desc: "Toggle Scenarios Sidebar" },
  { keys: "← / →", desc: "Navigate between inspection tabs" },
  { keys: "Home / End", desc: "Jump to first or last tab" },
  { keys: "?", desc: "Open Keyboard Shortcuts Guide" },
  { keys: "Esc", desc: "Close active modal, menu, or inspector" },
];

export function ShortcutsModal({ open, onClose }: ShortcutsModalProps) {
  if (!open) return null;

  return (
    <div
      className="wb-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="shortcuts-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wb-modal" style={{ maxInlineSize: 440, padding: 20 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
          }}
        >
          <h2
            id="shortcuts-modal-title"
            style={{ margin: 0, fontSize: 16, display: "inline-flex", gap: 8, alignItems: "center" }}
          >
            <Keyboard size={16} aria-hidden="true" />
            <span>Keyboard Shortcuts</span>
          </h2>
          <button
            type="button"
            className="btn-ghost"
            aria-label="Close shortcuts guide"
            onClick={onClose}
          >
            <X size={15} />
          </button>
        </div>

        <div style={{ display: "grid", gap: 8 }}>
          {SHORTCUTS.map((item) => (
            <div
              key={item.keys}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 12,
                padding: "8px 10px",
                border: "1px solid var(--border)",
                borderRadius: "var(--radius-sm)",
                background: "var(--surface-1)",
              }}
            >
              <span style={{ fontSize: 13 }}>{item.desc}</span>
              <kbd className="mono kbd-chip">{item.keys}</kbd>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
