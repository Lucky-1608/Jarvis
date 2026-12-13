import { ReactNode } from 'react';

interface PageHeaderProps {
  title: string;
  description: string;
  actions?: ReactNode;
  icon?: ReactNode;
}

/**
 * Compact architectural section header for workspaces.
 * Avoids duplicate full-width sticky banners inside AppShell.
 */
export function PageHeader({ title, description, actions, icon }: PageHeaderProps) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-4 border-b border-[var(--j-border)]">
      <div className="min-w-0">
        <h2 className="font-brand text-lg sm:text-xl font-semibold text-[var(--j-ice)] flex items-center gap-2.5 tracking-tight">
          {icon && <span className="text-[var(--j-cyan)] shrink-0">{icon}</span>}
          <span className="truncate">{title}</span>
        </h2>
        <p className="text-xs text-[var(--j-slate)] mt-1 max-w-2xl leading-relaxed">
          {description}
        </p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
    </div>
  );
}
