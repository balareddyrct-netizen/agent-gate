import { useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  Command,
  Contrast,
  Database,
  Eye,
  EyeOff,
  FileJson,
  Globe,
  HelpCircle,
  History,
  Keyboard,
  Lock,
  MoreHorizontal,
  PanelLeft,
  Pencil,
  Play,
  Plus,
  Puzzle,
  Send,
  Shield,
  SlidersHorizontal,
  Terminal,
  Trash2,
  Upload,
  User,
  X,
} from "lucide-react";
import {
  AuthRequiredError,
  createWorkspace,
  deleteCustomScenario,
  deleteStudioAgent,
  deleteStudioModel,
  deleteStudioWorkflow,
  deleteWorkspace,
  deleteWorkspaceEnv,
  executeScenarios,
  exportStandaloneHtml,
  fetchAuthMe,
  fetchHistory,
  fetchPublicRun,
  fetchScenarioYaml,
  fetchWorkspace,
  fetchWorkspaceEnvs,
  getStoredAuthToken,
  loadHistoryRun,
  loginAccount,
  logoutAccount,
  registerAccount,
  runAdhocTest,
  saveBaselineFromReport,
  saveCustomScenario,
  saveStudioAgent,
  saveStudioModel,
  saveStudioWorkflow,
  saveWorkspaceEnv,
  setStoredAuthToken,
  testStudioModel,
  type AccountUser,
  type AccountWorkspace,
  type AdhocTestPayload,
} from "./api/client";
import { AccountModal } from "./components/AccountModal";
import { AssertionsView } from "./components/AssertionsView";
import { BaselineAndYamlView } from "./components/BaselineAndYamlView";
import { BuildStudioView } from "./components/BuildStudioView";
import { CommandPalette, type CommandItem } from "./components/CommandPalette";
import { DatasetsView } from "./components/DatasetsView";
import { DiffCompareView } from "./components/DiffCompareView";
import { EnvironmentsModal } from "./components/EnvironmentsModal";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HelpDrawer } from "./components/HelpDrawer";
import { HistoryView } from "./components/HistoryView";
import { ImportModal } from "./components/ImportModal";
import { LoginPage } from "./components/LoginPage";
import { PluginsView } from "./components/PluginsView";
import { ScenarioBuilderModal } from "./components/ScenarioBuilderModal";
import { SecurityPackView } from "./components/SecurityPackView";
import { ShortcutsModal } from "./components/ShortcutsModal";
import { ShowcasePage } from "./components/ShowcasePage";
import { StatusBadge } from "./components/StatusBadge";
import {
  TestAgentView,
  type IncomingWorkbenchRequest,
  type PreselectedTarget,
} from "./components/TestAgentView";
import { TraceWaterfallView } from "./components/TraceWaterfallView";
import {
  loadCollections,
  loadEnvs,
  persistCollections,
  persistEnvs,
  targetBadgeLabel,
  type Collection,
  type RequestTabState,
  type SavedRequest,
  type WorkbenchEnv,
} from "./utils/workbench";
import type {
  AgentDefinition,
  CacheMode,
  CustomScenarioRecord,
  HistoryEntry,
  ModelConnection,
  ScenarioReport,
  SuiteReport,
  WorkflowDefinition,
  WorkspaceSnapshot,
} from "./types/agentgate";

type AppMode = "build" | "test";
type TabId =
  | "tester"
  | "assertions"
  | "trace"
  | "security"
  | "plugins"
  | "datasets"
  | "baseline"
  | "history";

type AppPage = "app" | "showcase" | "login";

function readInitialPage(): AppPage {
  if (typeof window === "undefined") return "showcase";
  const hash = window.location.hash || "";
  if (hash.startsWith("#/app") || hash.startsWith("#/trace/")) return "app";
  if (hash.startsWith("#/login")) return "login";
  if (hash.startsWith("#/showcase")) return "showcase";
  // Returning authenticated users go straight to the app; new visitors hit the live demo!
  return getStoredAuthToken() ? "app" : "showcase";
}

export function App() {
  const [page, setPage] = useState<AppPage>(() => readInitialPage());
  const [appMode, setAppMode] = useState<AppMode>("test");
  const [workspace, setWorkspace] = useState<WorkspaceSnapshot | null>(null);
  const [report, setReport] = useState<SuiteReport | null>(null);
  const [studioModels, setStudioModels] = useState<ModelConnection[]>([]);
  const [studioAgents, setStudioAgents] = useState<AgentDefinition[]>([]);
  const [studioWorkflows, setStudioWorkflows] = useState<WorkflowDefinition[]>([]);
  const [preselectedTarget, setPreselectedTarget] = useState<PreselectedTarget | null>(null);
  const [collections, setCollections] = useState<Collection[]>(() => loadCollections());
  const [envs, setEnvs] = useState<WorkbenchEnv[]>(() => loadEnvs());
  const [activeEnvId, setActiveEnvId] = useState<string>(() => loadEnvs()[0]?.id ?? "");
  const [importOpen, setImportOpen] = useState<boolean>(false);
  const [envsOpen, setEnvsOpen] = useState<boolean>(false);
  const [accountOpen, setAccountOpen] = useState<boolean>(false);
  const [helpOpen, setHelpOpen] = useState<boolean>(false);
  const [cmdkOpen, setCmdkOpen] = useState<boolean>(false);
  const [shortcutsOpen, setShortcutsOpen] = useState<boolean>(false);
  const [moreMenuOpen, setMoreMenuOpen] = useState<boolean>(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [sidebarWidth, setSidebarWidth] = useState<number>(() => {
    if (typeof window === "undefined") return 310;
    const saved = Number(window.localStorage.getItem("agentgate_sidebar_w") || "310");
    return Number.isFinite(saved) ? Math.min(420, Math.max(240, saved)) : 310;
  });
  const [builderOpen, setBuilderOpen] = useState<boolean>(false);
  const [editingScenario, setEditingScenario] = useState<CustomScenarioRecord | null>(null);
  const [builderInitialYaml, setBuilderInitialYaml] = useState<string>("");
  const [currentUser, setCurrentUser] = useState<AccountUser | null>(null);
  const [accountWorkspaces, setAccountWorkspaces] = useState<AccountWorkspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string>("");
  const [incomingRequest, setIncomingRequest] = useState<IncomingWorkbenchRequest | null>(null);
  const [selectedScenarioName, setSelectedScenarioName] = useState<string>("");
  const [scenarioFilter, setScenarioFilter] = useState<string>("");
  const [activeTab, setActiveTab] = useState<TabId>("assertions");
  const [polarity, setPolarity] = useState<"light" | "dark">("light");
  const [runsOverride, setRunsOverride] = useState<string>("");
  const [cacheMode, setCacheMode] = useState<CacheMode>("auto");
  const [isRunning, setIsRunning] = useState<boolean>(false);
  const [savingBaseline, setSavingBaseline] = useState<boolean>(false);
  const [loadingRunId, setLoadingRunId] = useState<string | null>(null);
  const [historyEntries, setHistoryEntries] = useState<HistoryEntry[]>([]);
  const [authNeeded, setAuthNeeded] = useState<boolean>(false);
  const [authTokenInput, setAuthTokenInput] = useState<string>("");
  const [showAuthToken, setShowAuthToken] = useState<boolean>(false);
  const [statusNote, setStatusNote] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");

  const [yamlDialogTitle, setYamlDialogTitle] = useState<string>("");
  const [yamlDialogBody, setYamlDialogBody] = useState<string>("");
  const yamlDialogRef = useRef<HTMLDialogElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    document.documentElement.dataset.polarity = polarity;
  }, [polarity]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const typing =
        target?.tagName === "INPUT" ||
        target?.tagName === "TEXTAREA" ||
        target?.tagName === "SELECT" ||
        target?.isContentEditable;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdkOpen((open) => !open);
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setSidebarCollapsed((prev) => !prev);
      } else if (e.key === "?" && !typing && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        setShortcutsOpen((open) => !open);
      } else if (e.key === "Escape") {
        setMoreMenuOpen(false);
        setShortcutsOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!statusNote) return;
    const t = window.setTimeout(() => setStatusNote(""), 4500);
    return () => window.clearTimeout(t);
  }, [statusNote]);

  const navigatePage = useCallback((next: AppPage) => {
    setPage(next);
    if (typeof window !== "undefined") {
      window.location.hash = next === "app" ? "#/app" : `#/${next}`;
    }
  }, []);

  useEffect(() => {
    if (typeof window === "undefined") return;
    // Handle OAuth2 callback redirect: /#/app?session=ag_...
    const hash = window.location.hash || "";
    if (hash.startsWith("#/trace/")) {
      const runId = decodeURIComponent(hash.slice("#/trace/".length).split("?")[0] || "");
      if (runId) {
        void fetchPublicRun(runId)
          .then((res) => {
            setReport(res.report);
            setSelectedScenarioName(res.report.scenarios[0]?.scenario_name ?? "");
            setActiveTab("trace");
            setStatusNote(`Loaded shared trace ${runId}`);
          })
          .catch(() => {
            setErrorMsg(`Shared trace '${runId}' not found.`);
          });
      }
    }
    const qIdx = hash.indexOf("?");
    if (qIdx >= 0) {
      const params = new URLSearchParams(hash.slice(qIdx + 1));
      const sessionToken = params.get("session");
      if (sessionToken && sessionToken.startsWith("ag_")) {
        setStoredAuthToken(sessionToken);
        window.history.replaceState(null, "", "#/app");
        setPage("app");
      }
    }
    const onHash = () => setPage(readInitialPage());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const loadWorkspaceSnapshot = useCallback(async () => {
    try {
      const snap = await fetchWorkspace();
      setAuthNeeded(false);
      setWorkspace(snap);
      setHistoryEntries(snap.history ?? []);
      setStudioModels(snap.studio_models ?? []);
      setStudioAgents(snap.studio_agents ?? []);
      setStudioWorkflows(snap.studio_workflows ?? []);
      if (snap.latest_report) {
        setReport(snap.latest_report);
        setSelectedScenarioName((prev) => prev || snap.latest_report?.scenarios[0]?.scenario_name || "");
      } else if (snap.scenarios.length > 0) {
        setSelectedScenarioName((prev) => prev || snap.scenarios[0].name);
      }
      setErrorMsg("");
    } catch (err: unknown) {
      if (err instanceof AuthRequiredError) {
        setAuthNeeded(true);
        return;
      }
      setErrorMsg(err instanceof Error ? err.message : "Failed to load workspace");
    }
  }, []);

  useEffect(() => {
    void loadWorkspaceSnapshot();
  }, [loadWorkspaceSnapshot]);

  const syncServerWorkspaceEnvs = useCallback(async (wsId: string) => {
    if (!wsId) return;
    try {
      const serverEnvs = await fetchWorkspaceEnvs(wsId);
      if (serverEnvs.length > 0) {
        const mapped: WorkbenchEnv[] = serverEnvs.map((se) => ({
          id: se.id,
          name: se.name,
          variables: se.variables,
        }));
        setEnvs(mapped);
        setActiveEnvId((prev) => (mapped.some((e) => e.id === prev) ? prev : mapped[0].id));
      }
    } catch {
      // Keep local environments if server env fetch fails.
    }
  }, []);

  useEffect(() => {
    if (authNeeded || !workspace) return;
    if (!getStoredAuthToken().startsWith("ag_")) return;
    void (async () => {
      try {
        const me = await fetchAuthMe();
        if (me.user) {
          setCurrentUser(me.user);
          setAccountWorkspaces(me.workspaces);
          if (me.workspaces.length > 0) {
            const firstWsId = me.workspaces[0].id;
            setActiveWorkspaceId((prev) => prev || firstWsId);
            await syncServerWorkspaceEnvs(firstWsId);
          }
        }
      } catch {
        // Optional session check — ignore when not signed into an account.
      }
    })();
  }, [authNeeded, workspace, syncServerWorkspaceEnvs]);

  const filteredScenarios = (workspace?.scenarios ?? []).filter(
    (s) =>
      !scenarioFilter.trim() ||
      s.name.toLowerCase().includes(scenarioFilter.trim().toLowerCase()) ||
      s.description.toLowerCase().includes(scenarioFilter.trim().toLowerCase())
  );

  const selectedMeta =
    workspace?.scenarios.find((s) => s.name === selectedScenarioName) ??
    workspace?.scenarios[0] ??
    null;

  const activeScenarioReport: ScenarioReport | null =
    report?.scenarios.find((s) => s.scenario_name === selectedScenarioName) ??
    report?.scenarios[0] ??
    null;

  const handleRun = async (paths?: string[]) => {
    setErrorMsg("");
    setStatusNote("");
    setIsRunning(true);
    try {
      const parsedRuns = runsOverride.trim() ? Number.parseInt(runsOverride.trim(), 10) : undefined;
      const nextReport = await executeScenarios({
        scenario_paths: paths,
        runs: parsedRuns && Number.isFinite(parsedRuns) && parsedRuns > 0 ? parsedRuns : undefined,
        cache_mode: cacheMode,
      });
      setReport(nextReport);
      if (nextReport.scenarios.length > 0) {
        const keepCurrent = nextReport.scenarios.some(
          (s) => s.scenario_name === selectedScenarioName
        );
        if (!keepCurrent) {
          setSelectedScenarioName(nextReport.scenarios[0].scenario_name);
        }
      }
      setStatusNote(
        `Completed ${nextReport.total_runs} runs across ${nextReport.total_scenarios} scenario(s).`
      );
      try {
        const hist = await fetchHistory();
        setHistoryEntries(hist.runs);
      } catch {
        // non-fatal history refresh failure
      }
    } catch (err: unknown) {
      if (err instanceof AuthRequiredError) {
        setAuthNeeded(true);
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Execution failed");
      }
    } finally {
      setIsRunning(false);
    }
  };

  const handleAdhocTest = async (payload: AdhocTestPayload) => {
    setErrorMsg("");
    setStatusNote("");
    setIsRunning(true);
    try {
      const nextReport = await runAdhocTest(payload);
      setReport(nextReport);
      if (nextReport.scenarios[0]) {
        setSelectedScenarioName(nextReport.scenarios[0].scenario_name);
      }
      setStatusNote(
        `Completed test "${payload.name}" (${nextReport.total_runs} runs, ${nextReport.passed ? "PASSED" : "FAILED"
        }).`
      );
      try {
        const hist = await fetchHistory();
        setHistoryEntries(hist.runs);
      } catch {
        // non-fatal history refresh failure
      }
    } catch (err: unknown) {
      if (err instanceof AuthRequiredError) {
        setAuthNeeded(true);
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Test execution failed");
      }
    } finally {
      setIsRunning(false);
    }
  };

  const handleLoadHistoryRun = async (runId: string) => {
    setLoadingRunId(runId);
    setErrorMsg("");
    try {
      const loaded = await loadHistoryRun(runId);
      setReport(loaded);
      if (loaded.scenarios[0]) {
        setSelectedScenarioName(loaded.scenarios[0].scenario_name);
      }
      setStatusNote(`Loaded historical run ${runId}`);
    } catch (err: unknown) {
      if (err instanceof AuthRequiredError) {
        setAuthNeeded(true);
      } else {
        setErrorMsg(err instanceof Error ? err.message : "Failed to load historical run");
      }
    } finally {
      setLoadingRunId(null);
    }
  };

  const handleSaveStudioModel = async (model: Partial<ModelConnection>) => {
    setErrorMsg("");
    const saved = await saveStudioModel(model);
    setStudioModels((prev) => {
      const idx = prev.findIndex((m) => m.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    return saved;
  };

  const handleDeleteStudioModel = async (modelId: string) => {
    setErrorMsg("");
    await deleteStudioModel(modelId);
    setStudioModels((prev) => prev.filter((m) => m.id !== modelId));
  };

  const handleSaveStudioAgent = async (agent: Partial<AgentDefinition>) => {
    setErrorMsg("");
    const saved = await saveStudioAgent(agent);
    setStudioAgents((prev) => {
      const idx = prev.findIndex((a) => a.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    return saved;
  };

  const handleDeleteStudioAgent = async (agentId: string) => {
    setErrorMsg("");
    await deleteStudioAgent(agentId);
    setStudioAgents((prev) => prev.filter((a) => a.id !== agentId));
  };

  const handleSaveStudioWorkflow = async (wf: Partial<WorkflowDefinition>) => {
    setErrorMsg("");
    const saved = await saveStudioWorkflow(wf);
    setStudioWorkflows((prev) => {
      const idx = prev.findIndex((w) => w.id === saved.id);
      if (idx >= 0) {
        const next = [...prev];
        next[idx] = saved;
        return next;
      }
      return [...prev, saved];
    });
    return saved;
  };

  const handleDeleteStudioWorkflow = async (wfId: string) => {
    setErrorMsg("");
    await deleteStudioWorkflow(wfId);
    setStudioWorkflows((prev) => prev.filter((w) => w.id !== wfId));
  };

  const handleSendToTest = (
    kind: "studio_agent" | "studio_workflow",
    id: string,
    name: string
  ) => {
    setPreselectedTarget({ kind, id, name });
    setAppMode("test");
    setActiveTab("tester");
  };

  const handleUnlockSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setStoredAuthToken(authTokenInput.trim());
    await loadWorkspaceSnapshot();
  };

  const handleInspectYaml = async (path: string) => {
    setErrorMsg("");
    try {
      const res = await fetchScenarioYaml(path);
      setYamlDialogTitle(res.path);
      setYamlDialogBody(res.content);
      yamlDialogRef.current?.showModal();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load YAML");
    }
  };

  const handleSaveBaseline = async () => {
    if (!report) return;
    setSavingBaseline(true);
    setErrorMsg("");
    try {
      const res = await saveBaselineFromReport(report);
      setStatusNote(`Baseline saved to ${res.path}`);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save baseline");
    } finally {
      setSavingBaseline(false);
    }
  };

  const handleExportHtml = async () => {
    if (!report) return;
    setErrorMsg("");
    try {
      const htmlText = await exportStandaloneHtml(report);
      const blob = new Blob([htmlText], { type: "text/html;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "agentgate-report.html";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to export HTML report");
    }
  };

  const handleImportJsonFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text) as SuiteReport;
      if (!Array.isArray(parsed.scenarios)) {
        throw new Error("Invalid AgentGate JSON report: missing scenarios array");
      }
      setReport(parsed);
      if (parsed.scenarios[0]) {
        setSelectedScenarioName(parsed.scenarios[0].scenario_name);
      }
      setErrorMsg("");
      setStatusNote(`Imported report ${file.name}`);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to parse JSON report");
    } finally {
      event.target.value = "";
    }
  };

  const overallPassRate = report && report.total_runs > 0
    ? Math.round(
      (report.scenarios.reduce((acc, s) => acc + s.passed_runs, 0) / report.total_runs) * 100
    )
    : null;

  if (page === "showcase") {
    return (
      <ShowcasePage
        polarity={polarity}
        signedInName={currentUser ? currentUser.name.split(" ")[0] : null}
        onTogglePolarity={() => setPolarity((p) => (p === "light" ? "dark" : "light"))}
        onOpenApp={() => navigatePage("app")}
        onOpenLogin={() => navigatePage("login")}
      />
    );
  }

  if (page === "login") {
    return (
      <LoginPage
        onAuthenticated={(session) => {
          setStoredAuthToken(session.token);
          setCurrentUser(session.user);
          setAccountWorkspaces(session.workspaces);
          const firstWsId = session.workspaces[0]?.id ?? "";
          setActiveWorkspaceId(firstWsId);
          if (firstWsId) void syncServerWorkspaceEnvs(firstWsId);
          setAuthNeeded(false);
          setStatusNote(`Signed in as ${session.user.name}.`);
          navigatePage("app");
          void loadWorkspaceSnapshot();
        }}
        onBackToShowcase={() => navigatePage("showcase")}
        onSkipToApp={() => navigatePage("app")}
      />
    );
  }

  return (
    <ErrorBoundary>
      <div
        className="app-shell"
        data-mode={appMode}
        data-sidebar-collapsed={sidebarCollapsed ? "true" : "false"}
        style={
          appMode === "test" && !sidebarCollapsed
            ? { gridTemplateColumns: `${sidebarWidth}px minmax(0, 1fr)` }
            : undefined
        }
      >
        <header className="top-bar">
          <div className="top-bar-group">
            <div className="brand">
              <div className="brand-mark" aria-hidden="true">
                <Shield size={17} strokeWidth={2.2} />
              </div>
              <div>
                <h1>AgentGate</h1>
                <div className="brand-meta">
                  {workspace ? `${workspace.project} • v${workspace.version}` : "Control Plane"}
                </div>
              </div>
            </div>

            <span className="top-bar-divider" aria-hidden="true" />

            <div className="mode-switch" role="group" aria-label="Workspace mode">
              <button
                type="button"
                className="mode-switch-btn"
                aria-pressed={appMode === "build"}
                onClick={() => setAppMode("build")}
              >
                BUILD
              </button>
              <button
                type="button"
                className="mode-switch-btn"
                aria-pressed={appMode === "test"}
                onClick={() => setAppMode("test")}
              >
                TEST
              </button>
            </div>
          </div>

          <div className="top-actions">
            <input
              ref={fileInputRef}
              type="file"
              accept=".json,application/json"
              hidden
              onChange={handleImportJsonFile}
            />
            {currentUser && accountWorkspaces.length > 0 ? (
              <select
                aria-label="Active workspace"
                className="wb-env-select"
                value={activeWorkspaceId}
                onChange={(e) => {
                  if (e.target.value === "__manage_ws__") {
                    setAccountOpen(true);
                    return;
                  }
                  setActiveWorkspaceId(e.target.value);
                  void syncServerWorkspaceEnvs(e.target.value);
                }}
              >
                {accountWorkspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    WS: {ws.name}
                  </option>
                ))}
                <option value="__manage_ws__">+ Manage Workspaces...</option>
              </select>
            ) : null}
            <select
              aria-label="Active environment"
              className="wb-env-select"
              value={activeEnvId}
              onChange={(e) => {
                if (e.target.value === "__manage__") {
                  setEnvsOpen(true);
                  return;
                }
                setActiveEnvId(e.target.value);
              }}
            >
              <option value="">No Env</option>
              {envs.map((env) => (
                <option key={env.id} value={env.id}>
                  {env.name}
                </option>
              ))}
              <option value="__manage__">+ Manage Envs...</option>
            </select>
            <button
              type="button"
              className="btn btn-rail btn-sm"
              onClick={() => setCmdkOpen(true)}
              aria-label="Open command palette"
              title="Command Palette (Ctrl+K)"
            >
              <Command size={13} aria-hidden="true" />
              <span className="mono" style={{ fontSize: 11 }}>K</span>
            </button>
            <button
              type="button"
              className="btn btn-rail btn-sm"
              onClick={() => setHelpOpen(true)}
            >
              <HelpCircle size={13} aria-hidden="true" />
              <span>Ask AI</span>
            </button>
            {appMode === "test" ? (
              <button
                type="button"
                className="btn btn-rail btn-icon"
                onClick={() => setSidebarCollapsed((c) => !c)}
                aria-label="Toggle sidebar"
                title="Toggle sidebar (Ctrl+B)"
              >
                <PanelLeft size={14} aria-hidden="true" />
              </button>
            ) : null}
            <button
              type="button"
              className="btn btn-rail btn-icon"
              onClick={() => setPolarity((p) => (p === "light" ? "dark" : "light"))}
              aria-label={polarity === "light" ? "Obsidian Mode" : "Paper Mode"}
              title={polarity === "light" ? "Switch to Obsidian Mode" : "Switch to Paper Mode"}
            >
              <Contrast size={14} aria-hidden="true" />
            </button>
            <div className="topbar-menu-wrap">
              <button
                type="button"
                className="btn btn-rail btn-icon"
                aria-label="More utilities"
                aria-expanded={moreMenuOpen}
                title="More utilities"
                onClick={() => setMoreMenuOpen((o) => !o)}
              >
                <MoreHorizontal size={14} aria-hidden="true" />
              </button>
              {moreMenuOpen ? (
                <div className="topbar-menu-popover" role="menu">
                  <button
                    type="button"
                    role="menuitem"
                    className="topbar-menu-item"
                    onClick={() => {
                      setMoreMenuOpen(false);
                      setImportOpen(true);
                    }}
                  >
                    <Upload size={14} /> <span>Import cURL / JSON</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className="topbar-menu-item"
                    onClick={() => {
                      setMoreMenuOpen(false);
                      navigatePage("showcase");
                    }}
                  >
                    <Globe size={14} /> <span>Showcase Website</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className="topbar-menu-item"
                    onClick={() => {
                      setMoreMenuOpen(false);
                      setShortcutsOpen(true);
                    }}
                  >
                    <Keyboard size={14} /> <span>Keyboard Shortcuts (?)</span>
                  </button>
                </div>
              ) : null}
            </div>
            <button
              type="button"
              className="btn btn-rail btn-sm"
              onClick={() => (currentUser ? setAccountOpen(true) : navigatePage("login"))}
            >
              <User size={13} aria-hidden="true" />
              <span>{currentUser ? currentUser.name.split(" ")[0] : "Sign In"}</span>
            </button>
            <button
              type="button"
              className="btn btn-rail-primary btn-sm"
              disabled={isRunning || !workspace?.scenarios.length}
              onClick={() => handleRun()}
            >
              <Play size={13} aria-hidden="true" />
              <span>{isRunning ? "Running..." : "Run All"}</span>
            </button>
          </div>
        </header>

        <aside className="sidebar-rail" aria-label="Scenario navigation and runner settings">
          <div
            className="sidebar-resizer"
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize sidebar"
            onMouseDown={(downEvt) => {
              downEvt.preventDefault();
              const startX = downEvt.clientX;
              const startW = sidebarWidth;
              const onMove = (moveEvt: MouseEvent) => {
                const next = Math.min(420, Math.max(240, startW + (moveEvt.clientX - startX)));
                setSidebarWidth(next);
                try {
                  window.localStorage.setItem("agentgate_sidebar_w", String(next));
                } catch {
                  // Ignore storage errors
                }
              };
              const onUp = () => {
                window.removeEventListener("mousemove", onMove);
                window.removeEventListener("mouseup", onUp);
              };
              window.addEventListener("mousemove", onMove);
              window.addEventListener("mouseup", onUp);
            }}
          />
          <section className="rail-control-box" aria-label="Run configuration">
            <h2 className="rail-section-title" style={{ marginBottom: 0 }}>
              Execution Controls
            </h2>
            <div className="field-group">
              <label htmlFor="runs-override" className="field-label">
                Runs Override (optional)
              </label>
              <input
                id="runs-override"
                className="rail-input"
                type="number"
                min={1}
                max={1000}
                placeholder="Use scenario default"
                value={runsOverride}
                onChange={(e) => setRunsOverride(e.target.value)}
              />
            </div>
            <div className="field-group">
              <label htmlFor="cache-mode-select" className="field-label">
                Tool Replay Cache
              </label>
              <select
                id="cache-mode-select"
                className="rail-select"
                value={cacheMode}
                onChange={(e) => setCacheMode(e.target.value as CacheMode)}
              >
                <option value="auto">auto (replay if cached)</option>
                <option value="record">record (refresh cache)</option>
                <option value="replay">replay (strict offline)</option>
                <option value="off">off (live tools always)</option>
              </select>
            </div>
            {selectedMeta ? (
              <button
                type="button"
                className="btn btn-rail-primary"
                disabled={isRunning}
                onClick={() => handleRun([selectedMeta.path])}
                style={{ justifyContent: "center" }}
              >
                <Play size={14} aria-hidden="true" />
                <span>Run Selected Scenario</span>
              </button>
            ) : null}
          </section>

          <section aria-label="Saved request collections">
            <h2 className="rail-section-title">
              Collections ({collections.reduce((sum, c) => sum + c.requests.length, 0)})
            </h2>
            {collections.map((col) => (
              <div key={col.id} className="wb-col-group">
                <div className="wb-col-title">{col.name}</div>
                <ul className="scenario-list">
                  {col.requests.map((req) => (
                    <li key={req.id}>
                      <button
                        type="button"
                        className="scenario-item wb-col-item"
                        onClick={() => {
                          setAppMode("test");
                          setActiveTab("tester");
                          setIncomingRequest({
                            nonce: Date.now(),
                            request: { ...req, savedId: req.id, collectionId: col.id },
                          });
                        }}
                      >
                        <span className="wb-method-pill wb-method-pill-rail">
                          {targetBadgeLabel(req.targetType)}
                        </span>
                        <span className="wb-col-req-name">{req.name}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>

          <section aria-label="Discovered scenarios">
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 6,
                marginBottom: 8,
              }}
            >
              <h2 className="rail-section-title" style={{ margin: 0 }}>
                Scenarios ({filteredScenarios.length})
              </h2>
              <button
                type="button"
                className="btn btn-sm"
                style={{ padding: "3px 8px", fontSize: 11 }}
                onClick={() => {
                  setEditingScenario(null);
                  setBuilderInitialYaml("");
                  setBuilderOpen(true);
                }}
              >
                <Plus size={12} aria-hidden="true" />
                <span>New</span>
              </button>
            </div>
            <div role="search" style={{ display: "block", marginBottom: "10px" }}>
              <input
                type="search"
                aria-label="Filter scenarios"
                className="rail-input"
                placeholder="Filter scenarios..."
                value={scenarioFilter}
                onChange={(e) => setScenarioFilter(e.target.value)}
              />
            </div>
            <ul className="scenario-list">
              {filteredScenarios.map((item) => {
                const rep = report?.scenarios.find((s) => s.scenario_name === item.name);
                const isSelected = item.name === selectedScenarioName;
                return (
                  <li key={item.path}>
                    <button
                      type="button"
                      className="scenario-item"
                      aria-current={isSelected ? "true" : undefined}
                      onClick={() => setSelectedScenarioName(item.name)}
                    >
                      <div className="scenario-item-top">
                        <span className="scenario-item-name">{item.name}</span>
                        {rep ? (
                          <span className="mono" style={{ fontSize: "11px", fontWeight: 700 }}>
                            {rep.passed ? "PASS" : "FAIL"}
                          </span>
                        ) : null}
                      </div>
                      <div className="scenario-item-meta">
                        <span>{item.runs} runs</span>
                        <span>{item.assertion_count} rules</span>
                        {item.injection_count > 0 ? (
                          <span>{item.injection_count} inj</span>
                        ) : null}
                        {item.source === "custom" && item.id ? (
                          <>
                            <span
                              className="badge badge-replayed"
                              style={{ fontSize: 9, padding: "1px 4px" }}
                            >
                              CUSTOM
                            </span>
                            <span
                              role="button"
                              tabIndex={0}
                              aria-label={`Edit ${item.name}`}
                              title="Edit scenario"
                              style={{ display: "inline-flex", marginLeft: "auto" }}
                              onClick={(e) => {
                                e.stopPropagation();
                                const found = workspace?.custom_scenarios?.find(
                                  (c) => c.id === item.id
                                );
                                if (found) {
                                  setEditingScenario(found);
                                  setBuilderInitialYaml("");
                                  setBuilderOpen(true);
                                }
                              }}
                              onKeyDown={(e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  e.stopPropagation();
                                  const found = workspace?.custom_scenarios?.find(
                                    (c) => c.id === item.id
                                  );
                                  if (found) {
                                    setEditingScenario(found);
                                    setBuilderInitialYaml("");
                                    setBuilderOpen(true);
                                  }
                                }
                              }}
                            >
                              <Pencil size={11} />
                            </span>
                            <span
                              role="button"
                              tabIndex={0}
                              aria-label={`Delete ${item.name}`}
                              title="Delete scenario"
                              style={{ display: "inline-flex" }}
                              onClick={async (e) => {
                                e.stopPropagation();
                                try {
                                  await deleteCustomScenario(item.id!);
                                  setStatusNote(`Deleted scenario "${item.name}".`);
                                  await loadWorkspaceSnapshot();
                                } catch (err: unknown) {
                                  setErrorMsg(
                                    err instanceof Error ? err.message : "Delete failed"
                                  );
                                }
                              }}
                              onKeyDown={async (e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  e.stopPropagation();
                                  await deleteCustomScenario(item.id!);
                                  await loadWorkspaceSnapshot();
                                }
                              }}
                            >
                              <Trash2 size={11} />
                            </span>
                          </>
                        ) : null}
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>
        </aside>

        <main className="main-workspace">
          {authNeeded ? (
            <section className="panel-card" aria-labelledby="auth-heading">
              <div className="panel-header">
                <div>
                  <h2 id="auth-heading">
                    <Lock size={16} aria-hidden="true" style={{ verticalAlign: "text-bottom" }} />{" "}
                    Authentication Required
                  </h2>
                  <p className="panel-desc">
                    This AgentGate deployment requires a bearer token configured via{" "}
                    <code>AGENTGATE_UI_TOKEN</code>.
                  </p>
                </div>
              </div>
              <form onSubmit={handleUnlockSubmit} style={{ display: "grid", gap: "12px", maxWidth: "420px" }}>
                <div className="field-group">
                  <label htmlFor="auth-token-input" className="field-label" style={{ color: "var(--ink)" }}>
                    Bearer Token
                  </label>
                  <div style={{ display: "flex", gap: "8px" }}>
                    <input
                      id="auth-token-input"
                      name="token"
                      type={showAuthToken ? "text" : "password"}
                      autoComplete="current-password"
                      required
                      value={authTokenInput}
                      onChange={(e) => setAuthTokenInput(e.target.value)}
                      style={{
                        flex: 1,
                        padding: "8px 10px",
                        borderRadius: "var(--radius-sm)",
                        border: "1px solid var(--border-strong)",
                        background: "var(--paper)",
                        color: "var(--ink)",
                        fontFamily: "var(--font-mono)",
                        fontSize: "13px",
                      }}
                    />
                    <button
                      type="button"
                      className="btn"
                      aria-pressed={showAuthToken}
                      aria-label={showAuthToken ? "Hide token" : "Show token"}
                      onClick={() => setShowAuthToken((prev) => !prev)}
                    >
                      {showAuthToken ? <EyeOff size={15} aria-hidden="true" /> : <Eye size={15} aria-hidden="true" />}
                    </button>
                  </div>
                </div>
                <div>
                  <button type="submit" className="btn btn-primary">
                    Unlock Console
                  </button>
                </div>
              </form>
            </section>
          ) : null}

          {errorMsg ? (
            <div className="error-banner" role="alert">
              <span>
                <strong>Error:</strong> {errorMsg}
              </span>
              <button
                type="button"
                className="btn"
                aria-label="Dismiss error"
                onClick={() => setErrorMsg("")}
              >
                <X size={14} aria-hidden="true" />
              </button>
            </div>
          ) : null}

          {appMode === "build" ? (
            <BuildStudioView
              tools={workspace?.studio_tools ?? []}
              models={studioModels}
              agents={studioAgents}
              workflows={studioWorkflows}
              onSaveModel={handleSaveStudioModel}
              onDeleteModel={handleDeleteStudioModel}
              onTestModel={testStudioModel}
              onSaveAgent={handleSaveStudioAgent}
              onDeleteAgent={handleDeleteStudioAgent}
              onSaveWorkflow={handleSaveStudioWorkflow}
              onDeleteWorkflow={handleDeleteStudioWorkflow}
              onSendToTest={handleSendToTest}
            />
          ) : (
            <>
              <section className="kpi-grid" aria-label="Gate summary metrics">
                <div className="kpi-card">
                  <span className="kpi-label">Gate Status</span>
                  <div style={{ paddingBlock: "4px" }}>
                    {report ? (
                      <StatusBadge
                        variant={report.passed ? "pass" : "fail"}
                        label={report.passed ? "GATE PASSED" : "GATE FAILED"}
                      />
                    ) : (
                      <span className="kpi-value">&mdash;</span>
                    )}
                  </div>
                  <span className="kpi-sub">
                    {report
                      ? `${report.passed_scenarios}/${report.total_scenarios} scenarios passed`
                      : "Ready to execute"}
                  </span>
                </div>

                <div className="kpi-card">
                  <span className="kpi-label">Total Executions</span>
                  <span className="kpi-value">{report ? report.total_runs : 0}</span>
                  <span className="kpi-sub">
                    {overallPassRate !== null ? `${overallPassRate}% overall pass rate` : "No runs yet"}
                  </span>
                </div>

                <div className="kpi-card">
                  <span className="kpi-label">Total Cost (USD)</span>
                  <span className="kpi-value">
                    {report ? `$${report.total_cost_usd.toFixed(5)}` : "$0.00000"}
                  </span>
                  <span className="kpi-sub">
                    {activeScenarioReport
                      ? `Active mean: $${activeScenarioReport.mean_cost_usd.toFixed(5)}`
                      : "Model pricing table"}
                  </span>
                </div>

                <div className="kpi-card">
                  <span className="kpi-label">p95 Latency</span>
                  <span className="kpi-value">
                    {activeScenarioReport ? `${activeScenarioReport.p95_latency_ms.toFixed(1)}ms` : "—"}
                  </span>
                  <span className="kpi-sub">
                    {activeScenarioReport
                      ? `p50: ${activeScenarioReport.p50_latency_ms.toFixed(1)}ms`
                      : "Select a scenario"}
                  </span>
                </div>
              </section>

              <div className="tabs-header">
                <div
                  className="tablist"
                  role="tablist"
                  aria-label="AgentGate inspection views"
                  onKeyDown={(e) => {
                    const order: TabId[] = [
                      "tester",
                      "assertions",
                      "trace",
                      "security",
                      "plugins",
                      "datasets",
                      "baseline",
                      "history",
                    ];
                    const idx = order.indexOf(activeTab);
                    let nextIdx = -1;
                    if (e.key === "ArrowRight") nextIdx = (idx + 1) % order.length;
                    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + order.length) % order.length;
                    else if (e.key === "Home") nextIdx = 0;
                    else if (e.key === "End") nextIdx = order.length - 1;
                    if (nextIdx >= 0) {
                      e.preventDefault();
                      setActiveTab(order[nextIdx]);
                      const btns = e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]');
                      btns[nextIdx]?.focus();
                    }
                  }}
                >
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "tester" ? 0 : -1}
                    aria-selected={activeTab === "tester"}
                    onClick={() => setActiveTab("tester")}
                  >
                    <Send size={14} aria-hidden="true" />
                    <span>Test Agent</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "assertions" ? 0 : -1}
                    aria-selected={activeTab === "assertions"}
                    onClick={() => setActiveTab("assertions")}
                  >
                    <SlidersHorizontal size={14} aria-hidden="true" />
                    <span>Assertions & Evidence</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "trace" ? 0 : -1}
                    aria-selected={activeTab === "trace"}
                    onClick={() => setActiveTab("trace")}
                  >
                    <Activity size={14} aria-hidden="true" />
                    <span>Trace & OTel Spans</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "security" ? 0 : -1}
                    aria-selected={activeTab === "security"}
                    onClick={() => setActiveTab("security")}
                  >
                    <Shield size={14} aria-hidden="true" />
                    <span>Injection Pack ({workspace?.injection_pack.length ?? 0})</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "plugins" ? 0 : -1}
                    aria-selected={activeTab === "plugins"}
                    onClick={() => setActiveTab("plugins")}
                  >
                    <Puzzle size={14} aria-hidden="true" />
                    <span>Plugins ({workspace?.plugins?.length ?? 0})</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "datasets" ? 0 : -1}
                    aria-selected={activeTab === "datasets"}
                    onClick={() => setActiveTab("datasets")}
                  >
                    <Database size={14} aria-hidden="true" />
                    <span>Datasets</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "baseline" ? 0 : -1}
                    aria-selected={activeTab === "baseline"}
                    onClick={() => setActiveTab("baseline")}
                  >
                    <FileJson size={14} aria-hidden="true" />
                    <span>Baseline & YAML</span>
                  </button>
                  <button
                    type="button"
                    role="tab"
                    className="tab-btn"
                    tabIndex={activeTab === "history" ? 0 : -1}
                    aria-selected={activeTab === "history"}
                    onClick={() => setActiveTab("history")}
                  >
                    <History size={14} aria-hidden="true" />
                    <span>Run History ({historyEntries.length})</span>
                  </button>
                </div>
              </div>

              <section className="panel-card" role="tabpanel" aria-label={activeTab}>
                {activeScenarioReport ? (
                  <div className="panel-header">
                    <div>
                      <h2>{activeScenarioReport.scenario_name}</h2>
                      <p className="panel-desc">{activeScenarioReport.description}</p>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                      <span className="mono" style={{ fontSize: "12px" }}>
                        {activeScenarioReport.passed_runs}/{activeScenarioReport.total_runs} runs passed
                      </span>
                      <StatusBadge variant={activeScenarioReport.passed ? "pass" : "fail"} />
                    </div>
                  </div>
                ) : selectedMeta ? (
                  <div className="panel-header">
                    <div>
                      <h2>{selectedMeta.name}</h2>
                      <p className="panel-desc">
                        {selectedMeta.description || selectedMeta.entrypoint}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={isRunning}
                      onClick={() => handleRun([selectedMeta.path])}
                    >
                      <Terminal size={14} aria-hidden="true" />
                      <span>Run {selectedMeta.name}</span>
                    </button>
                  </div>
                ) : null}

                {activeTab === "tester" ? (
                  <TestAgentView
                    isRunning={isRunning}
                    lastResult={report}
                    studioAgents={studioAgents}
                    studioWorkflows={studioWorkflows}
                    preselectedTarget={preselectedTarget}
                    incomingRequest={incomingRequest}
                    activeEnv={envs.find((e) => e.id === activeEnvId) ?? null}
                    onRunTest={handleAdhocTest}
                    onSaveRequest={(saved: SavedRequest) => {
                      setCollections((prev) => {
                        const next = prev.map((col, idx) => {
                          if (idx !== 0) return col;
                          const exists = col.requests.some((r) => r.id === saved.id);
                          return {
                            ...col,
                            requests: exists
                              ? col.requests.map((r) => (r.id === saved.id ? saved : r))
                              : [...col.requests, saved],
                          };
                        });
                        persistCollections(next);
                        return next;
                      });
                      setStatusNote(`Saved "${saved.name}" to collection.`);
                    }}
                    onOpenImport={() => setImportOpen(true)}
                    onOpenTraceTab={() => setActiveTab("trace")}
                  />
                ) : null}

                {activeTab === "assertions" ? (
                  activeScenarioReport && report ? (
                    <div style={{ display: "grid", gap: 14 }}>
                      <DiffCompareView
                        report={report}
                        scenario={activeScenarioReport}
                        latestRunId={historyEntries[0]?.run_id ?? null}
                      />
                      <AssertionsView scenario={activeScenarioReport} />
                    </div>
                  ) : !workspace && !authNeeded && !errorMsg ? (
                    <div style={{ display: "grid", gap: 10 }} aria-busy="true">
                      <div className="skeleton" style={{ blockSize: 28 }} />
                      <div className="skeleton" style={{ blockSize: 28 }} />
                      <div className="skeleton" style={{ blockSize: 28 }} />
                    </div>
                  ) : (
                    <div className="empty-state">
                      <strong>No scenario execution yet</strong>
                      <span className="panel-desc">
                        Run your existing suite or generate a schema-validated scenario with AI.
                      </span>
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
                        <button
                          type="button"
                          className="btn btn-primary btn-sm"
                          disabled={isRunning || !workspace?.scenarios.length}
                          onClick={() => handleRun()}
                        >
                          <Play size={13} aria-hidden="true" />
                          <span>Run Demo Scenarios</span>
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => {
                            setEditingScenario(null);
                            setBuilderInitialYaml("");
                            setBuilderOpen(true);
                          }}
                        >
                          <Plus size={13} aria-hidden="true" />
                          <span>New Scenario (AI)</span>
                        </button>
                      </div>
                    </div>
                  )
                ) : null}

                {activeTab === "trace" ? (
                  activeScenarioReport ? (
                    <TraceWaterfallView
                      scenario={activeScenarioReport}
                      onSaveAsScenario={(yaml) => {
                        setEditingScenario(null);
                        setBuilderInitialYaml(yaml);
                        setBuilderOpen(true);
                      }}
                    />
                  ) : (
                    <div className="empty-state">
                      <strong>No traces captured yet</strong>
                      <span className="panel-desc">
                        Execute a scenario to inspect LLM calls, tool calls, replay hits, and OTel GenAI
                        spans.
                      </span>
                    </div>
                  )
                ) : null}

                {activeTab === "security" ? (
                  <SecurityPackView
                    pack={workspace?.injection_pack ?? []}
                    packs={workspace?.injection_packs}
                    scenario={activeScenarioReport}
                    onSaveAsScenario={(yaml) => {
                      setEditingScenario(null);
                      setBuilderInitialYaml(yaml);
                      setBuilderOpen(true);
                    }}
                  />
                ) : null}

                {activeTab === "plugins" ? (
                  <PluginsView plugins={workspace?.plugins ?? []} />
                ) : null}

                {activeTab === "datasets" ? <DatasetsView /> : null}

                {activeTab === "baseline" ? (
                  <BaselineAndYamlView
                    report={report}
                    selectedMeta={selectedMeta}
                    onInspectYaml={handleInspectYaml}
                    onSaveBaseline={handleSaveBaseline}
                    onExportHtml={handleExportHtml}
                    savingBaseline={savingBaseline}
                  />
                ) : null}

                {activeTab === "history" ? (
                  <HistoryView
                    entries={historyEntries}
                    loadingRunId={loadingRunId}
                    onLoadRun={handleLoadHistoryRun}
                  />
                ) : null}
              </section>
            </>
          )}
        </main>

        <dialog
          ref={yamlDialogRef}
          className="mono-dialog"
          closedby="any"
          onClick={(e) => {
            if (e.target === yamlDialogRef.current) yamlDialogRef.current?.close();
          }}
        >
          <div className="dialog-head">
            <h2>{yamlDialogTitle}</h2>
            <form method="dialog">
              <button type="submit" className="btn" aria-label="Close YAML dialog">
                <X size={14} aria-hidden="true" />
                <span>Close</span>
              </button>
            </form>
          </div>
          <div className="dialog-body">
            <pre className="code-block" role="region" tabIndex={0} aria-label="Scenario YAML source">
              <code>{yamlDialogBody}</code>
            </pre>
          </div>
        </dialog>
        <ImportModal
          open={importOpen}
          onClose={() => setImportOpen(false)}
          onImportRequest={(partial: Partial<RequestTabState>, label: string) => {
            setAppMode("test");
            setActiveTab("tester");
            setIncomingRequest({ nonce: Date.now(), request: partial });
            setStatusNote(`Imported ${label} into a new workbench tab.`);
          }}
          onTriggerJsonFile={() => fileInputRef.current?.click()}
          onImportTraceYaml={(yaml, label) => {
            setEditingScenario(null);
            setBuilderInitialYaml(yaml);
            setBuilderOpen(true);
            setStatusNote(`Converted trace into scenario "${label}".`);
          }}
        />

        <EnvironmentsModal
          open={envsOpen}
          envs={envs}
          activeEnvId={activeEnvId}
          onClose={() => setEnvsOpen(false)}
          onSaveEnvs={(nextEnvs, nextActiveId) => {
            const prevIds = new Set(envs.map((e) => e.id));
            const nextIds = new Set(nextEnvs.map((e) => e.id));
            setEnvs(nextEnvs);
            setActiveEnvId(nextActiveId);
            persistEnvs(nextEnvs);
            if (currentUser && activeWorkspaceId) {
              for (const env of nextEnvs) {
                void saveWorkspaceEnv(activeWorkspaceId, {
                  id: env.id,
                  name: env.name,
                  variables: env.variables,
                });
              }
              for (const oldId of prevIds) {
                if (!nextIds.has(oldId)) {
                  void deleteWorkspaceEnv(activeWorkspaceId, oldId);
                }
              }
            }
          }}
        />

        <AccountModal
          open={accountOpen}
          user={currentUser}
          workspaces={accountWorkspaces}
          activeWorkspaceId={activeWorkspaceId}
          onClose={() => setAccountOpen(false)}
          onLogin={async (email, password) => {
            const session = await loginAccount(email, password);
            setStoredAuthToken(session.token);
            setCurrentUser(session.user);
            setAccountWorkspaces(session.workspaces);
            const firstWsId = session.workspaces[0]?.id ?? "";
            setActiveWorkspaceId(firstWsId);
            if (firstWsId) await syncServerWorkspaceEnvs(firstWsId);
            setAuthNeeded(false);
            setStatusNote(`Signed in as ${session.user.name}.`);
            void loadWorkspaceSnapshot();
          }}
          onRegister={async (email, name, password) => {
            const session = await registerAccount(email, name, password);
            setStoredAuthToken(session.token);
            setCurrentUser(session.user);
            setAccountWorkspaces(session.workspaces);
            const firstWsId = session.workspaces[0]?.id ?? "";
            setActiveWorkspaceId(firstWsId);
            if (firstWsId) await syncServerWorkspaceEnvs(firstWsId);
            setAuthNeeded(false);
            setStatusNote(`Account created for ${session.user.name}.`);
            void loadWorkspaceSnapshot();
          }}
          onLogout={async () => {
            await logoutAccount();
            setCurrentUser(null);
            setAccountWorkspaces([]);
            setActiveWorkspaceId("");
            setStatusNote("Signed out.");
          }}
          onSelectWorkspace={(wsId) => {
            setActiveWorkspaceId(wsId);
            void syncServerWorkspaceEnvs(wsId);
          }}
          onCreateWorkspace={async (name) => {
            const ws = await createWorkspace(name);
            setAccountWorkspaces((prev) => [...prev, ws]);
            setActiveWorkspaceId(ws.id);
            await syncServerWorkspaceEnvs(ws.id);
            setStatusNote(`Created workspace "${ws.name}".`);
          }}
          onDeleteWorkspace={async (wsId) => {
            await deleteWorkspace(wsId);
            setAccountWorkspaces((prev) => {
              const next = prev.filter((w) => w.id !== wsId);
              if (activeWorkspaceId === wsId) {
                const fallback = next[0]?.id ?? "";
                setActiveWorkspaceId(fallback);
                if (fallback) void syncServerWorkspaceEnvs(fallback);
              }
              return next;
            });
          }}
        />
        <HelpDrawer open={helpOpen} onClose={() => setHelpOpen(false)} />
        <ShortcutsModal open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
        <ScenarioBuilderModal
          open={builderOpen}
          editingRecord={editingScenario}
          initialYaml={builderInitialYaml}
          plugins={workspace?.plugins ?? []}
          studioAgents={studioAgents}
          studioWorkflows={studioWorkflows}
          onClose={() => setBuilderOpen(false)}
          onSave={async (payload, runNow) => {
            const saved = await saveCustomScenario(payload);
            setStatusNote(`Saved scenario "${saved.name}".`);
            await loadWorkspaceSnapshot();
            setSelectedScenarioName(saved.name);
            if (runNow) {
              setAppMode("test");
              setActiveTab("assertions");
              await handleRun([`custom:${saved.id}`]);
            }
          }}
        />
        <CommandPalette
          open={cmdkOpen}
          onClose={() => setCmdkOpen(false)}
          items={
            [
              { id: "act-new-sc", label: "New Scenario (AI / Manual)", group: "Action", action: () => { setEditingScenario(null); setBuilderInitialYaml(""); setBuilderOpen(true); } },
              { id: "mode-build", label: "Switch to BUILD Studio", group: "Mode", action: () => setAppMode("build") },
              { id: "mode-test", label: "Switch to TEST Workbench", group: "Mode", action: () => setAppMode("test") },
              { id: "tab-tester", label: "Open Request Workbench", group: "Test", action: () => { setAppMode("test"); setActiveTab("tester"); } },
              { id: "tab-assertions", label: "Open Assertions & Evidence", group: "Test", action: () => { setAppMode("test"); setActiveTab("assertions"); } },
              { id: "tab-trace", label: "Open Trace & OTel Spans", group: "Test", action: () => { setAppMode("test"); setActiveTab("trace"); } },
              { id: "tab-security", label: "Open Injection Pack", group: "Test", action: () => { setAppMode("test"); setActiveTab("security"); } },
              { id: "tab-plugins", label: "Open Plugins", group: "Test", action: () => { setAppMode("test"); setActiveTab("plugins"); } },
              { id: "tab-baseline", label: "Open Baseline & YAML", group: "Test", action: () => { setAppMode("test"); setActiveTab("baseline"); } },
              { id: "tab-history", label: "Open Run History", group: "Test", action: () => { setAppMode("test"); setActiveTab("history"); } },
              { id: "act-ai", label: "Open Ask AI Help Bar", group: "Action", action: () => setHelpOpen(true) },
              { id: "act-import", label: "Import cURL or JSON", group: "Action", action: () => setImportOpen(true) },
              { id: "act-envs", label: "Manage Environments", group: "Action", action: () => setEnvsOpen(true) },
              { id: "act-theme", label: polarity === "light" ? "Switch to Obsidian Mode" : "Switch to Paper Mode", group: "Theme", action: () => setPolarity((p) => (p === "light" ? "dark" : "light")) },
              { id: "nav-showcase", label: "Open Showcase Website", group: "Page", action: () => navigatePage("showcase") },
              { id: "nav-login", label: currentUser ? "Open Account & Workspaces" : "Open Sign In Page", group: "Page", action: () => (currentUser ? setAccountOpen(true) : navigatePage("login")) },
              { id: "act-run-all", label: "Run All Scenarios", group: "Run", action: () => { void handleRun(); } },
            ] as CommandItem[]
          }
        />
        {statusNote ? (
          <div className="toast-banner" role="status">
            <span>{statusNote}</span>
            <button
              type="button"
              className="toast-close"
              aria-label="Dismiss notification"
              onClick={() => setStatusNote("")}
            >
              <X size={13} aria-hidden="true" />
            </button>
          </div>
        ) : null}
      </div>
    </ErrorBoundary>
  );
}

export default App;
