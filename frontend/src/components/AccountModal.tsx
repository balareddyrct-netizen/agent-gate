import { useEffect, useState } from "react";
import {
  Check,
  Copy,
  CreditCard,
  Download,
  KeyRound,
  LogOut,
  Plus,
  ShieldCheck,
  Trash2,
  User,
  Users,
  X,
} from "lucide-react";
import {
  createApiKey,
  createBillingCheckout,
  createBillingPortal,
  exportAuditLogsCsv,
  fetchApiKeys,
  fetchAuditLogs,
  fetchBillingStatus,
  fetchWorkspaceMembers,
  fetchWorkspaceRetention,
  pruneWorkspaceRetention,
  removeWorkspaceMember,
  revokeApiKey,
  saveWorkspaceMember,
  saveWorkspaceRetention,
  type AccountUser,
  type AccountWorkspace,
  type ApiKeyItem,
  type AuditEventItem,
  type BillingStatusResponse,
  type WorkspaceMember,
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
  const [accountTab, setAccountTab] = useState<"workspace" | "team" | "audit" | "billing">(
    "workspace"
  );
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"viewer" | "editor" | "admin">("viewer");
  const [teamMsg, setTeamMsg] = useState("");
  const [auditEvents, setAuditEvents] = useState<AuditEventItem[]>([]);
  const [retentionDays, setRetentionDays] = useState(90);
  const [auditMsg, setAuditMsg] = useState("");
  const [billingStatus, setBillingStatus] = useState<BillingStatusResponse | null>(null);
  const [billingMsg, setBillingMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!open || !user) return;
    void fetchApiKeys(activeWorkspaceId || undefined)
      .then(setApiKeys)
      .catch(() => setApiKeys([]));
    void fetchBillingStatus(activeWorkspaceId || undefined)
      .then((res) => setBillingStatus(res && res.billing_enabled ? res : null))
      .catch(() => setBillingStatus(null));
  }, [open, user, activeWorkspaceId]);

  useEffect(() => {
    if (!open || !user || !activeWorkspaceId || accountTab !== "team") return;
    setTeamMsg("");
    void fetchWorkspaceMembers(activeWorkspaceId)
      .then(setMembers)
      .catch((err: unknown) => {
        setMembers([]);
        setError(err instanceof Error ? err.message : "Could not load members");
      });
  }, [open, user, activeWorkspaceId, accountTab]);

  useEffect(() => {
    if (!open || !user || !activeWorkspaceId || accountTab !== "audit") return;
    setAuditMsg("");
    void Promise.all([
      fetchAuditLogs(activeWorkspaceId, 50),
      fetchWorkspaceRetention(activeWorkspaceId),
    ])
      .then(([events, ret]) => {
        setAuditEvents(events);
        setRetentionDays(ret.retention_days ?? 90);
      })
      .catch((err: unknown) => {
        setAuditEvents([]);
        setError(err instanceof Error ? err.message : "Could not load audit & retention settings");
      });
  }, [open, user, activeWorkspaceId, accountTab]);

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

              <div
                role="tablist"
                aria-label="Account sections"
                style={{ display: "flex", gap: 6, flexWrap: "wrap" }}
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={accountTab === "workspace"}
                  className={`btn btn-sm ${accountTab === "workspace" ? "btn-primary" : ""}`}
                  onClick={() => {
                    setAccountTab("workspace");
                    setError("");
                  }}
                >
                  Workspace &amp; Keys
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={accountTab === "team"}
                  className={`btn btn-sm ${accountTab === "team" ? "btn-primary" : ""}`}
                  onClick={() => {
                    setAccountTab("team");
                    setError("");
                  }}
                >
                  <Users size={12} /> Team &amp; Roles
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={accountTab === "audit"}
                  className={`btn btn-sm ${accountTab === "audit" ? "btn-primary" : ""}`}
                  onClick={() => {
                    setAccountTab("audit");
                    setError("");
                  }}
                >
                  <ShieldCheck size={12} /> Audit &amp; Retention
                </button>
                {billingStatus?.billing_enabled ? (
                  <button
                    type="button"
                    role="tab"
                    aria-selected={accountTab === "billing"}
                    className={`btn btn-sm ${accountTab === "billing" ? "btn-primary" : ""}`}
                    onClick={() => {
                      setAccountTab("billing");
                      setBillingMsg("");
                      setError("");
                    }}
                  >
                    <CreditCard size={12} /> Plan &amp; Usage
                  </button>
                ) : null}
              </div>

              {accountTab === "workspace" ? (
                <>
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
                </>
              ) : accountTab === "team" ? (
                <div style={{ display: "grid", gap: 12 }}>
                  <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
                    WORKSPACE MEMBERS ({members.length})
                  </strong>
                  {teamMsg ? (
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--status-pass)" }}>
                      {teamMsg}
                    </div>
                  ) : null}
                  <div className="wb-env-list">
                    {members.length === 0 ? (
                      <div className="panel-desc" style={{ padding: 10, fontSize: 12 }}>
                        No invited members yet. Invite teammates by email below.
                      </div>
                    ) : (
                      members.map((m) => (
                        <div key={m.user_id} className="wb-env-item" style={{ padding: "8px 10px" }}>
                          <div style={{ display: "grid", gap: 2 }}>
                            <span style={{ fontSize: 12, fontWeight: 600 }}>
                              {m.email || m.user_id}
                            </span>
                            <span className="mono muted" style={{ fontSize: 10 }}>
                              {m.user_id}
                            </span>
                          </div>
                          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                            <select
                              className="tester-input"
                              aria-label={`Role for ${m.email || m.user_id}`}
                              style={{ padding: "4px 6px", fontSize: 11 }}
                              value={m.role}
                              disabled={m.role === "owner"}
                              onChange={async (e) => {
                                const nextRole = e.target.value;
                                setError("");
                                try {
                                  const updated = await saveWorkspaceMember(activeWorkspaceId, {
                                    email: m.email,
                                    user_id: m.user_id,
                                    role: nextRole,
                                  });
                                  setMembers((prev) =>
                                    prev.map((item) =>
                                      item.user_id === m.user_id ? updated : item
                                    )
                                  );
                                  setTeamMsg(`Updated ${m.email || m.user_id} to ${nextRole}.`);
                                } catch (err: unknown) {
                                  setError(
                                    err instanceof Error ? err.message : "Failed to update role"
                                  );
                                }
                              }}
                            >
                              <option value="viewer">viewer</option>
                              <option value="editor">editor</option>
                              <option value="admin">admin</option>
                              <option value="owner">owner</option>
                            </select>
                            {m.role !== "owner" ? (
                              <button
                                type="button"
                                className="btn-ghost"
                                aria-label={`Remove member ${m.email || m.user_id}`}
                                onClick={async () => {
                                  setError("");
                                  try {
                                    await removeWorkspaceMember(activeWorkspaceId, m.user_id);
                                    setMembers((prev) =>
                                      prev.filter((item) => item.user_id !== m.user_id)
                                    );
                                  } catch (err: unknown) {
                                    setError(
                                      err instanceof Error ? err.message : "Failed to remove member"
                                    );
                                  }
                                }}
                              >
                                <Trash2 size={13} />
                              </button>
                            ) : null}
                          </div>
                        </div>
                      ))
                    )}
                  </div>

                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!inviteEmail.trim() || !activeWorkspaceId) return;
                      setError("");
                      setTeamMsg("");
                      setBusy(true);
                      try {
                        const created = await saveWorkspaceMember(activeWorkspaceId, {
                          email: inviteEmail.trim(),
                          role: inviteRole,
                        });
                        setMembers((prev) => [
                          ...prev.filter((item) => item.user_id !== created.user_id),
                          created,
                        ]);
                        setTeamMsg(`Invited ${created.email} as ${created.role}.`);
                        setInviteEmail("");
                      } catch (err: unknown) {
                        setError(err instanceof Error ? err.message : "Failed to invite member");
                      } finally {
                        setBusy(false);
                      }
                    }}
                    style={{ display: "flex", gap: 8, flexWrap: "wrap" }}
                  >
                    <input
                      className="tester-input"
                      type="email"
                      required
                      style={{ flex: 1, minInlineSize: 180 }}
                      placeholder="teammate@company.com"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                    />
                    <select
                      className="tester-input"
                      aria-label="Invite role"
                      style={{ width: 105 }}
                      value={inviteRole}
                      onChange={(e) =>
                        setInviteRole(e.target.value as "viewer" | "editor" | "admin")
                      }
                    >
                      <option value="viewer">viewer</option>
                      <option value="editor">editor</option>
                      <option value="admin">admin</option>
                    </select>
                    <button
                      type="submit"
                      className="btn btn-primary btn-sm"
                      disabled={busy || !inviteEmail.trim()}
                    >
                      <Plus size={12} /> Invite
                    </button>
                  </form>
                </div>
              ) : accountTab === "audit" ? (
                <div style={{ display: "grid", gap: 12 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: 8,
                      flexWrap: "wrap",
                    }}
                  >
                    <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
                      DATA RETENTION
                    </strong>
                    <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                      <select
                        className="tester-input"
                        aria-label="Retention days"
                        style={{ width: 115, padding: "4px 6px", fontSize: 11 }}
                        value={retentionDays}
                        onChange={(e) => setRetentionDays(Number(e.target.value))}
                      >
                        <option value={30}>30 days</option>
                        <option value={90}>90 days</option>
                        <option value={180}>180 days</option>
                        <option value={365}>365 days</option>
                      </select>
                      <button
                        type="button"
                        className="btn btn-sm btn-primary"
                        disabled={busy || !activeWorkspaceId}
                        onClick={async () => {
                          setError("");
                          setAuditMsg("");
                          setBusy(true);
                          try {
                            const saved = await saveWorkspaceRetention(
                              activeWorkspaceId,
                              retentionDays
                            );
                            setRetentionDays(saved.retention_days);
                            setAuditMsg(`Retention policy saved (${saved.retention_days} days).`);
                          } catch (err: unknown) {
                            setError(
                              err instanceof Error ? err.message : "Failed to save retention policy"
                            );
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busy || !activeWorkspaceId}
                        onClick={async () => {
                          setError("");
                          setAuditMsg("");
                          setBusy(true);
                          try {
                            const res = await pruneWorkspaceRetention(activeWorkspaceId);
                            setAuditMsg(
                              `Pruned ${res.history_deleted ?? 0} runs and ${res.audit_deleted ?? 0} audit entries.`
                            );
                          } catch (err: unknown) {
                            setError(err instanceof Error ? err.message : "Failed to prune records");
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Prune Now
                      </button>
                    </div>
                  </div>

                  {auditMsg ? (
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--status-pass)" }}>
                      {auditMsg}
                    </div>
                  ) : null}

                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <strong className="mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
                      AUDIT LOG ({auditEvents.length})
                    </strong>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={async () => {
                        setError("");
                        try {
                          const csv = await exportAuditLogsCsv(activeWorkspaceId || undefined);
                          const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
                          const url = URL.createObjectURL(blob);
                          const a = document.createElement("a");
                          a.href = url;
                          a.download = "agentgate-audit.csv";
                          a.click();
                          URL.revokeObjectURL(url);
                        } catch (err: unknown) {
                          setError(err instanceof Error ? err.message : "Export failed");
                        }
                      }}
                    >
                      <Download size={12} /> Export CSV
                    </button>
                  </div>

                  <div className="wb-env-list" style={{ maxBlockSize: 220, overflowY: "auto" }}>
                    {auditEvents.length === 0 ? (
                      <div className="panel-desc" style={{ padding: 10, fontSize: 12 }}>
                        No audit events recorded for this workspace yet.
                      </div>
                    ) : (
                      auditEvents.map((ev) => (
                        <div key={ev.id} className="wb-env-item" style={{ padding: "7px 10px" }}>
                          <div style={{ display: "grid", gap: 2 }}>
                            <span className="mono" style={{ fontSize: 11.5, fontWeight: 600 }}>
                              {ev.action}
                            </span>
                            <span className="mono muted" style={{ fontSize: 10 }}>
                              {ev.actor_id} · {ev.target || "—"}
                            </span>
                          </div>
                          <span className="mono muted" style={{ fontSize: 10 }}>
                            {ev.timestamp.slice(0, 19).replace("T", " ")}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              ) : billingStatus ? (
                <div style={{ display: "grid", gap: 14 }}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      padding: 12,
                      border: "1px solid var(--border-strong)",
                      borderRadius: "var(--radius-sm)",
                      background: "var(--paper-subtle)",
                    }}
                  >
                    <div>
                      <strong style={{ display: "block", textTransform: "uppercase" }}>
                        {billingStatus.subscription.plan} Plan
                      </strong>
                      <span className="mono muted" style={{ fontSize: 11 }}>
                        Status: {billingStatus.subscription.status} · Period:{" "}
                        {billingStatus.usage.period}
                      </span>
                    </div>
                    {billingStatus.subscription.stripe_customer_id ? (
                      <button
                        type="button"
                        className="btn btn-sm"
                        disabled={busy}
                        onClick={async () => {
                          setError("");
                          setBusy(true);
                          try {
                            const portal = await createBillingPortal(activeWorkspaceId || "global");
                            setBillingMsg(`Portal ready: ${portal.url}`);
                            window.location.assign(portal.url);
                          } catch (err: unknown) {
                            setError(err instanceof Error ? err.message : "Could not open portal");
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Manage Billing
                      </button>
                    ) : null}
                  </div>

                  {billingMsg ? (
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--status-pass)" }}>
                      {billingMsg}
                    </div>
                  ) : null}

                  <div style={{ display: "grid", gap: 6 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                      <strong className="mono" style={{ fontSize: 11 }}>
                        MONTHLY RUNS
                      </strong>
                      <span className="mono" style={{ fontVariantNumeric: "tabular-nums" }}>
                        {billingStatus.usage.runs_used}
                        {billingStatus.usage.runs_limit !== null
                          ? ` / ${billingStatus.usage.runs_limit}`
                          : " / Unlimited"}
                      </span>
                    </div>
                    <div
                      role="progressbar"
                      aria-label="Monthly run quota"
                      aria-valuenow={billingStatus.usage.runs_used}
                      aria-valuemin={0}
                      aria-valuemax={billingStatus.usage.runs_limit ?? Math.max(billingStatus.usage.runs_used, 1)}
                      style={{
                        blockSize: 8,
                        borderRadius: 99,
                        background: "var(--border)",
                        overflow: "hidden",
                      }}
                    >
                      <div
                        style={{
                          blockSize: "100%",
                          inlineSize:
                            billingStatus.usage.runs_limit !== null && billingStatus.usage.runs_limit > 0
                              ? `${Math.min(
                                  100,
                                  Math.round(
                                    (billingStatus.usage.runs_used / billingStatus.usage.runs_limit) *
                                      100
                                  )
                                )}%`
                              : "12%",
                          background: "var(--ink)",
                          transition: "inline-size 180ms var(--ease-standard)",
                        }}
                      />
                    </div>
                  </div>

                  <div style={{ display: "grid", gap: 8 }}>
                    {billingStatus.plans
                      .filter((p) => p.id !== billingStatus.subscription.plan && p.id !== "free")
                      .map((plan) => (
                        <div
                          key={plan.id}
                          className="wb-env-item"
                          style={{ padding: "10px 12px", alignItems: "center" }}
                        >
                          <div style={{ display: "grid", gap: 2 }}>
                            <strong style={{ fontSize: 12.5 }}>
                              {plan.name}
                              {plan.monthly_price_usd !== null
                                ? ` · $${plan.monthly_price_usd}/mo`
                                : " · Custom"}
                            </strong>
                            <span className="muted" style={{ fontSize: 11 }}>
                              {plan.features.slice(0, 2).join(" · ")}
                            </span>
                          </div>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            disabled={busy || !billingStatus.stripe_configured}
                            onClick={async () => {
                              setError("");
                              setBusy(true);
                              try {
                                const session = await createBillingCheckout(
                                  activeWorkspaceId || "global",
                                  plan.id as "pro" | "enterprise"
                                );
                                setBillingMsg(`Redirecting to checkout (${session.id})...`);
                                window.location.assign(session.url);
                              } catch (err: unknown) {
                                setError(
                                  err instanceof Error ? err.message : "Could not start checkout"
                                );
                              } finally {
                                setBusy(false);
                              }
                            }}
                          >
                            Upgrade
                          </button>
                        </div>
                      ))}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
