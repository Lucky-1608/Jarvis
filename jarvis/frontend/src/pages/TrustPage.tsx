import { useCallback, useEffect, useState } from 'react';
import {
  Ban,
  Check,
  FileCheck2,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  X,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  LoadingState,
  MetricTile,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { useJarvisStore } from '../store/jarvisStore';

interface AuditEntry {
  id: string | number;
  action: string;
  outcome: string;
}

interface Receipt {
  id: string;
  action_type: string;
  status: string;
  created_at: string;
}

export function TrustPage() {
  const [tab, setTab] = useState<'approvals' | 'security'>(() =>
    window.location.hash.includes('tab=security') ? 'security' : 'approvals'
  );
  const [approvals, setApprovals] = useState<any[]>([]);
  const [receipts, setReceipts] = useState<Receipt[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [emergency, setEmergency] = useState<any>(null);
  const [revokeToolName, setRevokeToolName] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const setPendingApprovalsCount = useJarvisStore((s) => s.setPendingApprovalsCount);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [aRes, rRes, lRes, eRes] = await Promise.all([
      api.get<{ approvals?: any[] }>('/api/trust/approvals'),
      api.get<{ receipts?: Receipt[] }>('/api/trust/receipts'),
      api.get<{ events?: AuditEntry[]; logs?: AuditEntry[]; entries?: AuditEntry[] }>('/api/trust/audit'),
      api.get('/api/trust/emergency/status'),
    ]);
    for (const res of [aRes, rRes, lRes, eRes]) {
      if (!res.ok) {
        setError(res.detail || 'Some trust and security data is unavailable.');
        break;
      }
    }
    if (!aRes.ok) setApprovals([]);
    if (!rRes.ok) setReceipts([]);
    if (!lRes.ok) setAuditLogs([]);
    if (aRes.ok) {
      const list = aRes.data.approvals || [];
      setApprovals(list);
      setPendingApprovalsCount(list.filter((x) => x.status === 'pending').length);
    }
    if (rRes.ok) setReceipts(rRes.data.receipts || []);
    if (lRes.ok) setAuditLogs(lRes.data.events || lRes.data.logs || lRes.data.entries || []);
    if (eRes.ok) setEmergency(eRes.data);
    setLoading(false);
  }, [setPendingApprovalsCount]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=security')) setTab('security');
      else if (window.location.hash.includes('tab=approvals')) setTab('approvals');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const decideApproval = async (approvalId: string, approve: boolean) => {
    const endpoint = approve
      ? `/api/trust/approvals/${encodeURIComponent(approvalId)}/approve`
      : `/api/trust/approvals/${encodeURIComponent(approvalId)}/reject`;
    const res = await api.post(endpoint, {});
    if (res.ok) {
      toast({ title: approve ? 'Approved' : 'Rejected', description: `Approval ${approvalId} updated.` });
      await loadAll();
    } else {
      toast({ title: 'Decision failed', description: res.detail, variant: 'destructive' });
    }
  };

  const togglePause = async () => {
    const isPaused = Boolean(emergency?.autonomous_paused);
    const endpoint = isPaused ? '/api/trust/emergency/resume' : '/api/trust/emergency/pause';
    const res = await api.post(endpoint, {
      reason: isPaused ? 'Resumed by operator in Security Center' : 'Paused by operator in Security Center',
    });
    if (res.ok) {
      toast({ title: isPaused ? 'Execution resumed' : 'Autonomous execution paused' });
      await loadAll();
    } else {
      toast({ title: 'Permission required', description: res.detail, variant: 'destructive' });
    }
  };

  const revokeTool = async () => {
    if (!revokeToolName.trim()) return;
    const res = await api.post('/api/trust/emergency/revoke-tool', {
      tool_name: revokeToolName.trim(),
    });
    if (res.ok) {
      toast({ title: 'Tool revoked', description: `Blocked ${revokeToolName.trim()}` });
      setRevokeToolName('');
      await loadAll();
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const restoreTool = async (toolName: string) => {
    const res = await api.post('/api/trust/emergency/restore-tool', { tool_name: toolName });
    if (res.ok) {
      toast({ title: 'Tool restored', description: toolName });
      await loadAll();
    } else {
      toast({ title: 'Restore failed', description: res.detail, variant: 'destructive' });
    }
  };

  const pendingCount = approvals.filter((a) => a.status === 'pending').length;

  return (
    <AppShell
      title="Approvals & Security Center"
      subtitle="Human-in-the-loop approvals, fail-closed verification receipts, redacted audit log & kill switches"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton
            size="xs"
            variant={emergency?.autonomous_paused ? 'success' : 'danger'}
            onClick={() => void togglePause()}
          >
            {emergency?.autonomous_paused ? <PlayCircle size={13} /> : <PauseCircle size={13} />}
            <span className="hidden sm:inline">{emergency?.autonomous_paused ? 'Resume' : 'Pause Runtime'}</span>
          </ActionButton>
          <ActionButton size="xs" variant="ghost" onClick={() => void loadAll()} title="Refresh">
            <RefreshCw size={13} />
          </ActionButton>
        </div>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'approvals', label: 'Approval Center', count: pendingCount },
            { id: 'security', label: 'Security & Audit', count: auditLogs.length },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          <MetricTile
            label="Pending Approvals"
            value={pendingCount}
            tone={pendingCount > 0 ? 'warning' : 'success'}
            icon={<ShieldAlert size={14} />}
          />
          <MetricTile
            label="Runtime Gate"
            value={emergency?.autonomous_paused ? 'Paused' : 'Active'}
            tone={emergency?.autonomous_paused ? 'danger' : 'success'}
            icon={<ShieldCheck size={14} />}
          />
          <MetricTile label="Verification Receipts" value={receipts.length} icon={<FileCheck2 size={14} />} />
          <MetricTile label="Revoked Tools" value={(emergency?.revoked_tools || []).length} icon={<Ban size={14} />} />
        </div>

        {loading ? (
          <LoadingState rows={3} label="Loading security center" />
        ) : tab === 'approvals' ? (
          <SurfacePanel
            title="Durable Human Approvals"
            subtitle="Single-use SHA-256 argument-bound approval requests"
          >
            {approvals.length === 0 ? (
              <EmptyState
                title="No approval requests recorded"
                description="High-risk tool invocations (desktop typing, shell commands, external writes) queue here for operator sign-off."
              />
            ) : (
              <div className="space-y-2.5">
                {approvals.map((a) => (
                  <SurfaceCard
                    key={a.id}
                    className="flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-medium text-[var(--j-ice)]">{a.tool_name}</span>
                        <StatusPill tone={a.risk_level === 'high' ? 'danger' : 'warning'}>{a.risk_level}</StatusPill>
                        <StatusPill
                          tone={
                            a.status === 'approved'
                              ? 'success'
                              : a.status === 'rejected'
                                ? 'danger'
                                : 'warning'
                          }
                          dot
                        >
                          {a.status}
                        </StatusPill>
                      </div>
                      {a.status === 'pending' && (
                        <pre className="max-h-40 overflow-auto whitespace-pre-wrap break-all font-mono text-[var(--j-ice)]">
                          {JSON.stringify({ target: a.target_resource, arguments: a.redacted_args }, null, 2)}
                        </pre>
                      )}
                      {a.reason && <div className="text-[var(--j-slate)]">{a.reason}</div>}
                      <div className="text-[10.5px] font-mono text-[var(--j-muted)]">
                        ID: {a.id} · SHA-256: {String(a.args_sha256 || '').slice(0, 16)}…
                      </div>
                    </div>
                    {a.status === 'pending' && (
                      <div className="flex gap-2 shrink-0">
                        <ActionButton size="xs" variant="success" onClick={() => void decideApproval(a.id, true)}>
                          <Check size={12} /> Approve
                        </ActionButton>
                        <ActionButton size="xs" variant="danger" onClick={() => void decideApproval(a.id, false)}>
                          <X size={12} /> Reject
                        </ActionButton>
                      </div>
                    )}
                  </SurfaceCard>
                ))}
              </div>
            )}
          </SurfacePanel>
        ) : (
          <div className="space-y-5">
            <SurfacePanel title="Tool Revocation & Emergency Controls" subtitle="Immediately block or restore specific tools across all agents">
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  <input
                    value={revokeToolName}
                    onChange={(e) => setRevokeToolName(e.target.value)}
                    placeholder="Tool identifier to revoke (e.g. desktop_keyboard_type)..."
                    aria-label="Tool name to revoke"
                    className="w-full sm:w-auto sm:flex-1 sm:min-w-[220px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  />
                  <ActionButton variant="danger" onClick={() => void revokeTool()} disabled={!revokeToolName.trim()}>
                    <Ban size={13} /> Revoke Tool
                  </ActionButton>
                </div>

                {(emergency?.revoked_tools || []).length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {(emergency.revoked_tools as string[]).map((toolName) => (
                      <div
                        key={toolName}
                        className="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[var(--j-danger)]/10 border border-[var(--j-danger)]/35 text-xs font-mono text-[var(--j-danger)]"
                      >
                        <span>{toolName}</span>
                        <button
                          type="button"
                          onClick={() => void restoreTool(toolName)}
                          className="text-[var(--j-ice)] hover:text-[var(--j-success)] cursor-pointer"
                          title={`Restore ${toolName}`}
                        >
                          <RotateCcw size={12} />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SurfacePanel title={`Verification Receipts (${receipts.length})`} subtitle="Truth-sealed post-execution verification records">
                {receipts.length === 0 ? (
                  <EmptyState title="No receipts yet" description="Verified tool runs record fail-closed receipts here." />
                ) : (
                  <div className="space-y-2 max-h-80 overflow-y-auto text-xs font-mono">
                    {receipts.map((r) => (
                      <div key={r.id} className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                        <div className="flex justify-between items-center gap-2">
                          <span className="text-[var(--j-ice)] truncate">{r.action_type}</span>
                          <StatusPill tone={r.status === 'verified' ? 'success' : 'warning'}>
                            {r.status}
                          </StatusPill>
                        </div>
                        <div className="text-[10px] text-[var(--j-muted)] truncate mt-1">
                          {r.id} · {r.created_at}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </SurfacePanel>

              <SurfacePanel title={`Redacted Audit Trail (${auditLogs.length})`} subtitle="All policy decisions with secrets stripped">
                {auditLogs.length === 0 ? (
                  <EmptyState title="No audit events yet" description="Authorized and denied security decisions are logged here." />
                ) : (
                  <div className="space-y-1.5 max-h-80 overflow-y-auto text-[11px] font-mono">
                    {auditLogs.map((l) => (
                      <div
                        key={l.id}
                        className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex justify-between items-center gap-2"
                      >
                        <span className="text-[var(--j-ice)] truncate">{l.action}</span>
                        <StatusPill tone={l.outcome === 'denied' || l.outcome === 'failed' ? 'danger' : 'neutral'}>
                          {l.outcome}
                        </StatusPill>
                      </div>
                    ))}
                  </div>
                )}
              </SurfacePanel>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
