import React from 'react';

export function SurfaceCard({
  children,
  className = '',
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`rounded-xl bg-[#151821] border border-[#252936] p-4 ${className}`}>
      {children}
    </div>
  );
}

export function StatusPill({
  tone = 'neutral',
  children,
}: {
  tone?: 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';
  children: React.ReactNode;
}) {
  const styles: Record<string, string> = {
    neutral: 'bg-[#1c202b] text-[#9ea5b3] border-[#252936]',
    info: 'bg-[#5ed0f5]/10 text-[#5ed0f5] border-[#5ed0f5]/30',
    success: 'bg-[#68c998]/10 text-[#68c998] border-[#68c998]/30',
    warning: 'bg-[#e2b568]/10 text-[#e2b568] border-[#e2b568]/30',
    danger: 'bg-[#e47b83]/10 text-[#e47b83] border-[#e47b83]/30',
    violet: 'bg-[#9b8afb]/10 text-[#9b8afb] border-[#9b8afb]/30',
  };
  return (
    <span className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-mono border ${styles[tone]}`}>
      {children}
    </span>
  );
}

export function TabBar({
  tabs,
  active,
  onChange,
}: {
  tabs: Array<{ id: string; label: string; count?: number }>;
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1 p-1 rounded-lg bg-[#101218] border border-[#252936]">
      {tabs.map((tab) => {
        const isActive = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            onClick={() => onChange(tab.id)}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 ${
              isActive
                ? 'bg-[#1c202b] text-[#f0f2f7] border border-[#343949]'
                : 'text-[#9ea5b3] hover:text-[#f0f2f7]'
            }`}
          >
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-[#090b0f] text-[#9ea5b3]">
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-10 px-4 text-center rounded-xl border border-dashed border-[#252936] bg-[#101218]/60">
      <div className="text-sm font-medium text-[#f0f2f7] mb-1">{title}</div>
      <div className="text-xs text-[#666d7d] max-w-md mb-3">{description}</div>
      {action}
    </div>
  );
}
