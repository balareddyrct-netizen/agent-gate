import { Component, type ErrorInfo, type ReactNode } from "react";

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
    return { hasError: true, message: error.message || "Unexpected rendering error" };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("AgentGate UI render error:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <main className="main-workspace" style={{ maxWidth: "720px", margin: "48px auto" }}>
          <div className="empty-state" role="alert">
            <h1>AgentGate UI encountered an error</h1>
            <p className="panel-desc mono">{this.state.message}</p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => window.location.reload()}
            >
              Reload Console
            </button>
          </div>
        </main>
      );
    }
    return this.props.children;
  }
}
