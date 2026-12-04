import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryState {
  error: Error | null;
}

export class ErrorBoundary extends Component<{ children: ReactNode }, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("ResearchBridge UI error", error, info);
  }

  render() {
    if (this.state.error) {
      return (
        <div className="state state--error" role="alert">
          <div>
            <p className="state__eyebrow">UI_ERROR</p>
            <p className="state__title">The interface hit an unexpected error</p>
            <p className="state__detail">{this.state.error.message}</p>
            <div className="state__actions">
              <button
                type="button"
                className="button button--primary"
                onClick={() => window.location.reload()}
              >
                Reload the app
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
