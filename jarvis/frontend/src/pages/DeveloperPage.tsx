import { useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Code2, FileSearch, GitPullRequest, ShieldAlert, Terminal, Wrench } from 'lucide-react';

export function DeveloperPage() {
  const [indexSummary, setIndexSummary] = useState<any>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [targetFile, setTargetFile] = useState('jarvis/config/settings.py');
  const [bugDesc, setBugDesc] = useState('');
  const [originalSnippet, setOriginalSnippet] = useState('');
  const [proposedSnippet, setProposedSnippet] = useState('');
  const [proposal, setProposal] = useState<any>(null);
  const [devopsAudit, setDevopsAudit] = useState<any>(null);
  const [ciLogs, setCiLogs] = useState('');
  const [ciDiag, setCiDiag] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const handleIndex = async () => {
    setBusy(true);
    const res = await api.post('/api/developer/index', { max_files: 120 });
    setBusy(false);
    if (res.ok) setIndexSummary(res.data);
    else toast({ title: 'Index Failed', description: res.detail, variant: 'destructive' });
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    const res = await api.get<{ matches?: any[] }>(
      `/api/developer/search?query=${encodeURIComponent(searchQuery.trim())}`,
    );
    if (res.ok) setSearchResults(res.data.matches || []);
  };

  const handleProposePatch = async () => {
    if (!targetFile.trim() || !originalSnippet) return;
    setBusy(true);
    const res = await api.post('/api/developer/propose-patch', {
      file_path: targetFile.trim(),
      bug_description: bugDesc || 'Proposed code improvement',
      original_snippet: originalSnippet,
      proposed_snippet: proposedSnippet,
    });
    setBusy(false);
    if (res.ok) setProposal(res.data);
    else toast({ title: 'Diff Failed', description: res.detail, variant: 'destructive' });
  };

  const handleDevopsAudit = async () => {
    setBusy(true);
    const res = await api.post('/api/developer/devops-audit', {});
    setBusy(false);
    if (res.ok) setDevopsAudit(res.data);
    else toast({ title: 'Audit Error', description: res.detail, variant: 'destructive' });
  };

  const handleCiDiag = async () => {
    if (!ciLogs.trim()) return;
    const res = await api.post('/api/developer/ci-diagnose', { logs: ciLogs });
    if (res.ok) setCiDiag(res.data);
  };

  return (
    <PageShell>
      <PageHeader
        title="Developer Studio"
        description="Read-only repository indexing, file:line symbol search, approval-gated diff proposals, and DevOps/CI diagnostics"
        actions={
          <div className="flex gap-2">
            <button
              onClick={handleIndex}
              disabled={busy}
              className="px-3 py-1.5 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs flex items-center gap-1.5"
            >
              <Code2 size={14} /> Index Workspace
            </button>
            <button
              onClick={handleDevopsAudit}
              disabled={busy}
              className="px-3 py-1.5 rounded bg-amber-500/15 border border-amber-500/40 text-amber-300 text-xs flex items-center gap-1.5"
            >
              <ShieldAlert size={14} /> Run DevOps Audit
            </button>
          </div>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Repo Index + Search */}
        <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
          <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
            <FileSearch size={14} /> Codebase Search (File & Line Evidence)
          </h3>
          {indexSummary && (
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <div className="p-2 rounded bg-black/40 border border-white/5">
                <div className="text-lg font-mono text-[var(--accent-cyan)]">{indexSummary.files_indexed}</div>
                <div className="text-[10px] text-zinc-500">Files</div>
              </div>
              <div className="p-2 rounded bg-black/40 border border-white/5">
                <div className="text-lg font-mono text-white">{indexSummary.symbol_count}</div>
                <div className="text-[10px] text-zinc-500">AST Symbols</div>
              </div>
              <div className="p-2 rounded bg-black/40 border border-white/5">
                <div className="text-lg font-mono text-purple-300">{Object.keys(indexSummary.languages || {}).length}</div>
                <div className="text-[10px] text-zinc-500">Languages</div>
              </div>
            </div>
          )}
          <div className="flex gap-2">
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
              placeholder="Search symbol or pattern (e.g., PolicyEngine)..."
              className="flex-1 px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
            />
            <button onClick={handleSearch} className="px-3 py-2 rounded bg-white/10 text-xs text-white hover:bg-white/15">
              Search
            </button>
          </div>
          <div className="max-h-64 overflow-y-auto flex flex-col gap-1.5 font-mono text-[11px]">
            {searchResults.map((m, i) => (
              <div key={i} className="p-2 rounded bg-black/40 border border-white/5">
                <div className="text-[var(--accent-cyan)]">
                  {m.file}:{m.line}
                </div>
                <div className="text-zinc-300 truncate">{m.text}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Patch Proposal (Read-Only Diff + Approval Required) */}
        <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
          <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
            <GitPullRequest size={14} /> Propose Patch & Tests (Approval Required to Apply)
          </h3>
          <input
            value={targetFile}
            onChange={(e) => setTargetFile(e.target.value)}
            placeholder="Relative file path inside workspace"
            className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
          />
          <input
            value={bugDesc}
            onChange={(e) => setBugDesc(e.target.value)}
            placeholder="Bug diagnosis / reason for patch"
            className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white"
          />
          <textarea
            value={originalSnippet}
            onChange={(e) => setOriginalSnippet(e.target.value)}
            rows={2}
            placeholder="Exact original snippet..."
            className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
          />
          <textarea
            value={proposedSnippet}
            onChange={(e) => setProposedSnippet(e.target.value)}
            rows={2}
            placeholder="Proposed replacement snippet..."
            className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
          />
          <button
            onClick={handleProposePatch}
            disabled={busy}
            className="px-3 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs font-medium flex items-center justify-center gap-2"
          >
            <Wrench size={14} /> Generate Unified Diff (No Auto-Write)
          </button>
          {proposal && (
            <div className="flex flex-col gap-2">
              <div className="text-[11px] text-amber-300">
                Approval ID: <span className="font-mono">{proposal.approval_id || 'pending'}</span> — Disk unchanged until approved in Trust Center.
              </div>
              <pre className="p-2.5 rounded bg-black/60 border border-white/10 text-[11px] text-green-300 overflow-x-auto max-h-48">
                {proposal.diff}
              </pre>
            </div>
          )}
        </div>

        {/* DevOps & CI Diagnostics */}
        <div className="lg:col-span-2 p-4 rounded-lg bg-black/35 border border-white/10 grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="flex flex-col gap-2">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Terminal size={14} /> CI/CD Failure Log Diagnosis
            </h3>
            <textarea
              value={ciLogs}
              onChange={(e) => setCiLogs(e.target.value)}
              rows={4}
              placeholder="Paste failing pytest, Docker, or GitHub Actions logs..."
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <button onClick={handleCiDiag} className="px-3 py-1.5 rounded bg-white/10 text-xs text-white w-fit">
              Diagnose CI Log
            </button>
            {ciDiag && (
              <pre className="p-2.5 rounded bg-black/60 text-[11px] text-zinc-200 overflow-x-auto">
                {JSON.stringify(ciDiag, null, 2)}
              </pre>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400">DevOps & Security Findings</h3>
            {devopsAudit ? (
              <pre className="p-2.5 rounded bg-black/60 border border-white/10 text-[11px] text-zinc-200 overflow-auto max-h-64">
                {JSON.stringify(devopsAudit, null, 2)}
              </pre>
            ) : (
              <p className="text-xs text-zinc-500">Click "Run DevOps Audit" to scan Dockerfile, workflows, dependencies, and secret hygiene.</p>
            )}
          </div>
        </div>
      </div>
    </PageShell>
  );
}
