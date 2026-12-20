import { useState } from "react";
import { Eye, EyeOff, Plus, Trash2, X } from "lucide-react";
import { makeId, type EnvVariable, type WorkbenchEnv } from "../utils/workbench";

interface EnvironmentsModalProps {
  open: boolean;
  envs: WorkbenchEnv[];
  activeEnvId: string;
  onClose: () => void;
  onSaveEnvs: (nextEnvs: WorkbenchEnv[], nextActiveId: string) => void;
}

export function EnvironmentsModal({
  open,
  envs,
  activeEnvId,
  onClose,
  onSaveEnvs,
}: EnvironmentsModalProps) {
  const [selectedId, setSelectedId] = useState<string>(activeEnvId || envs[0]?.id || "");
  const [revealed, setRevealed] = useState<Record<number, boolean>>({});

  if (!open) return null;

  const selected = envs.find((e) => e.id === selectedId) ?? envs[0] ?? null;

  const addEnv = () => {
    const newEnv: WorkbenchEnv = {
      id: makeId("env"),
      name: `Environment ${envs.length + 1}`,
      variables: [
        { key: "base_url", value: "https://agent-gate-3jdd.onrender.com" },
        { key: "order_id", value: "ORD-1042" },
      ],
    };
    const next = [...envs, newEnv];
    setSelectedId(newEnv.id);
    onSaveEnvs(next, newEnv.id);
  };

  const deleteEnv = (id: string) => {
    const next = envs.filter((e) => e.id !== id);
    const nextActive = activeEnvId === id ? (next[0]?.id ?? "") : activeEnvId;
    setSelectedId(next[0]?.id ?? "");
    onSaveEnvs(next, nextActive);
  };

  const updateSelected = (patch: Partial<WorkbenchEnv>) => {
    if (!selected) return;
    const next = envs.map((e) => (e.id === selected.id ? { ...e, ...patch } : e));
    onSaveEnvs(next, activeEnvId);
  };

  const updateVar = (idx: number, patch: Partial<EnvVariable>) => {
    if (!selected) return;
    const vars = selected.variables.map((v, i) => (i === idx ? { ...v, ...patch } : v));
    updateSelected({ variables: vars });
  };

  const addVar = () => {
    if (!selected) return;
    updateSelected({ variables: [...selected.variables, { key: "", value: "", secret: false }] });
  };

  const removeVar = (idx: number) => {
    if (!selected) return;
    updateSelected({ variables: selected.variables.filter((_, i) => i !== idx) });
  };

  return (
    <div
      className="wb-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Manage environments"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="wb-modal wb-modal-wide">
        <div className="wb-modal-head">
          <div>
            <h2>Environments &amp; Variables</h2>
            <p className="muted" style={{ margin: "4px 0 0", fontSize: 12 }}>
              Use <code className="mono">{"{{variable_name}}"}</code> inside prompts, URLs, headers,
              or bearer tokens.
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost"
            onClick={onClose}
            aria-label="Close environments modal"
          >
            <X size={16} />
          </button>
        </div>

        <div className="wb-env-layout">
          <div className="wb-env-sidebar">
            <button type="button" className="btn-primary" onClick={addEnv}>
              <Plus size={14} /> New Environment
            </button>
            <div className="wb-env-list">
              {envs.map((env) => (
                <div
                  key={env.id}
                  className={`wb-env-item ${selected?.id === env.id ? "is-active" : ""}`}
                >
                  <button
                    type="button"
                    className="wb-env-select-btn"
                    onClick={() => setSelectedId(env.id)}
                  >
                    <span>{env.name}</span>
                    <span className="muted mono" style={{ fontSize: 10 }}>
                      {env.variables.length} vars
                    </span>
                  </button>
                  {envs.length > 1 && (
                    <button
                      type="button"
                      className="btn-ghost"
                      style={{ padding: 4 }}
                      onClick={() => deleteEnv(env.id)}
                      aria-label={`Delete ${env.name}`}
                    >
                      <Trash2 size={12} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="wb-env-editor">
            {!selected ? (
              <div className="empty-state">
                <p className="muted">Create an environment to define reusable variables.</p>
              </div>
            ) : (
              <>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input
                    className="tester-input"
                    value={selected.name}
                    onChange={(e) => updateSelected({ name: e.target.value })}
                    aria-label="Environment name"
                  />
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={() => onSaveEnvs(envs, selected.id)}
                  >
                    {activeEnvId === selected.id ? "Active" : "Set Active"}
                  </button>
                </div>

                <div className="wb-kv-table">
                  <div className="wb-kv-head">
                    <span>VARIABLE</span>
                    <span>VALUE</span>
                    <span>SECRET</span>
                    <span />
                  </div>
                  {selected.variables.map((v, idx) => (
                    <div key={idx} className="wb-kv-row">
                      <input
                        className="tester-input"
                        placeholder="key"
                        value={v.key}
                        onChange={(e) => updateVar(idx, { key: e.target.value })}
                      />
                      <div style={{ display: "flex", gap: 4 }}>
                        <input
                          className="tester-input"
                          type={v.secret && !revealed[idx] ? "password" : "text"}
                          placeholder="value"
                          value={v.value}
                          onChange={(e) => updateVar(idx, { value: e.target.value })}
                        />
                        {v.secret && (
                          <button
                            type="button"
                            className="btn-ghost"
                            style={{ padding: "4px 6px" }}
                            onClick={() => setRevealed((r) => ({ ...r, [idx]: !r[idx] }))}
                            aria-label="Toggle secret visibility"
                          >
                            {revealed[idx] ? <EyeOff size={12} /> : <Eye size={12} />}
                          </button>
                        )}
                      </div>
                      <label className="wb-secret-check">
                        <input
                          type="checkbox"
                          checked={Boolean(v.secret)}
                          onChange={(e) => updateVar(idx, { secret: e.target.checked })}
                        />
                        hide
                      </label>
                      <button
                        type="button"
                        className="btn-ghost"
                        style={{ padding: 4 }}
                        onClick={() => removeVar(idx)}
                        aria-label="Remove variable"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  ))}
                </div>

                <button
                  type="button"
                  className="btn-ghost"
                  style={{ justifySelf: "start" }}
                  onClick={addVar}
                >
                  <Plus size={13} /> Add Variable
                </button>
              </>
            )}
          </div>
        </div>

        <div className="wb-modal-foot">
          <button type="button" className="btn-primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
