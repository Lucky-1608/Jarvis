import React, { useMemo, useRef, useState } from 'react';
import { AlertCircle, RefreshCw, ShieldOff, WifiOff } from 'lucide-react';

export function SurfaceCard({
  children,
  className = '',
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`min-w-0 rounded-xl bg-[var(--j-surface)] border border-[var(--j-border)] p-4 sm:p-5 ${className}`}
    >
      {children}
    </div>
  );
}

export function SurfacePanel({
  title,
  subtitle,
  action,
  children,
  className = '',
  noPadding = false,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  noPadding?: boolean;
}) {
  return (
    <section
      className={`min-w-0 rounded-xl border border-[var(--j-border)] bg-[var(--j-surface)] overflow-hidden ${className}`}
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 sm:gap-3 border-b border-[var(--j-border)] bg-[var(--j-rail)]/60 px-4 py-3.5 sm:py-3">
        <div className="min-w-0">
          <h3 className="text-[13.5px] sm:text-[13px] font-medium text-[var(--j-ice)] leading-snug sm:truncate">
            {title}
          </h3>
          {subtitle && (
            <p className="mt-1 sm:mt-0.5 text-xs text-[var(--j-muted)] leading-relaxed sm:truncate">
              {subtitle}
            </p>
          )}
        </div>
        {action && <div className="shrink-0 flex flex-wrap items-center gap-2">{action}</div>}
      </div>
      <div className={noPadding ? '' : 'p-4 sm:p-5'}>{children}</div>
    </section>
  );
}

export type StatusTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger' | 'violet';

export function StatusPill({
  tone = 'neutral',
  dot,
  children,
  className = '',
}: {
  tone?: StatusTone;
  dot?: boolean;
  children: React.ReactNode;
  className?: string;
}) {
  const styles: Record<StatusTone, string> = {
    neutral: 'bg-[var(--j-interactive)] text-[var(--j-slate)] border-[var(--j-border)]',
    info: 'bg-[var(--j-cyan)]/10 text-[var(--j-cyan)] border-[var(--j-cyan)]/30',
    success: 'bg-[var(--j-success)]/10 text-[var(--j-success)] border-[var(--j-success)]/30',
    warning: 'bg-[var(--j-warning)]/10 text-[var(--j-warning)] border-[var(--j-warning)]/30',
    danger: 'bg-[var(--j-danger)]/10 text-[var(--j-danger)] border-[var(--j-danger)]/30',
    violet: 'bg-[var(--j-violet)]/10 text-[var(--j-violet)] border-[var(--j-violet)]/30',
  };
  const dotColors: Record<StatusTone, string> = {
    neutral: 'bg-[var(--j-muted)]',
    info: 'bg-[var(--j-cyan)]',
    success: 'bg-[var(--j-success)]',
    warning: 'bg-[var(--j-warning)]',
    danger: 'bg-[var(--j-danger)]',
    violet: 'bg-[var(--j-violet)]',
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] font-medium border whitespace-nowrap ${styles[tone]} ${className}`}
    >
      {dot && <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotColors[tone]}`} aria-hidden="true" />}
      {children}
    </span>
  );
}

export function TabBar({
  tabs,
  active,
  onChange,
  ariaLabel = 'Workspace views',
}: {
  tabs: Array<{ id: string; label: string; count?: number; icon?: React.ReactNode }>;
  active: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
}) {
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className="flex flex-nowrap sm:inline-flex sm:flex-wrap items-center gap-1.5 sm:gap-1 p-1 rounded-xl sm:rounded-lg bg-[var(--j-rail)] border border-[var(--j-border)] overflow-x-auto hide-scrollbar max-w-full"
    >
      {tabs.map((tab) => {
        const isActive = tab.id === active;
        return (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(tab.id)}
            className={`shrink-0 whitespace-nowrap px-3.5 py-2 sm:px-3 sm:py-1.5 rounded-lg sm:rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 cursor-pointer ${
              isActive
                ? 'bg-[var(--j-interactive)] text-[var(--j-ice)] border border-[var(--j-border-strong)] shadow-xs'
                : 'text-[var(--j-slate)] hover:text-[var(--j-ice)] border border-transparent'
            }`}
          >
            {tab.icon}
            <span>{tab.label}</span>
            {tab.count !== undefined && (
              <span className="font-mono tabular-nums text-[10px] px-1.5 py-0.2 rounded bg-[var(--j-canvas)] text-[var(--j-slate)]">
                {tab.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

export function MetricTile({
  label,
  value,
  meta,
  icon,
  tone = 'default',
}: {
  label: string;
  value: React.ReactNode;
  meta?: string;
  icon?: React.ReactNode;
  tone?: 'default' | 'cyan' | 'success' | 'warning' | 'danger';
}) {
  const valueTone =
    tone === 'cyan'
      ? 'text-[var(--j-cyan)]'
      : tone === 'success'
        ? 'text-[var(--j-success)]'
        : tone === 'warning'
          ? 'text-[var(--j-warning)]'
          : tone === 'danger'
            ? 'text-[var(--j-danger)]'
            : 'text-[var(--j-ice)]';

  return (
    <div className="min-w-0 rounded-xl border border-[var(--j-border)] bg-[var(--j-surface)] px-4 py-4 sm:py-3.5 transition-colors hover:border-[var(--j-border-strong)]">
      <div className="flex items-center justify-between gap-2 text-xs text-[var(--j-slate)]">
        <span className="truncate">{label}</span>
        {icon && <span className="shrink-0 text-[var(--j-muted)]">{icon}</span>}
      </div>
      <div className={`mt-2 sm:mt-1.5 text-lg sm:text-xl font-brand font-semibold tabular-nums truncate ${valueTone}`}>
        {value}
      </div>
      {meta && <div className="mt-1.5 sm:mt-1 text-[11px] text-[var(--j-muted)] truncate">{meta}</div>}
    </div>
  );
}

export function ActionButton({
  children,
  onClick,
  variant = 'secondary',
  size = 'sm',
  disabled = false,
  type = 'button',
  title,
  className = '',
}: {
  children: React.ReactNode;
  onClick?: () => void;
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success';
  size?: 'xs' | 'sm' | 'md';
  disabled?: boolean;
  type?: 'button' | 'submit';
  title?: string;
  className?: string;
}) {
  const variants: Record<string, string> = {
    primary: 'bg-[var(--j-cyan)] text-[#07090d] font-semibold hover:brightness-110 border border-transparent',
    secondary:
      'bg-[var(--j-interactive)] text-[var(--j-ice)] border border-[var(--j-border-strong)] hover:border-[var(--j-cyan)]/50',
    ghost: 'bg-transparent text-[var(--j-slate)] border border-transparent hover:bg-[var(--j-interactive)] hover:text-[var(--j-ice)]',
    danger: 'bg-[var(--j-danger)]/12 text-[var(--j-danger)] border border-[var(--j-danger)]/40 hover:bg-[var(--j-danger)]/20',
    success: 'bg-[var(--j-success)]/12 text-[var(--j-success)] border border-[var(--j-success)]/40 hover:bg-[var(--j-success)]/20',
  };
  const sizes: Record<string, string> = {
    xs: 'px-2.5 py-1.5 sm:px-2 sm:py-1 text-[11px] rounded-lg sm:rounded-md',
    sm: 'px-3.5 py-2 sm:px-3 sm:py-1.5 text-xs rounded-lg',
    md: 'px-4 py-2.5 sm:py-2 text-xs rounded-lg',
  };
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={`inline-flex items-center justify-center gap-1.5 whitespace-nowrap font-medium transition-colors cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${variants[variant]} ${sizes[size]} ${className}`}
    >
      {children}
    </button>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center py-10 px-5 text-center rounded-xl border border-dashed border-[var(--j-border)] bg-[var(--j-rail)]/50">
      {icon && <div className="mb-2.5 text-[var(--j-muted)]">{icon}</div>}
      <div className="text-sm font-medium text-[var(--j-ice)] mb-1">{title}</div>
      <div className="text-xs text-[var(--j-muted)] max-w-md leading-relaxed">{description}</div>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function LoadingState({ rows = 3, label = 'Loading workspace data' }: { rows?: number; label?: string }) {
  return (
    <div className="space-y-3" role="status" aria-busy="true" aria-label={label}>
      {Array.from({ length: rows }).map((_, i) => (
        <div
          key={i}
          className="h-16 rounded-xl border border-[var(--j-border)] bg-[var(--j-surface)] animate-pulse"
        />
      ))}
    </div>
  );
}

export function ErrorBanner({
  title = 'Unable to complete request',
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--j-danger)]/35 bg-[var(--j-danger)]/10 px-4 py-3 text-xs text-[var(--j-ice)]"
    >
      <div className="flex items-start gap-2.5 min-w-0">
        <AlertCircle size={15} className="text-[var(--j-danger)] shrink-0 mt-0.5" aria-hidden="true" />
        <div className="min-w-0">
          <div className="font-medium text-[var(--j-danger)]">{title}</div>
          <div className="text-[var(--j-slate)] mt-0.5 break-words">{message}</div>
        </div>
      </div>
      {onRetry && (
        <ActionButton variant="secondary" size="xs" onClick={onRetry}>
          <RefreshCw size={12} /> Retry
        </ActionButton>
      )}
    </div>
  );
}

export function UnavailableState({
  capability,
  reason,
  remediation,
}: {
  capability: string;
  reason: string;
  remediation?: string;
}) {
  return (
    <div className="rounded-xl border border-[var(--j-warning)]/30 bg-[var(--j-warning)]/8 px-4 py-4 text-xs flex items-start gap-3">
      <ShieldOff size={16} className="text-[var(--j-warning)] shrink-0 mt-0.5" aria-hidden="true" />
      <div className="space-y-1">
        <div className="font-medium text-[var(--j-ice)]">{capability} unavailable</div>
        <p className="text-[var(--j-slate)] leading-relaxed">{reason}</p>
        {remediation && <p className="font-mono text-[11px] text-[var(--j-warning)]">{remediation}</p>}
      </div>
    </div>
  );
}

export function OfflineBanner({ onReconnect }: { onReconnect: () => void }) {
  return (
    <div
      role="status"
      className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--j-danger)]/30 bg-[var(--j-danger)]/10 px-4 py-2 text-xs"
    >
      <div className="flex items-center gap-2 text-[var(--j-ice)]">
        <WifiOff size={14} className="text-[var(--j-danger)] shrink-0" aria-hidden="true" />
        <span>
          Backend connection lost. Live telemetry and mutating actions are paused until reconnected.
        </span>
      </div>
      <ActionButton variant="secondary" size="xs" onClick={onReconnect}>
        <RefreshCw size={12} /> Reconnect
      </ActionButton>
    </div>
  );
}

/**
 * Lightweight windowing list for rendering large datasets (logs, tools, memories, 56+ roles)
 * smoothly on integrated graphics without extra dependencies.
 */
export function VirtualList<T>({
  items,
  itemHeight,
  height,
  overscan = 5,
  renderItem,
  empty,
  className = '',
}: {
  items: T[];
  itemHeight: number;
  height: number;
  overscan?: number;
  renderItem: (item: T, index: number) => React.ReactNode;
  empty?: React.ReactNode;
  className?: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const [compactStack, setCompactStack] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth < 768 : false
  );
  const [mobileLimit, setMobileLimit] = useState(40);

  React.useEffect(() => {
    if (typeof window === 'undefined') return;
    const mq = window.matchMedia('(max-width: 767px)');
    const onChange = (e: MediaQueryListEvent) => setCompactStack(e.matches);
    setCompactStack(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  const { startIdx, endIdx, totalHeight } = useMemo(() => {
    const total = items.length * itemHeight;
    const start = Math.max(0, Math.floor(scrollTop / itemHeight) - overscan);
    const visibleCount = Math.ceil(height / itemHeight) + overscan * 2;
    const end = Math.min(items.length, start + visibleCount);
    return { startIdx: start, endIdx: end, totalHeight: total };
  }, [items.length, itemHeight, scrollTop, height, overscan]);

  if (items.length === 0) {
    return <>{empty || null}</>;
  }

  // On mobile viewports, avoid fixed-pixel row height math so multi-line rows
  // flow naturally with breathing room and never overlap or clip.
  if (compactStack) {
    const shown = items.slice(0, mobileLimit);
    return (
      <div
        style={{ maxHeight: Math.max(height, 360), overflowY: 'auto' }}
        className={`space-y-3 pr-0.5 ${className}`}
      >
        {shown.map((item, idx) => (
          <div key={idx} className="min-w-0">
            {renderItem(item, idx)}
          </div>
        ))}
        {items.length > mobileLimit && (
          <button
            type="button"
            onClick={() => setMobileLimit((n) => n + 40)}
            className="w-full py-2.5 rounded-xl border border-[var(--j-border)] bg-[var(--j-rail)] text-xs font-medium text-[var(--j-cyan)] hover:border-[var(--j-cyan)]/40 cursor-pointer"
          >
            Show more ({items.length - mobileLimit} remaining)
          </button>
        )}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
      style={{ height, overflowY: 'auto' }}
      className={`relative ${className}`}
    >
      <div style={{ height: totalHeight, position: 'relative' }}>
        <div style={{ transform: `translateY(${startIdx * itemHeight}px)` }}>
          {items.slice(startIdx, endIdx).map((item, i) => (
            <div key={startIdx + i} style={{ minHeight: itemHeight }}>
              {renderItem(item, startIdx + i)}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
