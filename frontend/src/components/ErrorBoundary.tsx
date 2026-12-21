import { Component, type ErrorInfo, type ReactNode } from "react";
import { RefreshCw, ShieldAlert } from "lucide-react";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, message: error.message || "Unexpected rendering error." };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Log for diagnostics without breaking the recovery UI.
    console.error("AgentGate UI ErrorBoundary caught:", error, info.componentStack);
  }

  render() {
    if (!this.state.hasError) {
      return this.props.children;
    }
    return (
      <div
        style={{
          minBlockSize: "100dvh",
          display: "grid",
          placeItems: "center",
          padding: 24,
          background: "var(--paper-subtle, #f4f4f4)",
          color: "var(--ink, #111)",
        }}
      >
        <div
          style={{
            maxInlineSize: 480,
            border: "2px solid currentColor",
            borderRadius: 6,
            padding: 24,
            background: "var(--paper, #fff)",
            display: "grid",
            gap: 12,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <ShieldAlert size={20} aria-hidden="true" />
            <h1 style={{ margin: 0, fontSize: 18 }}>Something went wrong</h1>
          </div>
          <p style={{ margin: 0, fontSize: 13 }}>{this.state.message}</p>
          <button
            type="button"
            className="btn btn-primary"
            style={{ justifySelf: "start" }}
            onClick={() => window.location.reload()}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>Reload Workspace</span>
          </button>
        </div>
      </div>
    );
  }
}
