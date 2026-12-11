import { useState } from 'react';
import Editor from '@monaco-editor/react';
import { Code2, FileSearch, FolderTree, GitBranch, GitPullRequest, ShieldAlert, Terminal } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function DeveloperPage() {
  const [tab, setTab] = useState<'coding' | 'workspace' | 'terminal' | 'devops'>(() =>
    window.location.hash.includes('tab=terminal')
      ? 'terminal'
      : window.location.hash.includes('tab=workspace')
        ? 'workspace'
        : 'coding'
  );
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
  const [worktrees, setWorktrees] = useState<any[]>([]);
  const [testTarget, setTestTarget] = useState('tests/test_companion.py');
  const [testOutput, setTestOutput] = useState<any>(null);
  const [prTitle, setPrTitle] = useState('');
  const [prBundle, setPrBundle] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const handleIndex = async () => {
    setBusy(true);
    const res = await api.get('/api/developer/index?max_files=150');
    setBusy(false);
    if (res.ok) setIndexSummary(res.data);
    else toast({ title: 'Index Failed', description: res.detail, variant: 'destructive' });
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    const res = await api.post('/api/developer/search', { query: searchQuery.trim(), max_hits: 30 });
    if (res.ok) setSearchResults(res.data.hits || []);
  };

  const handleProposePatch = async () => {
    if (!targetFile.trim() || !originalSnippet) return;
    setBusy(true);
    const res = await api.post('/api/developer/patch/propose', {
      file_path: targetFile.trim(),
      bug_description: bugDesc || 'Proposed code improvement',
      target_text: originalSnippet,
      replacement_text: proposedSnippet,
    });
    setBusy(false);
    if (res.ok) setProposal(res.data);
    else toast({ title: 'Diff Failed', description: res.detail, variant: 'destructive' });
  };

  const handleDevopsAudit = async () => {
    setBusy(true);
    const res = await api.get('/api/developer/devops/audit');
    setBusy(false);
    if (res.ok) setDevopsAudit(res.data);
    else toast({ title: 'Audit Error', description: res.detail, variant: 'destructive' });
  };

  const handleCiDiag = async () => {
    if (!ciLogs.trim()) return;
    const res = await api.post('/api/developer/devops/diagnose-log', { log_text: ciLogs });
    if (res.ok) setCiDiag(res.data);
  };

  const handleListWorktrees = async () => {
    const res = await api.get('/api/developer/worktrees');
    if (res.ok) setWorktrees(res.data.worktrees || []);
  };

  const handleRunTests = async () => {
    setBusy(true);
    const res = await api.post('/api/developer/test-run', { test_target: testTarget });
    setBusy(false);
    if (res.ok) setTestOutput(res.data);
    else toast({ title: 'Test Runner', description: res.detail, variant: 'destructive' });
  };

  const handlePreparePR = async () => {
    if (!prTitle.trim()) return;
    const res = await api.post('/api/developer/pr/prepare', { title: prTitle.trim() });
    if (res.ok) setPrBundle(res.data);
  };

  return (
    <AppShell
      title="Engineering Studio"
      subtitle="AST Code Indexing, Monaco Editor, Git Worktrees, Terminal Test Runner & DevOps"
      actions={
        <TabBar
          tabs={[
            { id: 'coding', label: 'Coding & Diff' },
            { id: 'workspace', label: 'Project & Files' },
            { id: 'terminal', label: 'Terminal & Tests' },
            { id: 'devops', label: 'DevOps & PR' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        <PageHeader
          title="Autonomous Software Engineering"
          description="Workspace-jailed repository analysis, approval-gated diffs, isolated git worktrees, and CI diagnostics"
          actions={
            <div className="flex gap-2">
              <button
                type="button"
                onClick={handleIndex}
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-[#5ed0f5]/15 border border-[#5ed0f5]/40 text-[#5ed0f5] text-xs flex items-center gap-1.5"
              >
                <Code2 size={14} /> Index Workspace
              </button>
              <button
                type="button"
                onClick={handleDevopsAudit}
                disabled={busy}
                className="px-3 py-1.5 rounded-lg bg-[#e2b568]/15 border border-[#e2b568]/40 text-[#e2b568] text-xs flex items-center gap-1.5"
              >
                <ShieldAlert size={14} /> DevOps Audit
              </button>
            </div>
          }
        />

        {tab === 'coding' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfaceCard className="lg:col-span-6 space-y-3">
              <div className="text-xs font-medium">Monaco Patch Workspace (Approval-Gated)</div>
              <input
                value={targetFile}
                onChange={(e) => setTargetFile(e.target.value)}
                placeholder="Relative workspace file path"
                className="w-full px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
              />
              <input
                value={bugDesc}
                onChange={(e) => setBugDesc(e.target.value)}
                placeholder="Diagnosis / rationale"
                className="w-full px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
              />
              <div className="text-[11px] font-mono text-[#666d7d]">Original Snippet</div>
              <div className="h-36 rounded-lg overflow-hidden border border-[#252936]">
                <Editor
                  height="100%"
                  defaultLanguage="python"
                  theme="vs-dark"
                  value={originalSnippet}
                  onChange={(v) => setOriginalSnippet(v || '')}
                  options={{ minimap: { enabled: false }, fontSize: 12 }}
                />
              </div>
              <div className="text-[11px] font-mono text-[#666d7d]">Proposed Replacement</div>
              <div className="h-36 rounded-lg overflow-hidden border border-[#252936]">
                <Editor
                  height="100%"
                  defaultLanguage="python"
                  theme="vs-dark"
                  value={proposedSnippet}
                  onChange={(v) => setProposedSnippet(v || '')}
                  options={{ minimap: { enabled: false }, fontSize: 12 }}
                />
              </div>
              <button
                type="button"
                onClick={handleProposePatch}
                disabled={busy}
                className="px-4 py-2 rounded-lg bg-[#5ed0f5] text-[#090b0f] text-xs font-medium"
              >
                Generate Unified Diff
              </button>
            </SurfaceCard>

            <SurfaceCard className="lg:col-span-6 space-y-3">
              <div className="text-xs font-medium">Unified Diff & Code Search</div>
              <div className="flex gap-2">
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search exact symbol or pattern..."
                  className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
                />
                <button
                  type="button"
                  onClick={handleSearch}
                  className="px-3 py-1.5 rounded bg-[#1c202b] border border-[#343949] text-xs flex items-center gap-1"
                >
                  <FileSearch size={13} /> Search
                </button>
              </div>
              {proposal && (
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] overflow-x-auto max-h-56 text-[#68c998]">
                  {proposal.unified_diff}
                </pre>
              )}
              <div className="max-h-72 overflow-y-auto space-y-1.5">
                {searchResults.map((h, i) => (
                  <div key={i} className="p-2.5 rounded bg-[#101218] border border-[#252936] text-xs font-mono">
                    <div className="text-[#5ed0f5]">
                      {h.file}:{h.line}
                    </div>
                    <div className="text-[#9ea5b3] truncate">{h.snippet}</div>
                  </div>
                ))}
              </div>
            </SurfaceCard>
          </div>
        )}

        {tab === 'workspace' && (
          <SurfaceCard className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-medium">
                <FolderTree size={14} className="text-[#5ed0f5]" /> Project Workspace Index
              </div>
              {indexSummary && (
                <StatusPill tone="info">
                  {indexSummary.file_count} files · {indexSummary.symbol_count} AST symbols
                </StatusPill>
              )}
            </div>
            {!indexSummary ? (
              <div className="text-xs text-[#666d7d]">Click "Index Workspace" above to populate project files & AST symbols.</div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="max-h-80 overflow-y-auto space-y-1">
                  {(indexSummary.files || []).map((f: any) => (
                    <div
                      key={f.path}
                      onClick={() => {
                        setTargetFile(f.path);
                        setTab('coding');
                      }}
                      className="px-2.5 py-1.5 rounded bg-[#101218] border border-[#252936] text-xs font-mono cursor-pointer hover:border-[#5ed0f5]"
                    >
                      {f.path}
                    </div>
                  ))}
                </div>
                <div className="max-h-80 overflow-y-auto space-y-1">
                  {(indexSummary.symbols || []).slice(0, 80).map((s: any, idx: number) => (
                    <div key={idx} className="px-2.5 py-1.5 rounded bg-[#101218] border border-[#252936] text-xs font-mono">
                      <span className="text-[#9b8afb]">{s.kind}</span> {s.name}{' '}
                      <span className="text-[#666d7d]">
                        ({s.file}:{s.line})
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </SurfaceCard>
        )}

        {tab === 'terminal' && (
          <SurfaceCard className="space-y-4">
            <div className="flex items-center gap-2 text-xs font-medium">
              <Terminal size={14} className="text-[#68c998]" /> Sandboxed Pytest Runner
            </div>
            <div className="flex gap-2">
              <input
                value={testTarget}
                onChange={(e) => setTestTarget(e.target.value)}
                className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] font-mono text-xs"
              />
              <button
                type="button"
                onClick={handleRunTests}
                disabled={busy}
                className="px-4 py-1.5 rounded bg-[#68c998] text-[#090b0f] font-medium text-xs"
              >
                {busy ? 'Running...' : 'Run Pytest'}
              </button>
            </div>
            {testOutput && (
              <div className="space-y-2">
                <StatusPill tone={testOutput.passed ? 'success' : 'danger'}>
                  Exit code {testOutput.exit_code}
                </StatusPill>
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] max-h-80 overflow-auto">
                  {testOutput.stdout || testOutput.stderr}
                </pre>
              </div>
            )}
          </SurfaceCard>
        )}

        {tab === 'devops' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfaceCard className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium flex items-center gap-1.5">
                  <GitBranch size={14} className="text-[#5ed0f5]" /> Git Worktrees
                </span>
                <button
                  type="button"
                  onClick={handleListWorktrees}
                  className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-xs"
                >
                  List Worktrees
                </button>
              </div>
              <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] overflow-x-auto">
                {JSON.stringify(worktrees, null, 2)}
              </pre>
              <div className="pt-2 border-t border-[#252936] flex gap-2">
                <input
                  value={prTitle}
                  onChange={(e) => setPrTitle(e.target.value)}
                  placeholder="PR Title for diff summary..."
                  className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
                />
                <button
                  type="button"
                  onClick={handlePreparePR}
                  className="px-3 py-1.5 rounded bg-[#5ed0f5] text-[#090b0f] text-xs font-medium flex items-center gap-1"
                >
                  <GitPullRequest size={12} /> Prepare PR
                </button>
              </div>
              {prBundle && (
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] overflow-x-auto">
                  {JSON.stringify(prBundle, null, 2)}
                </pre>
              )}
            </SurfaceCard>

            <SurfaceCard className="space-y-3">
              <div className="text-xs font-medium">CI Log Diagnosis & DevOps Audit</div>
              <textarea
                rows={4}
                value={ciLogs}
                onChange={(e) => setCiLogs(e.target.value)}
                placeholder="Paste failing pytest, ruff, or Docker build logs..."
                className="w-full px-3 py-2 rounded bg-[#090b0f] border border-[#252936] font-mono text-xs"
              />
              <button
                type="button"
                onClick={handleCiDiag}
                className="px-3 py-1.5 rounded bg-[#1c202b] border border-[#343949] text-xs"
              >
                Diagnose CI Log
              </button>
              {(ciDiag || devopsAudit) && (
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] max-h-64 overflow-auto">
                  {JSON.stringify(ciDiag || devopsAudit, null, 2)}
                </pre>
              )}
            </SurfaceCard>
          </div>
        )}
      </div>
    </AppShell>
  );
}
