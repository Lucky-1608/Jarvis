import React from 'react';
import { AlertTriangle, Home, RotateCcw } from 'lucide-react';

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(err: Error): State {
    return { hasError: true, message: err?.message || 'Unexpected workspace rendering error.' };
  }

  componentDidCatch(error: Error) {
    console.error('[Jarvis ErrorBoundary]', error);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="flex flex-col items-center justify-center min-h-[260px] p-8 rounded-xl border border-[var(--j-danger)]/35 bg-[var(--j-surface)] text-[var(--j-ice)]"
        >
          <div className="w-10 h-10 rounded-lg bg-[var(--j-danger)]/15 border border-[var(--j-danger)]/30 flex items-center justify-center mb-3">
            <AlertTriangle size={18} className="text-[var(--j-danger)]" />
          </div>
          <h2 className="font-brand text-base font-semibold mb-1">Workspace encountered an error</h2>
          <p className="text-xs text-[var(--j-slate)] text-center max-w-md mb-5 leading-relaxed">
            {this.state.message}
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => this.setState({ hasError: false, message: '' })}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-[var(--j-cyan)] text-[#07090d] cursor-pointer"
            >
              <RotateCcw size={13} /> Reload workspace
            </button>
            <button
              type="button"
              onClick={() => {
                window.location.hash = '/';
                this.setState({ hasError: false, message: '' });
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium bg-[var(--j-interactive)] border border-[var(--j-border-strong)] text-[var(--j-ice)] cursor-pointer"
            >
              <Home size={13} /> Command Center
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
