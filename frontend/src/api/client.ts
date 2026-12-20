import type { CacheMode, HistoryEntry, SuiteReport, WorkspaceSnapshot } from "../types/agentgate";

const TOKEN_STORAGE_KEY = "agentgate_ui_bearer_token";

export class AuthRequiredError extends Error {
  constructor(message = "Authentication required") {
    super(message);
    this.name = "AuthRequiredError";
  }
}

export function getStoredAuthToken(): string {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function setStoredAuthToken(token: string): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage failures in restricted contexts
  }
}

function withAuthHeaders(headers?: HeadersInit): Headers {
  const merged = new Headers(headers);
  const token = getStoredAuthToken();
  if (token) {
    merged.set("Authorization", `Bearer ${token}`);
  }
  return merged;
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: withAuthHeaders(init?.headers),
  });
  const text = await response.text();
  if (response.status === 401) {
    throw new AuthRequiredError("Valid bearer token required to access AgentGate API");
  }
  if (!response.ok) {
    let detail = text;
    try {
      const parsed = JSON.parse(text) as { error?: string };
      if (parsed.error) detail = parsed.error;
    } catch {
      // keep raw response text
    }
    throw new Error(detail || `Request failed with status ${response.status}`);
  }
  return JSON.parse(text) as T;
}

export function fetchWorkspace(): Promise<WorkspaceSnapshot> {
  return requestJson<WorkspaceSnapshot>("/api/workspace");
}

export function fetchHistory(): Promise<{ runs: HistoryEntry[] }> {
  return requestJson<{ runs: HistoryEntry[] }>("/api/history");
}

export function loadHistoryRun(runId: string): Promise<SuiteReport> {
  return requestJson<SuiteReport>(`/api/history/${encodeURIComponent(runId)}`);
}

export function executeScenarios(params: {
  scenario_paths?: string[];
  runs?: number;
  cache_mode?: CacheMode;
}): Promise<SuiteReport> {
  return requestJson<SuiteReport>("/api/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export interface AdhocTestPayload {
  name: string;
  target_type: "http" | "python";
  entrypoint: string;
  headers: Record<string, string>;
  prompt: string;
  runs: number;
  concurrency: number;
  min_pass_rate: number;
  timeout_seconds: number;
  tool_cache: CacheMode;
  assertions: Record<string, unknown>[];
  injections: Record<string, unknown>[];
}

export function runAdhocTest(payload: AdhocTestPayload): Promise<SuiteReport> {
  return requestJson<SuiteReport>("/api/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function fetchScenarioYaml(path: string): Promise<{ path: string; content: string }> {
  const qs = new URLSearchParams({ path });
  return requestJson<{ path: string; content: string }>(`/api/scenario-yaml?${qs.toString()}`);
}

export function saveBaselineFromReport(
  report: SuiteReport
): Promise<{ saved: boolean; path: string }> {
  return requestJson<{ saved: boolean; path: string }>("/api/baseline/save", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ report }),
  });
}

export async function exportStandaloneHtml(report: SuiteReport): Promise<string> {
  const response = await fetch("/api/report/html", {
    method: "POST",
    headers: withAuthHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify({ report }),
  });
  if (response.status === 401) {
    throw new AuthRequiredError("Valid bearer token required to export report");
  }
  if (!response.ok) {
    throw new Error(`Failed to generate HTML report (${response.status})`);
  }
  return response.text();
}
