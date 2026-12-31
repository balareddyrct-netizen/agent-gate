# Architecture

AgentGate Studio is structured as a modular Python core paired with a React + TypeScript monochrome control plane.

```mermaid
flowchart TB
    subgraph Clients["Clients & CI"]
        CLI["agentgate CLI (Click)"]
        GHA["GitHub Actions (action.yml)"]
        UI["React + TypeScript Workbench"]
        MCP["Coding Agents (stdio MCP)"]
    end

    subgraph Server["Control Plane API (ui/server.py)"]
        API["REST API + Auth + Rate Limiting"]
        AI["Help Assistant & Scenario Generator"]
        Demo["Public 15-Payload Demo Runner"]
    end

    subgraph Core["Evaluation Engine"]
        Runner["Parallel Runner & Simulator"]
        Ctx["AgentGateContext + ToolInterceptor"]
        Assertions["AssertionRegistry (20 built-ins + entry points)"]
        Security["Injection Packs & Adaptive Red-Teamer"]
        Studio["Build Studio & 4-Mode Orchestrator"]
    end

    subgraph Integrations["Adapters & Standards"]
        OTel["OpenTelemetry GenAI & OTLP/HTTP"]
        Fw["LangChain / OpenAI Agents / MCP Proxy / A2A"]
        Reports["JSON / JUnit / HTML / PR Comment / OWASP / Badge"]
    end

    subgraph Storage["Persistence"]
        Local[".agentgate/ Cache, History, Baselines"]
        PG["Neon PostgreSQL (optional)"]
    end

    CLI --> Runner
    GHA --> CLI
    UI --> API
    MCP --> Runner
    API --> Runner
    API --> Studio
    API --> AI
    API --> Demo
    Runner --> Ctx
    Ctx --> Assertions
    Ctx --> Security
    Ctx --> OTel
    Ctx --> Fw
    Runner --> Reports
    Runner --> Local
    API --> PG
    Studio --> PG
```

## Package Boundaries

| Package | Responsibility |
| --- | --- |
| `src/agentgate/schema/` | Pydantic v2 schemas (`AgentGateConfig`, `Scenario`, `SimulationSpec`, `Trace`) |
| `src/agentgate/trace/` | `AgentGateContext`, `@tool()`, SDK wrappers, pricing table, secret redaction, OTel GenAI & OTLP export |
| `src/agentgate/assertions/` | `AssertionPlugin` ABC, 20 built-in assertions across 8 categories, entry-point registry |
| `src/agentgate/replay/` | SHA-256 deterministic tool cache, injection engine, Freeze Trace → YAML |
| `src/agentgate/security/` | Versioned YAML injection packs (`default_v1.yaml`) and adaptive red-team mutator |
| `src/agentgate/runner/` | Parallel executor, simulator, multi-model Pareto matrix, baseline deltas, history store, drift sentinel |
| `src/agentgate/reports/` | JSON, JUnit XML, monochrome HTML, PR comment bot, OWASP compliance scorecard, SVG badge, webhooks |
| `src/agentgate/builder/` | Studio agent/workflow/model schemas, live connection prober, 4-mode multi-agent orchestrator |
| `src/agentgate/integrations/` | Zero-dependency LangChain, OpenAI Agents, MCP guard/proxy/server, and A2A adapters |
| `src/agentgate/accounts/` | Password hashing (`scrypt`), sessions, OAuth2, OTP, `agk_*` API keys, workspaces, environments, Postgres store |
| `src/agentgate/ui/` | HTTP API server, custom scenario store, policy compiler, scenario generator, AI help assistant, static React bundle |
| `frontend/` | Vite + React + TypeScript monochrome control plane (`BUILD | TEST`, SVG DAG & Connection Map, Gantt waterfall) |
