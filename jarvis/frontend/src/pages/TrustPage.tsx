import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Ban, Check, FileCheck2, PauseCircle, PlayCircle, ShieldAlert, ShieldCheck, X } from 'lucide-react';

export function TrustPage() {
  const [approvals, setApprovals] = useState<any[]>([]);
  const [receipts, setReceipts] = useState<any[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [emergency, setEmergency] = useState<any>(null);
  const [revokeToolName, setRevokeToolName] = useState('');

  const loadAll = async () => {
    const [aRes, rRes, lRes, eRes] = await Promise.all([
      api.get<{ approvals?: any[] }>('/api/trust/approvals'),
      api.get<{ receipts?: any[] }>('/api/trust/receipts'),
      api.get<{ logs?: any[] }>('/api/trust/audit-logs'),
      api.get('/api/trust/emergency/status'),
    ]);
    if (aRes.ok) setApprovals(aRes.data.approvals || []);
    if (rRes.ok) setReceipts(rRes.data.receipts || []);
    if (lRes.ok) setAuditLogs(lRes.data.logs || []);
    if (eRes.ok) setEmergency(eRes.data);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const decideApproval = async (approvalId: string, approve: boolean) => {
    const res = await api.post(`/api/trust/approvals/${approvalId}/decide`, { approve });
    if (res.ok) {
      toast({ title: approve ? 'Approved' : 'Rejected', description: `Approval ${approvalId} updated.` });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'Decision Failed', description: res.detail, variant: 'destructive' });
    }
  };

  const togglePause = async () => {
    const nextPaused = !emergency?.autonomous_paused;
    const res = await api.post('/api/trust/emergency/pause', {
      paused: nextPaused,
      reason: nextPaused ? 'Paused by operator in Trust Center' : 'Resumed by operator',
    });
    if (res.ok) {
      toast({ title: nextPaused ? 'Execution Paused' : 'Execution Resumed' });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'Permission Required', description: res.detail, variant: 'destructive' });
    }
  };

  const revokeTool = async () => {
    if (!revokeToolName.trim()) return;
    const res = await api.post('/api/trust/emergency/revoke-tool', {
      tool_name: revokeToolName.trim(),
      revoked: true,
    });
    if (res.ok) {
      setRevokeToolName('');
      toast({ title: 'Tool Revoked', description: `Blocked ${revokeToolName.trim()}` });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="Trust Center"
        description="Durable human-in-the-loop approvals, fail-closed verification receipts, redacted audit trails, and emergency kill switches"
        actions={
          <button
            onClick={togglePause}
            className={`px-3 py-1.5 rounded text-xs font-semibold flex items-center gap-1.5 border ${
              emergency?.autonomous_paused
                ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                : 'bg-red-500/20 border-red-500/40 text-red-300'
            }`}
          >
            {emergency?.autonomous_paused ? <PlayCircle size={14} /> : <PauseCircle size={14} />}
            {emergency?.autonomous_paused ? 'Resume Autonomous Execution' : 'Global Emergency Pause'}
          </button>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        {/* Emergency Status + Tool Revocation */}
        <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="text-xs">
            <div className="text-zinc-400 uppercase tracking-wider mb-1">Emergency Controls</div>
            <div className="flex items-center gap-3">
              <span className={emergency?.autonomous_paused ? 'text-red-400 font-semibold' : 'text-green-400 font-semibold'}>
                Status: {emergency?.autonomous_paused ? 'PAUSED' : 'ACTIVE'}
              </span>
              <span className="text-zinc-400">
                Revoked tools: {(emergency?.revoked_tools || []).join(', ') || 'None'}
              </span>
            </div>
          </div>
          <div className="flex gap-2">
            <input
              value={revokeToolName}
              onChange={(e) => setRevokeToolName(e.target.value)}
              placeholder="Tool name to revoke..."
              className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <button
              onClick={revokeTool}
              className="px-3 py-1.5 rounded bg-red-500/20 border border-red-500/40 text-red-300 text-xs flex items-center gap-1"
            >
              <Ban size={13} /> Revoke Tool
            </button>
          </div>
        </div>

        {/* Durable Approvals */}
        <div className="p-4 rounded-lg bg-black/35 border border-white/10">
          <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-3 flex items-center gap-2">
            <ShieldAlert size={14} /> Durable Human Approvals ({approvals.length})
          </h3>
          {approvals.length === 0 ? (
            <p className="text-xs text-zinc-500">No approval requests recorded.</p>
          ) : (
            <div className="flex flex-col gap-2">
              {approvals.map((a) => (
                <div key={a.id} className="p-3 rounded bg-black/45 border border-white/10 flex flex-col md:flex-row md:items-center justify-between gap-3 text-xs">
                  <div>
                    <div className="font-mono text-white">
                      {a.tool_name} <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 ml-1">{a.risk_level}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-white/10 text-zinc-300 ml-1">{a.status}</span>
                    </div>
                    <div className="text-zinc-400 mt-0.5">{a.reason}</div>
                    <div className="text-[10px] text-zinc-500 font-mono mt-0.5">
                      ID: {a.id} • SHA256: {String(a.args_sha256 || '').slice(0, 16)}...
                    </div>
                  </div>
                  {a.status === 'pending' && (
                    <div className="flex gap-2 shrink-0">
                      <button
                        onClick={() => decideApproval(a.id, true)}
                        className="px-3 py-1.5 rounded bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 flex items-center gap-1"
                      >
                        <Check size={13} /> Approve
                      </button>
                      <button
                        onClick={() => decideApproval(a.id, false)}
                        className="px-3 py-1.5 rounded bg-red-500/20 border border-red-500/40 text-red-300 flex items-center gap-1"
                      >
                        <X size={13} /> Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Receipts + Audit Logs */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-3 flex items-center gap-2">
              <FileCheck2 size={14} /> Verification Receipts ({receipts.length})
            </h3>
            <div className="flex flex-col gap-2 max-h-72 overflow-y-auto text-xs font-mono">
              {receipts.map((r) => (
                <div key={r.id} className="p-2 rounded bg-black/45 border border-white/5">
                  <div className="flex justify-between">
                    <span className="text-white">{r.tool_name}</span>
                    <span className={r.verification_status === 'verified' ? 'text-green-400' : 'text-amber-300'}>
                      {r.verification_status}
                    </span>
                  </div>
                  <div className="text-[10px] text-zinc-500 truncate">{r.id} • {r.created_at}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="p-4 rounded-lg bg-black/35 border border-white/10">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-3 flex items-center gap-2">
              <ShieldCheck size={14} /> Redacted Audit Trail ({auditLogs.length})
            </h3>
            <div className="flex flex-col gap-1.5 max-h-72 overflow-y-auto text-[11px] font-mono">
              {auditLogs.map((l) => (
                <div key={l.id} className="p-2 rounded bg-black/45 border border-white/5 flex justify-between gap-2">
                  <span className="text-zinc-200 truncate">{l.action}</span>
                  <span className={l.outcome === 'denied' || l.outcome === 'failed' ? 'text-red-400' : 'text-zinc-400'}>
                    {l.outcome}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </PageShell>
  );
}
