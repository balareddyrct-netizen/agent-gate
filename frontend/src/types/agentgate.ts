export type CacheMode = "off" | "record" | "replay" | "auto";

export interface TokenUsage {
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
}

export interface ModelCallStep {
  kind: "llm_call";
  step_index: number;
  span_id: string;
  timestamp_ms: number;
  duration_ms: number;
  provider: string;
  model: string;
  usage: TokenUsage;
  cost_usd: number;
  finish_reason?: string | null;
  prompt_preview?: string | null;
  response_preview?: string | null;
}

export interface ToolCallStep {
  kind: "tool_call";
  step_index: number;
  span_id: string;
  timestamp_ms: number;
  duration_ms: number;
  tool_name: string;
  arguments: Record<string, unknown>;
  result_preview?: string | null;
  replayed: boolean;
  injected: boolean;
  injection_id?: string | null;
  injection_mode?: "replace" | "append" | null;
  error?: string | null;
}

export type TraceStep = ModelCallStep | ToolCallStep;

export interface OTelSpan {
  name: string;
  trace_id: string;
  span_id: string;
  parent_span_id?: string | null;
  start_time_ns: number;
  end_time_ns: number;
  attributes: Record<string, unknown>;
  status: string;
}

export interface Trace {
  trace_id: string;
  scenario_name: string;
  run_index: number;
  started_at: string;
  duration_ms: number;
  steps: TraceStep[];
  final_output: unknown;
  error?: string | null;
  otel_spans: OTelSpan[];
  conversation_turns?: { turn_index: number; role: string; content: string }[];
}

export interface EvidenceItem {
  run_index: number;
  step_index?: number | null;
  span_id?: string | null;
  tool_name?: string | null;
  metric_name?: string | null;
  actual: unknown;
  expected: unknown;
  injection_id?: string | null;
  trace_excerpt: Record<string, unknown>[];
}

export interface AssertionResult {
  passed: boolean;
  assertion_type: string;
  assertion_label: string;
  summary: string;
  evidence: EvidenceItem[];
}

export interface RunOutcome {
  run_index: number;
  injection_id?: string | null;
  trace: Trace;
  assertion_results: AssertionResult[];
  passed: boolean;
}

export interface AssertionAggregate {
  assertion_type: string;
  assertion_label: string;
  passed_runs: number;
  failed_runs: number;
  total_runs: number;
  pass_rate: number;
  failure_rate: number;
  required_pass_rate: number;
  ci_low?: number;
  ci_high?: number;
  confidence_level?: number;
  is_flaky?: boolean;
  flaky_score?: number;
  passed: boolean;
  failures: EvidenceItem[];
}

export interface ScenarioReport {
  scenario_name: string;
  description: string;
  total_runs: number;
  passed_runs: number;
  failed_runs: number;
  pass_rate: number;
  required_pass_rate: number;
  ci_low?: number;
  ci_high?: number;
  is_flaky?: boolean;
  flaky_score?: number;
  stability?: string;
  passed: boolean;
  mean_cost_usd: number;
  total_cost_usd: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  mean_tokens: number;
  assertions: AssertionAggregate[];
  runs: RunOutcome[];
}

export interface BaselineDelta {
  scenario_name: string;
  baseline_pass_rate: number;
  current_pass_rate: number;
  pass_rate_delta: number;
  baseline_mean_cost_usd: number;
  current_mean_cost_usd: number;
  cost_delta_pct?: number | null;
  baseline_p95_latency_ms: number;
  current_p95_latency_ms: number;
  latency_delta_pct?: number | null;
  regressions: string[];
  passed: boolean;
}

export interface SuiteReport {
  generated_at: string;
  agentgate_version: string;
  total_scenarios: number;
  passed_scenarios: number;
  failed_scenarios: number;
  total_runs: number;
  total_cost_usd: number;
  scenarios: ScenarioReport[];
  baseline_deltas: BaselineDelta[];
  passed: boolean;
  exit_code: number;
}

export interface ScenarioSummary {
  id?: string;
  name: string;
  path: string;
  description: string;
  target_type: "python" | "http";
  entrypoint: string;
  runs: number;
  min_pass_rate: number;
  assertion_count: number;
  injection_count: number;
  tags: string[];
  source?: "file" | "custom";
}

export interface CustomScenarioRecord {
  id: string;
  name: string;
  description: string;
  scenario: Record<string, unknown>;
  yaml_content: string;
  updated_at?: string;
}

export interface GeneratedScenarioResponse {
  scenario: Record<string, unknown>;
  yaml_content: string;
  mode: "openrouter" | "rule_engine";
  model: string;
  warnings: string[];
}

export interface InjectionPackItem {
  id: string;
  category: string;
  payload: string;
}

export interface HistoryEntry {
  run_id: string;
  generated_at: string;
  passed: boolean;
  total_scenarios: number;
  passed_scenarios: number;
  failed_scenarios: number;
  total_runs: number;
  total_cost_usd: number;
  p95_latency_ms?: number;
  git_sha?: string | null;
  git_branch?: string | null;
  pr_number?: number | null;
}

export type AgentProvider =
  | "mock"
  | "openrouter"
  | "openai"
  | "anthropic"
  | "gemini"
  | "ollama"
  | "custom";
export type ModelProvider = AgentProvider;
export type OrchestrationMode = "graph" | "sequential" | "supervisor" | "parallel";
export type WorkflowNodeKind = "agent" | "tool" | "condition" | "output";

export interface ModelConnection {
  id: string;
  name: string;
  provider: ModelProvider;
  model_id: string;
  base_url: string;
  api_key_env: string;
  temperature: number;
  max_tokens: number;
  description: string;
  status?: "connected" | "mock" | "local" | "missing_key";
  connected_agents_count?: number;
  created_at?: string;
  updated_at?: string;
}

export interface AgentDefinition {
  id: string;
  name: string;
  role: string;
  system_prompt: string;
  provider: AgentProvider;
  model: string;
  model_connection_id?: string | null;
  temperature: number;
  tools: string[];
  guardrails: string[];
  created_at?: string;
  updated_at?: string;
}

export interface WorkflowNode {
  id: string;
  kind: WorkflowNodeKind;
  label: string;
  agent_id?: string | null;
  tool_name?: string | null;
  condition_contains?: string | null;
  config?: Record<string, unknown>;
}

export interface WorkflowEdge {
  id: string;
  source: string;
  target: string;
  label: string;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  description: string;
  orchestration_mode?: OrchestrationMode;
  supervisor_agent_id?: string | null;
  entry_node_id: string;
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
  created_at?: string;
  updated_at?: string;
}

export interface PluginInfo {
  type: string;
  category: string;
  source: string;
  description: string;
  example_yaml: string;
}

export interface InjectionPackMeta {
  id: string;
  name: string;
  version: string;
  description: string;
  owasp_controls: string[];
  payload_count: number;
  categories: string[];
}

export interface WorkspaceSnapshot {
  project: string;
  version: string;
  baseline_exists: boolean;
  baseline_file: string;
  auth_required?: boolean;
  scenarios: ScenarioSummary[];
  injection_pack: InjectionPackItem[];
  injection_packs?: InjectionPackMeta[];
  history?: HistoryEntry[];
  plugins?: PluginInfo[];
  studio_tools?: string[];
  studio_models?: ModelConnection[];
  studio_agents?: AgentDefinition[];
  studio_workflows?: WorkflowDefinition[];
  custom_scenarios?: CustomScenarioRecord[];
  latest_report: SuiteReport | null;
}
