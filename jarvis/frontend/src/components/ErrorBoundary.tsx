import React from 'react';

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends React.Component<{ children: React.ReactNode }, State> {
  state: State = { hasError: false, message: '' };

  static getDerivedStateFromError(err: Error): State {
    return { hasError: true, message: err?.message || 'Unexpected UI error' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex flex-col items-center justify-center min-h-[240px] p-6 rounded-xl border border-[#e47b83]/30 bg-[#151821] text-[#f0f2f7]">
          <div className="text-xs font-mono uppercase tracking-widest text-[#e47b83] mb-2">
            Workspace Recovery
          </div>
          <p className="text-sm text-[#9ea5b3] text-center max-w-md mb-4">{this.state.message}</p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, message: '' })}
            className="px-3 py-1.5 rounded-md text-xs font-medium bg-[#1c202b] border border-[#343949] hover:border-[#5ed0f5] transition-colors"
          >
            Reload Workspace
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
