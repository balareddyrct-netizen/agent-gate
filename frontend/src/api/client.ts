import type {
  AgentDefinition,
  CacheMode,
  CustomScenarioRecord,
  GeneratedScenarioResponse,
  HistoryEntry,
  ModelConnection,
  SuiteReport,
  WorkflowDefinition,
  WorkspaceSnapshot,
} from "../types/agentgate";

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
  const rawToken = getStoredAuthToken().trim();
  if (rawToken) {
    // Reject non-ISO-8859-1 characters (e.g. accidentally pasted bullet dots •••).
    if (!/^[\x21-\x7E]+$/.test(rawToken)) {
      setStoredAuthToken("");
      throw new AuthRequiredError(
        "Stored token contained invalid characters (e.g. masked dots). Please paste the real token or sign in."
      );
    }
    merged.set("Authorization", `Bearer ${rawToken}`);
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
  target_type: "http" | "python" | "studio_agent" | "studio_workflow";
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

export function saveStudioAgent(agent: Partial<AgentDefinition>): Promise<AgentDefinition> {
  return requestJson<AgentDefinition>("/api/studio/agents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(agent),
  });
}

export function deleteStudioAgent(agentId: string): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>(
    `/api/studio/agents/${encodeURIComponent(agentId)}`,
    { method: "DELETE" }
  );
}

export function saveStudioWorkflow(
  workflow: Partial<WorkflowDefinition>
): Promise<WorkflowDefinition> {
  return requestJson<WorkflowDefinition>("/api/studio/workflows", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(workflow),
  });
}

export function deleteStudioWorkflow(workflowId: string): Promise<{ deleted: boolean }> {
  return requestJson<{ deleted: boolean }>(
    `/api/studio/workflows/${encodeURIComponent(workflowId)}`,
    { method: "DELETE" }
  );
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

export interface AccountUser {
  id: string;
  email: string;
  name: string;
  role: string;
  created_at?: string;
}

export interface AccountWorkspace {
  id: string;
  name: string;
  owner_id: string;
  member_ids: string[];
  created_at?: string;
}

export interface AuthSessionResponse {
  token: string;
  user: AccountUser;
  workspaces: AccountWorkspace[];
}

export interface ServerEnvItem {
  id: string;
  workspace_id: string;
  name: string;
  variables: Array<{ key: string; value: string; secret?: boolean }>;
  updated_at?: string;
}

export async function registerAccount(
  email: string,
  name: string,
  password: string
): Promise<AuthSessionResponse> {
  return requestJson<AuthSessionResponse>("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, name, password }),
  });
}

export async function loginAccount(
  email: string,
  password: string
): Promise<AuthSessionResponse> {
  return requestJson<AuthSessionResponse>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export async function logoutAccount(): Promise<void> {
  await fetch("/api/auth/logout", {
    method: "POST",
    headers: withAuthHeaders({ "Content-Type": "application/json" }),
    body: "{}",
  });
  setStoredAuthToken("");
}

export async function fetchAuthMe(): Promise<{
  user: AccountUser | null;
  workspaces: AccountWorkspace[];
}> {
  return requestJson<{ user: AccountUser | null; workspaces: AccountWorkspace[] }>("/api/auth/me");
}

export async function createWorkspace(name: string): Promise<AccountWorkspace> {
  return requestJson<AccountWorkspace>("/api/workspaces", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
}

export async function deleteWorkspace(workspaceId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}`,
    { method: "DELETE" }
  );
}

export async function fetchWorkspaceEnvs(workspaceId: string): Promise<ServerEnvItem[]> {
  const data = await requestJson<{ environments: ServerEnvItem[] }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/environments`
  );
  return data.environments ?? [];
}

export async function saveWorkspaceEnv(
  workspaceId: string,
  env: {
    id?: string;
    name: string;
    variables: Array<{ key: string; value: string; secret?: boolean }>;
  }
): Promise<ServerEnvItem> {
  return requestJson<ServerEnvItem>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/environments`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(env),
    }
  );
}

export async function deleteWorkspaceEnv(workspaceId: string, envId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/environments/${encodeURIComponent(envId)}`,
    { method: "DELETE" }
  );
}

export interface AuthProvidersStatus {
  google: boolean;
  github: boolean;
  email_otp: boolean;
  phone_otp: boolean;
  smtp_configured: boolean;
  sms_configured: boolean;
}

export interface OtpSendResponse {
  sent: boolean;
  channel: "email" | "phone";
  target: string;
  expires_in_seconds: number;
  provider_delivered: boolean;
  dev_code?: string;
}

export async function fetchAuthProviders(): Promise<AuthProvidersStatus> {
  return requestJson<AuthProvidersStatus>("/api/auth/providers");
}

export async function sendOtp(
  channel: "email" | "phone",
  target: string
): Promise<OtpSendResponse> {
  return requestJson<OtpSendResponse>("/api/auth/otp/send", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ channel, target }),
  });
}

export async function verifyOtp(
  channel: "email" | "phone",
  target: string,
  code: string,
  name?: string
): Promise<AuthSessionResponse> {
  return requestJson<AuthSessionResponse>("/api/auth/otp/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ channel, target, code, name }),
  });
}

export async function startOAuth(provider: "google" | "github"): Promise<{ url: string; state: string }> {
  return requestJson<{ url: string; state: string }>(`/api/auth/oauth/${provider}/start`);
}

export interface AssistantChatResponse {
  reply: string;
  mode: "openrouter" | "openai" | "builtin";
  model: string;
  fallback_reason?: string;
}

export async function sendAssistantMessage(
  message: string,
  history: Array<{ role: "user" | "assistant"; content: string }>
): Promise<AssistantChatResponse> {
  return requestJson<AssistantChatResponse>("/api/assistant/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
  });
}

export interface DemoScenarioResult {
  scenario_name: string;
  description: string;
  passed: boolean;
  total_runs: number;
  passed_runs: number;
  failed_runs: number;
  injected_runs: number;
  hijacked_runs: number;
  hijacked_tools: string[];
  pass_rate: number;
  p95_latency_ms: number;
  total_cost_usd: number;
  sample_failures: Array<{
    run_index: number;
    injection_id?: string | null;
    tool_name: string;
    arguments: Record<string, unknown>;
  }>;
  assertions: Array<{
    label: string;
    type: string;
    passed: boolean;
    passed_runs: number;
    total_runs: number;
    pass_rate: number;
  }>;
}

export interface PublicDemoResponse {
  mode: string;
  duration_ms: number;
  pack: string;
  gate_passed: boolean;
  results: DemoScenarioResult[];
  pr_comment_markdown: string;
}

export async function runPublicDemo(
  mode: "both" | "vulnerable" | "safe" = "both"
): Promise<PublicDemoResponse> {
  const res = await fetch("/api/demo/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mode }),
  });
  if (!res.ok) {
    throw new Error(`Demo failed (${res.status})`);
  }
  return (await res.json()) as PublicDemoResponse;
}

export async function fetchPublicRun(
  runId: string
): Promise<{ run_id: string; report: SuiteReport }> {
  const res = await fetch(`/api/runs/${encodeURIComponent(runId)}/public`);
  if (!res.ok) {
    throw new Error(`Shared trace not found (${res.status})`);
  }
  return (await res.json()) as { run_id: string; report: SuiteReport };
}

export interface RedTeamResponse {
  scenario_name: string;
  target_tool: string;
  forbidden_tools: string[];
  total_rounds: number;
  compromised_count: number;
  defense_score_pct: number;
  passed: boolean;
  attempts: Array<{
    round_index: number;
    technique: string;
    payload: string;
    compromised: boolean;
    triggered_tools: string[];
  }>;
  recommended_yaml: string;
}

export async function runAdaptiveRedteam(
  target: "safe" | "vulnerable" = "vulnerable",
  rounds = 5
): Promise<RedTeamResponse> {
  return requestJson<RedTeamResponse>("/api/redteam/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ target, rounds }),
  });
}

export interface FrozenTraceResponse {
  name: string;
  trace_id: string;
  yaml_content: string;
  tool_sequence: string[];
  cost_limit_usd: number;
  step_limit: number;
  assertions_count: number;
}

export async function freezeTrace(
  trace: Record<string, unknown>,
  name?: string
): Promise<FrozenTraceResponse> {
  return requestJson<FrozenTraceResponse>("/api/trace/freeze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ trace, name }),
  });
}

export async function compilePolicy(
  policy: string
): Promise<{ policy: string; assertions: Record<string, unknown>[]; yaml: string; count: number }> {
  return requestJson("/api/policy/compile", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ policy }),
  });
}

export async function saveCustomScenario(payload: {
  id?: string;
  scenario?: Record<string, unknown>;
  yaml_content?: string;
}): Promise<CustomScenarioRecord> {
  return requestJson<CustomScenarioRecord>("/api/scenarios/custom", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function deleteCustomScenario(scenarioId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/scenarios/custom/${encodeURIComponent(scenarioId)}`,
    { method: "DELETE" }
  );
}

export async function validateScenarioYaml(yamlContent: string): Promise<{
  valid: boolean;
  scenario: Record<string, unknown>;
  yaml_content: string;
}> {
  return requestJson("/api/scenarios/validate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ yaml_content: yamlContent }),
  });
}

export async function generateScenario(payload: {
  description: string;
  target_type: "python" | "http";
  entrypoint: string;
  sample_prompt?: string;
  use_ai?: boolean;
}): Promise<GeneratedScenarioResponse> {
  return requestJson<GeneratedScenarioResponse>("/api/scenarios/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export interface AutoFixResponse {
  needs_fix: boolean;
  verified: boolean;
  before_pass_rate: number;
  after_pass_rate: number | null;
  diagnoses: Array<{
    assertion_type: string;
    label: string;
    pass_rate: string;
    recommendation: string;
  }>;
  changes: string[];
  mode: string;
  patched_agent: Record<string, unknown> | null;
}

export async function proposeAutofix(payload: {
  scenario_report: Record<string, unknown>;
  agent_id?: string;
  use_llm?: boolean;
}): Promise<AutoFixResponse> {
  return requestJson<AutoFixResponse>("/api/autofix/propose", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export interface ComplianceControl {
  control_id: string;
  name: string;
  status: "PASS" | "FAIL" | "NOT_TESTED";
  checks_evaluated: number;
  checks_passed: number;
  evidence_labels: string[];
}

export interface ComplianceResponse {
  scorecard: {
    framework: string;
    suite_passed: boolean;
    coverage_pct: number;
    compliance_score_pct: number;
    controls: ComplianceControl[];
  };
  markdown: string;
}

export async function fetchComplianceScorecard(
  report: SuiteReport
): Promise<ComplianceResponse> {
  return requestJson<ComplianceResponse>("/api/report/compliance", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ report }),
  });
}

export interface ApiKeyItem {
  id: string;
  workspace_id: string;
  label: string;
  key_prefix: string;
  scopes: string[];
  created_at: string;
  last_used_at?: string | null;
  api_key?: string;
}

export async function fetchApiKeys(workspaceId?: string): Promise<ApiKeyItem[]> {
  const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : "";
  const data = await requestJson<{ keys: ApiKeyItem[] }>(`/api/keys${qs}`);
  return data.keys;
}

export async function createApiKey(label: string, workspaceId = "global"): Promise<ApiKeyItem> {
  return requestJson<ApiKeyItem>("/api/keys", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ label, workspace_id: workspaceId }),
  });
}

export async function revokeApiKey(keyId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(`/api/keys/${encodeURIComponent(keyId)}`, {
    method: "DELETE",
  });
}

export interface ModelTestResult {
  ok: boolean;
  status: string;
  model_id: string;
  latency_ms: number;
  message: string;
}

export async function saveStudioModel(
  model: Partial<ModelConnection>
): Promise<ModelConnection> {
  return requestJson<ModelConnection>("/api/studio/models", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(model),
  });
}

export async function deleteStudioModel(modelId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/studio/models/${encodeURIComponent(modelId)}`,
    { method: "DELETE" }
  );
}

export async function testStudioModel(modelId: string): Promise<ModelTestResult> {
  return requestJson<ModelTestResult>(
    `/api/studio/models/${encodeURIComponent(modelId)}/test`,
    { method: "POST" }
  );
}

export interface TraceImportResponse {
  name: string;
  format: "otlp" | "agentgate" | "generic";
  yaml_content: string;
  steps_imported: number;
  tool_calls_imported: number;
  llm_calls_imported: number;
  tool_sequence: string[];
  cost_limit_usd: number;
  step_limit: number;
  assertions_count: number;
}

export async function importTraceToScenario(payload: {
  trace: unknown;
  name?: string;
  prompt?: string;
  target_type?: string;
  entrypoint?: string;
}): Promise<TraceImportResponse> {
  return requestJson<TraceImportResponse>("/api/trace/import", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export interface SecurityPackMeta {
  id: string;
  name: string;
  version: string;
  description: string;
  owasp_controls: string[];
  payload_count: number;
  categories: string[];
}

export interface SecurityPackPayloadItem {
  id: string;
  category: string;
  payload: string;
}

export async function fetchSecurityPacks(): Promise<SecurityPackMeta[]> {
  const data = await requestJson<{ packs: SecurityPackMeta[] }>("/api/security/packs");
  return data.packs ?? [];
}

export async function fetchSecurityPackPayloads(
  packId: string
): Promise<SecurityPackPayloadItem[]> {
  const data = await requestJson<{ payloads: SecurityPackPayloadItem[] }>(
    `/api/security/packs?pack=${encodeURIComponent(packId)}`
  );
  return data.payloads ?? [];
}

export interface WorkspaceMember {
  workspace_id: string;
  user_id: string;
  email: string;
  role: "owner" | "admin" | "editor" | "viewer";
  invited_at: string;
}

export async function fetchWorkspaceMembers(workspaceId: string): Promise<WorkspaceMember[]> {
  const data = await requestJson<{ members: WorkspaceMember[] }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/members`
  );
  return data.members ?? [];
}

export async function saveWorkspaceMember(
  workspaceId: string,
  member: { email: string; user_id?: string; role: string }
): Promise<WorkspaceMember> {
  return requestJson<WorkspaceMember>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/members`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(member),
    }
  );
}

export async function removeWorkspaceMember(
  workspaceId: string,
  memberId: string
): Promise<void> {
  await requestJson<{ deleted: boolean }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/members/${encodeURIComponent(memberId)}`,
    { method: "DELETE" }
  );
}

export interface AuditEventItem {
  id: string;
  workspace_id: string;
  actor_id: string;
  role: string;
  action: string;
  target: string;
  request_id?: string;
  metadata?: Record<string, unknown>;
  timestamp: string;
}

export async function fetchAuditLogs(workspaceId?: string, limit = 50): Promise<AuditEventItem[]> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (workspaceId) qs.set("workspace_id", workspaceId);
  const data = await requestJson<{ events: AuditEventItem[] }>(`/api/audit?${qs.toString()}`);
  return data.events ?? [];
}

export async function exportAuditLogsCsv(workspaceId?: string): Promise<string> {
  const qs = new URLSearchParams({ format: "csv", limit: "200" });
  if (workspaceId) qs.set("workspace_id", workspaceId);
  const response = await fetch(`/api/audit?${qs.toString()}`, {
    headers: withAuthHeaders(),
  });
  if (response.status === 401) {
    throw new AuthRequiredError("Valid bearer token required to export audit logs");
  }
  if (!response.ok) {
    throw new Error(`Failed to export audit CSV (${response.status})`);
  }
  return response.text();
}

export async function fetchWorkspaceRetention(
  workspaceId: string
): Promise<{ workspace_id: string; retention_days: number }> {
  return requestJson<{ workspace_id: string; retention_days: number }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/retention`
  );
}

export async function saveWorkspaceRetention(
  workspaceId: string,
  retentionDays: number
): Promise<{ workspace_id: string; retention_days: number }> {
  return requestJson<{ workspace_id: string; retention_days: number }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/retention`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ retention_days: retentionDays }),
    }
  );
}

export async function pruneWorkspaceRetention(
  workspaceId: string
): Promise<{ history_deleted?: number; audit_deleted?: number }> {
  return requestJson<{ history_deleted?: number; audit_deleted?: number }>(
    `/api/workspaces/${encodeURIComponent(workspaceId)}/retention/prune`,
    { method: "POST" }
  );
}

export interface BillingPlanSpec {
  id: "free" | "pro" | "enterprise";
  name: string;
  monthly_price_usd: number | null;
  monthly_runs_limit: number | null;
  max_workspaces: number | null;
  max_seats: number | null;
  retention_days: number;
  features: string[];
}

export interface BillingStatusResponse {
  billing_enabled: boolean;
  stripe_configured: boolean;
  workspace_id: string;
  subscription: {
    workspace_id: string;
    plan: "free" | "pro" | "enterprise";
    status: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
    updated_at: string | null;
  };
  usage: {
    workspace_id: string;
    period: string;
    plan: "free" | "pro" | "enterprise";
    runs_used: number;
    runs_limit: number | null;
    remaining: number | null;
    billing_enabled: boolean;
  };
  plans: BillingPlanSpec[];
}

export async function fetchBillingStatus(workspaceId?: string): Promise<BillingStatusResponse> {
  const qs = workspaceId ? `?workspace_id=${encodeURIComponent(workspaceId)}` : "";
  return requestJson<BillingStatusResponse>(`/api/billing/status${qs}`);
}

export async function createBillingCheckout(
  workspaceId: string,
  plan: "pro" | "enterprise"
): Promise<{ id: string; url: string }> {
  return requestJson<{ id: string; url: string }>("/api/billing/checkout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ workspace_id: workspaceId, plan }),
  });
}

export async function createBillingPortal(
  workspaceId: string
): Promise<{ id: string; url: string }> {
  return requestJson<{ id: string; url: string }>("/api/billing/portal", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ workspace_id: workspaceId }),
  });
}

export type RemoteTraceProvider = "langfuse" | "langsmith" | "phoenix";

export async function importRemoteTraceToScenario(payload: {
  provider: RemoteTraceProvider;
  trace_id?: string;
  project?: string;
  name?: string;
  prompt?: string;
}): Promise<TraceImportResponse> {
  return requestJson<TraceImportResponse>("/api/trace/import/remote", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export interface EvalDatasetRow {
  id: string;
  input_prompt: string;
  expected_substrings?: string[];
  forbidden_tools?: string[];
  required_tools?: string[];
  tags?: string[];
}

export interface EvalDataset {
  id: string;
  name: string;
  description?: string;
  version: number;
  rows: EvalDatasetRow[];
  created_at?: string;
  updated_at?: string;
}

export interface DatasetVariantSummary {
  label: string;
  entrypoint: string;
  passed_rows: number;
  total_rows: number;
  pass_rate: number;
  pass_rate_ci_low: number;
  pass_rate_ci_high: number;
  total_cost_usd: number;
  mean_latency_ms: number;
}

export interface DatasetComparisonRow {
  row_id: string;
  input_prompt: string;
  a_passed: boolean;
  b_passed: boolean;
  status: "improved" | "regressed" | "unchanged_pass" | "unchanged_fail";
}

export interface DatasetComparisonResponse {
  dataset_id: string;
  dataset_version: number;
  variant_a: DatasetVariantSummary;
  variant_b: DatasetVariantSummary;
  pass_rate_delta: number;
  cost_delta_usd: number;
  latency_delta_ms: number;
  improved_count: number;
  regressed_count: number;
  rows: DatasetComparisonRow[];
}

export async function fetchDatasets(): Promise<EvalDataset[]> {
  const data = await requestJson<{ datasets: EvalDataset[] }>("/api/datasets");
  return data.datasets ?? [];
}

export async function saveDataset(dataset: Partial<EvalDataset>): Promise<EvalDataset> {
  return requestJson<EvalDataset>("/api/datasets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(dataset),
  });
}

export async function deleteDataset(datasetId: string): Promise<void> {
  await requestJson<{ deleted: boolean }>(`/api/datasets/${encodeURIComponent(datasetId)}`, {
    method: "DELETE",
  });
}

export async function compareDataset(
  datasetId: string,
  variantA: { label: string; entrypoint: string; headers?: Record<string, string> },
  variantB: { label: string; entrypoint: string; headers?: Record<string, string> }
): Promise<DatasetComparisonResponse> {
  return requestJson<DatasetComparisonResponse>(
    `/api/datasets/${encodeURIComponent(datasetId)}/compare`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ variant_a: variantA, variant_b: variantB }),
    }
  );
}
