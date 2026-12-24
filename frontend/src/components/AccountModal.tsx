import { useEffect, useState } from "react";
import { Check, Copy, KeyRound, LogOut, Plus, Trash2, User, X } from "lucide-react";
import {
  createApiKey,
  fetchApiKeys,
  revokeApiKey,
  type AccountUser,
  type AccountWorkspace,
  type ApiKeyItem,
} from "../api/client";

interface AccountModalProps {
  open: boolean;
  user: AccountUser | null;
  workspaces: AccountWorkspace[];
  activeWorkspaceId: string;
  onClose: () => void;
  onLogin: (email: string, password: string) => Promise<void>;
  onRegister: (email: string, name: string, password: string) => Promise<void>;
  onLogout: () => Promise<void>;
  onSelectWorkspace: (wsId: string) => void;
  onCreateWorkspace: (name: string) => Promise<void>;
  onDeleteWorkspace: (wsId: string) => Promise<void>;
}

export function AccountModal({
  open,
  user,
  workspaces,
  activeWorkspaceId,
  onClose,
  onLogin,
  onRegister,
  onLogout,
  onSelectWorkspace,
  onCreateWorkspace,
  onDeleteWorkspace,
}: AccountModalProps) {
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [newWsName, setNewWsName] = useState("");
  const [apiKeys, setApiKeys] = useState<ApiKeyItem[]>([]);
  const [newKeyLabel, setNewKeyLabel] = useState("");
  const [revealedKey, setRevealedKey] = useState("");
  const [copiedKey, setCopiedKey] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open || !user) return;
    void fetchApiKeys(activeWorkspaceId || undefined)
      .then(setApiKeys)
      .catch(() => setApiKeys([]));
  }, [open, user, activeWorkspaceId]);

  if (!open) return null;

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (authMode === "login") {
        await onLogin(email, password);
      } else {
        await onRegister(email, name, password);
      }
      setPassword("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  };

  const handleCreateWs = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWsName.trim()) return;
    setError("");
    setBusy(true);
    try {
      await onCreateWorkspace(newWsName.trim());
      setNewWsName("");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create workspace");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="wb-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Account and workspaces"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wb-modal">
        <div className="wb-modal-head">
          <div>
            <h2>{user ? "Account & Workspaces" : authMode === "login" ? "Sign In" : "Create Account"}</h2>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              {user
                ? "Switch workspaces or manage your signed-in session."
                : "Sign in to sync workspaces and environments across sessions."}
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={onClose}
            aria-label="Close account modal"
          >
            <X size={16} />
          </button>
        </div>

        <div className="wb-modal-body">
          {error && <div className="error-banner">{error}</div>}

          {!user ? (
            <>
              <div style={{ display: "flex", gap: 6 }}>
                <button
                  type="button"
                  className={authMode === "login" ? "btn btn-primary" : "btn"}
                  onClick={() => {
                    setAuthMode("login");
                    setError("");
                  }}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  className={authMode === "register" ? "btn btn-primary" : "btn"}
                  onClick={() => {
                    setAuthMode("register");
                    setError("");
                  }}
                >
                  Create Account
                </button>
              </div>

              <form onSubmit={handleAuthSubmit} style={{ display: "grid", gap: 12 }}>
                {authMode === "register" && (
                  <label className="field-label">
                    NAME
                    <input
                      className="tester-input"
                      type="text"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="Sathya Reddy"
                      required
                    />
                  </label>
                )}
                <label className="field-label">
                  EMAIL
                  <input
                    className="tester-input"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    required
                  />
                </label>
                <label className="field-label">
                  PASSWORD
                  <input
                    className="tester-input"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 6 characters"
                    minLength={6}
                    required
                  />
                </label>
                <button type="submit" className="btn btn-primary" disabled={busy}>
                  <User size={14} />{" "}
                  {busy
                    ? "Please wait..."
                    : authMode === "login"
                      ? "Sign In"
                      : "Create Account"}
                </button>
              </form>
            </>
          ) : (
            <div style={{ display: "grid", gap: 16 }}>
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: 12,
                  border: "1px solid var(--border-strong)",
                  borderRadius: "var(--radius-sm)",
                  background: "var(--paper-subtle)",
                }}
              >
                <div>
                  <strong style={{ display: "block" }}>{user.name}</strong>
                  <span className="mono muted" style={{ fontSize: 12 }}>
                    {user.email} · {user.role}
                  </span>
                </div>
                <button
                  type="button"
                  className="btn"
                  disabled={busy}
                  onClick={async () => {
                    setBusy(true);
                    try {
                      await onLogout();
                      onClose();
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <LogOut size={13} /> Sign Out
                </button>
              </div>

              <div style={{ display: "grid", gap: 8 }}>
                <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
                  WORKSPACES ({workspaces.length})
                </strong>
                <div className="wb-env-list">
                  {workspaces.map((ws) => (
                    <div
                      key={ws.id}
                      className={`wb-env-item ${ws.id === activeWorkspaceId ? "is-active" : ""}`}
                    >
                      <button
                        type="button"
                        className="wb-env-select-btn"
                        onClick={() => onSelectWorkspace(ws.id)}
                      >
                        <span>{ws.name}</span>
                        <span className="mono muted" style={{ fontSize: 10 }}>
                          {ws.id === activeWorkspaceId ? "Active" : ws.id}
                        </span>
                      </button>
                      {workspaces.length > 1 && (
                        <button
                          type="button"
                          className="btn-ghost"
                          style={{ padding: 6 }}
                          aria-label={`Delete workspace ${ws.name}`}
                          onClick={() => void onDeleteWorkspace(ws.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                    </div>
                  ))}
                </div>

                <form onSubmit={handleCreateWs} style={{ display: "flex", gap: 8, marginTop: 4 }}>
                  <input
                    className="tester-input"
                    placeholder="New workspace name..."
                    value={newWsName}
                    onChange={(e) => setNewWsName(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary" disabled={busy || !newWsName.trim()}>
                    <Plus size={13} /> Create
                  </button>
                </form>
              </div>

              <div
                style={{
                  borderBlockStart: "1px solid var(--border)",
                  paddingBlockStart: 14,
                  display: "grid",
                  gap: 8,
                }}
              >
                <strong
                  className="mono"
                  style={{ fontSize: 11, letterSpacing: "0.06em", display: "inline-flex", gap: 6, alignItems: "center" }}
                >
                  <KeyRound size={12} /> CI API KEYS ({apiKeys.length})
                </strong>
                {revealedKey ? (
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 8,
                      padding: 8,
                      border: "1px solid var(--status-pass)",
                      borderRadius: "var(--radius-sm)",
                      fontSize: 11.5,
                    }}
                  >
                    <code className="mono" style={{ wordBreak: "break-all" }}>
                      {revealedKey}
                    </code>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => {
                        void navigator.clipboard?.writeText(revealedKey);
                        setCopiedKey(true);
                        window.setTimeout(() => setCopiedKey(false), 1500);
                      }}
                    >
                      {copiedKey ? <Check size={12} /> : <Copy size={12} />}
                      <span>{copiedKey ? "Copied" : "Copy"}</span>
                    </button>
                  </div>
                ) : null}
                <div className="wb-env-list">
                  {apiKeys.map((k) => (
                    <div key={k.id} className="wb-env-item" style={{ padding: "6px 10px" }}>
                      <div style={{ display: "grid", gap: 2 }}>
                        <span style={{ fontSize: 12, fontWeight: 600 }}>{k.label}</span>
                        <span className="mono muted" style={{ fontSize: 10 }}>
                          {k.key_prefix}
                        </span>
                      </div>
                      <button
                        type="button"
                        className="btn-ghost"
                        aria-label={`Revoke key ${k.label}`}
                        onClick={async () => {
                          await revokeApiKey(k.id);
                          setApiKeys((prev) => prev.filter((item) => item.id !== k.id));
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  ))}
                </div>
                <div style={{ display: "flex", gap: 8 }}>
                  <input
                    className="tester-input"
                    placeholder="Key label (e.g. github-actions-prod)"
                    value={newKeyLabel}
                    onChange={(e) => setNewKeyLabel(e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    disabled={busy || !newKeyLabel.trim()}
                    onClick={async () => {
                      const created = await createApiKey(
                        newKeyLabel.trim(),
                        activeWorkspaceId || "global"
                      );
                      setApiKeys((prev) => [...prev, created]);
                      if (created.api_key) setRevealedKey(created.api_key);
                      setNewKeyLabel("");
                    }}
                  >
                    Generate
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
