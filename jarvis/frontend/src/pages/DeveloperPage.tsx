import { useEffect, useMemo, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  Code2,
  FileCode2,
  FileSearch,
  FolderTree,
  GitBranch,
  GitPullRequest,
  Play,
  ShieldAlert,
  Terminal,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { MarkdownRenderer } from '../components/ui/MarkdownRenderer';
import {
  ActionButton,
  EmptyState,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
  VirtualList,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

function detectLanguage(path: string): string {
  if (path.endsWith('.ts') || path.endsWith('.tsx')) return 'typescript';
  if (path.endsWith('.js') || path.endsWith('.jsx')) return 'javascript';
  if (path.endsWith('.json')) return 'json';
  if (path.endsWith('.css')) return 'css';
  if (path.endsWith('.md')) return 'markdown';
  if (path.endsWith('.sql')) return 'sql';
  return 'python';
}

export function DeveloperPage() {
  const [tab, setTab] = useState<'coding' | 'workspace' | 'terminal' | 'devops'>(() =>
    window.location.hash.includes('tab=terminal')
      ? 'terminal'
      : window.location.hash.includes('tab=workspace')
        ? 'workspace'
        : 'coding'
  );
  const [indexSummary, setIndexSummary] = useState<any>(null);
  const [fileFilter, setFileFilter] = useState('');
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
  const [useMonaco, setUseMonaco] = useState(false);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=terminal')) setTab('terminal');
      else if (window.location.hash.includes('tab=workspace')) setTab('workspace');
      else if (window.location.hash.split('?')[0] === '#/developer') setTab('coding');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const handleIndex = async () => {
    setBusy(true);
    const res = await api.get('/api/developer/index?max_files=200');
    setBusy(false);
    if (res.ok) setIndexSummary(res.data);
    else toast({ title: 'Index failed', description: res.detail, variant: 'destructive' });
  };

  const handleSearch = async () => {
    if (!searchQuery.trim()) return;
    const res = await api.post('/api/developer/search', { query: searchQuery.trim(), max_hits: 40 });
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
    else toast({ title: 'Diff failed', description: res.detail, variant: 'destructive' });
  };

  const handleDevopsAudit = async () => {
    setBusy(true);
    const res = await api.get('/api/developer/devops/audit');
    setBusy(false);
    if (res.ok) setDevopsAudit(res.data);
    else toast({ title: 'Audit error', description: res.detail, variant: 'destructive' });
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
    else toast({ title: 'Test runner', description: res.detail, variant: 'destructive' });
  };

  const handlePreparePR = async () => {
    if (!prTitle.trim()) return;
    const res = await api.post('/api/developer/pr/prepare', { title: prTitle.trim() });
    if (res.ok) setPrBundle(res.data);
  };

  const filteredFiles = useMemo(() => {
    const list = indexSummary?.files || [];
    const q = fileFilter.trim().toLowerCase();
    if (!q) return list;
    return list.filter((f: any) => String(f.path || '').toLowerCase().includes(q));
  }, [indexSummary, fileFilter]);

  const editorLang = detectLanguage(targetFile);

  return (
    <AppShell
      title="Engineering Studio"
      subtitle="Code diff workspace, project & file explorer, sandboxed terminal runner, and DevOps"
      actions={
        <ActionButton size="xs" variant="secondary" onClick={() => void handleIndex()} disabled={busy}>
          <Code2 size={13} /> Index
        </ActionButton>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'coding', label: 'Coding Workspace' },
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
        {tab === 'coding' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel
              className="lg:col-span-6"
              title="Patch Workspace"
              subtitle="Workspace-jailed, approval-gated unified diff generator"
              action={
                <ActionButton size="xs" variant="ghost" onClick={() => setUseMonaco((v) => !v)}>
                  {useMonaco ? 'Switch to Local Editor' : 'Load Monaco (CDN)'}
                </ActionButton>
              }
            >
              <div className="space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <input
                    value={targetFile}
                    onChange={(e) => setTargetFile(e.target.value)}
                    placeholder="Relative workspace file path"
                    aria-label="Target file path"
                    className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  />
                  <input
                    value={bugDesc}
                    onChange={(e) => setBugDesc(e.target.value)}
                    placeholder="Change rationale"
                    aria-label="Change rationale"
                    className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                </div>

                <div className="space-y-1">
                  <div className="text-[11px] font-mono text-[var(--j-muted)]">Original snippet ({editorLang})</div>
                  {useMonaco ? (
                    <div className="h-40 rounded-lg overflow-hidden border border-[var(--j-border)]">
                      <Editor
                        height="100%"
                        language={editorLang}
                        theme="vs-dark"
                        value={originalSnippet}
                        onChange={(v) => setOriginalSnippet(v || '')}
                        options={{ minimap: { enabled: false }, fontSize: 12, scrollBeyondLastLine: false }}
                      />
                    </div>
                  ) : (
                    <textarea
                      rows={6}
                      spellCheck={false}
                      value={originalSnippet}
                      onChange={(e) => setOriginalSnippet(e.target.value)}
                      placeholder="Paste exact original code snippet to replace..."
                      aria-label="Original code snippet"
                      className="w-full px-3 py-2 rounded-lg bg-[#07090d] border border-[var(--j-border)] focus:border-[var(--j-cyan)] font-mono text-xs text-[var(--j-ice)] resize-y focus:outline-none"
                    />
                  )}
                </div>

                <div className="space-y-1">
                  <div className="text-[11px] font-mono text-[var(--j-muted)]">Proposed replacement</div>
                  {useMonaco ? (
                    <div className="h-40 rounded-lg overflow-hidden border border-[var(--j-border)]">
                      <Editor
                        height="100%"
                        language={editorLang}
                        theme="vs-dark"
                        value={proposedSnippet}
                        onChange={(v) => setProposedSnippet(v || '')}
                        options={{ minimap: { enabled: false }, fontSize: 12, scrollBeyondLastLine: false }}
                      />
                    </div>
                  ) : (
                    <textarea
                      rows={6}
                      spellCheck={false}
                      value={proposedSnippet}
                      onChange={(e) => setProposedSnippet(e.target.value)}
                      placeholder="Enter proposed replacement code..."
                      aria-label="Proposed replacement code"
                      className="w-full px-3 py-2 rounded-lg bg-[#07090d] border border-[var(--j-border)] focus:border-[var(--j-cyan)] font-mono text-xs text-[var(--j-ice)] resize-y focus:outline-none"
                    />
                  )}
                </div>

                <ActionButton
                  variant="primary"
                  onClick={() => void handleProposePatch()}
                  disabled={busy || !targetFile.trim() || !originalSnippet}
                >
                  Generate Unified Diff
                </ActionButton>
              </div>
            </SurfacePanel>

            <SurfacePanel className="lg:col-span-6" title="Code Search & Unified Diff" subtitle="Search workspace symbols and inspect generated patches">
              <div className="space-y-3">
                <div className="flex gap-2">
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && void handleSearch()}
                    placeholder="Search exact symbol, class, or pattern..."
                    aria-label="Search codebase"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  />
                  <ActionButton variant="secondary" onClick={() => void handleSearch()}>
                    <FileSearch size={13} /> Search
                  </ActionButton>
                </div>

                {proposal && (
                  <pre className="p-3 rounded-lg bg-[#07090d] border border-[var(--j-success)]/35 font-mono text-[11px] overflow-x-auto max-h-56 text-[var(--j-success)]">
                    {proposal.unified_diff}
                  </pre>
                )}

                {searchResults.length === 0 ? (
                  <EmptyState
                    title="Ready to search workspace"
                    description="Query any function, class, route, or identifier to locate exact file lines."
                  />
                ) : (
                  <div className="max-h-80 overflow-y-auto space-y-1.5">
                    {searchResults.map((h, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() => setTargetFile(h.file)}
                        className="w-full text-left p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] hover:border-[var(--j-cyan)]/40 text-xs font-mono cursor-pointer"
                      >
                        <div className="text-[var(--j-cyan)]">
                          {h.file}:{h.line}
                        </div>
                        <div className="text-[var(--j-slate)] truncate mt-0.5">{h.snippet}</div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>
          </div>
        )}

        {tab === 'workspace' && (
          <SurfacePanel
            title="Project & File Explorer"
            subtitle="Workspace file tree and parsed Python/TypeScript AST symbols"
            action={
              <div className="flex items-center gap-2">
                {indexSummary && (
                  <StatusPill tone="info">
                    {indexSummary.file_count} files · {indexSummary.symbol_count} symbols
                  </StatusPill>
                )}
                <ActionButton size="xs" variant="primary" onClick={() => void handleIndex()} disabled={busy}>
                  <FolderTree size={12} /> {busy ? 'Indexing...' : 'Index Project'}
                </ActionButton>
              </div>
            }
          >
            {!indexSummary ? (
              <EmptyState
                title="Workspace index not loaded"
                description="Click Index Project to scan authorized repository files and AST symbol definitions."
                action={
                  <ActionButton variant="primary" onClick={() => void handleIndex()}>
                    Index Project
                  </ActionButton>
                }
              />
            ) : (
              <div className="space-y-3">
                <input
                  value={fileFilter}
                  onChange={(e) => setFileFilter(e.target.value)}
                  placeholder="Filter workspace files..."
                  aria-label="Filter project files"
                  className="w-full max-w-md px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                />
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] overflow-hidden">
                    <div className="px-3 py-2 border-b border-[var(--j-border)] text-[11px] font-mono text-[var(--j-muted)]">
                      Files ({filteredFiles.length})
                    </div>
                    <VirtualList
                      items={filteredFiles}
                      itemHeight={36}
                      height={360}
                      renderItem={(f: any) => (
                        <button
                          type="button"
                          onClick={() => {
                            setTargetFile(f.path);
                            setTab('coding');
                          }}
                          className="w-full h-9 px-3 flex items-center gap-2 border-b border-[var(--j-border)]/50 text-left text-xs font-mono text-[var(--j-ice)] hover:bg-[var(--j-interactive)] cursor-pointer truncate"
                        >
                          <FileCode2 size={13} className="text-[var(--j-cyan)] shrink-0" />
                          <span className="truncate">{f.path}</span>
                        </button>
                      )}
                    />
                  </div>
                  <div className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] overflow-hidden">
                    <div className="px-3 py-2 border-b border-[var(--j-border)] text-[11px] font-mono text-[var(--j-muted)]">
                      AST Symbols ({(indexSummary.symbols || []).length})
                    </div>
                    <VirtualList
                      items={(indexSummary.symbols || []).slice(0, 200)}
                      itemHeight={36}
                      height={360}
                      renderItem={(s: any) => (
                        <div className="h-9 px-3 flex items-center justify-between gap-2 border-b border-[var(--j-border)]/50 text-xs font-mono">
                          <span className="truncate">
                            <span className="text-[var(--j-violet)]">{s.kind}</span> {s.name}
                          </span>
                          <span className="text-[10px] text-[var(--j-muted)] shrink-0">
                            {s.file}:{s.line}
                          </span>
                        </div>
                      )}
                    />
                  </div>
                </div>
              </div>
            )}
          </SurfacePanel>
        )}

        {tab === 'terminal' && (
          <SurfacePanel
            title="Terminal Workspace & Pytest Runner"
            subtitle="Sandboxed test execution inside the repository boundary"
            action={<Terminal size={15} className="text-[var(--j-success)]" />}
          >
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <input
                  value={testTarget}
                  onChange={(e) => setTestTarget(e.target.value)}
                  aria-label="Pytest target path"
                  className="flex-1 min-w-[220px] px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-xs text-[var(--j-ice)]"
                />
                <ActionButton variant="success" onClick={() => void handleRunTests()} disabled={busy}>
                  <Play size={12} /> {busy ? 'Running...' : 'Run Pytest'}
                </ActionButton>
              </div>
              {testOutput ? (
                <div className="space-y-2">
                  <div className="flex items-center gap-2">
                    <StatusPill tone={testOutput.passed ? 'success' : 'danger'} dot>
                      Exit code {testOutput.exit_code}
                    </StatusPill>
                  </div>
                  <pre className="p-4 rounded-xl bg-[#07090d] border border-[var(--j-border)] font-mono text-[11.5px] leading-relaxed max-h-[420px] overflow-auto text-[var(--j-ice)]">
                    {testOutput.stdout || testOutput.stderr || 'No console output.'}
                  </pre>
                </div>
              ) : (
                <EmptyState
                  title="Console idle"
                  description="Specify a test file or folder above and run sandboxed pytest verification."
                />
              )}
            </div>
          </SurfacePanel>
        )}

        {tab === 'devops' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfacePanel
              title="Git Worktrees & PR Preparation"
              subtitle="Isolated git worktree inspection and pull request summary"
              action={
                <ActionButton size="xs" variant="secondary" onClick={() => void handleListWorktrees()}>
                  <GitBranch size={12} /> List Worktrees
                </ActionButton>
              }
            >
              <div className="space-y-3">
                {worktrees.length === 0 ? (
                  <p className="text-xs text-[var(--j-muted)]">Click List Worktrees to inspect active git worktrees.</p>
                ) : (
                  <div className="space-y-1.5">
                    {worktrees.map((w, i) => (
                      <SurfaceCard key={i} className="p-2.5 text-xs font-mono">
                        <div className="text-[var(--j-cyan)] truncate">{w.path || JSON.stringify(w)}</div>
                        {w.branch && <div className="text-[10px] text-[var(--j-muted)]">{w.branch}</div>}
                      </SurfaceCard>
                    ))}
                  </div>
                )}

                <div className="pt-3 border-t border-[var(--j-border)] flex gap-2">
                  <input
                    value={prTitle}
                    onChange={(e) => setPrTitle(e.target.value)}
                    placeholder="PR title for diff summary..."
                    aria-label="Pull request title"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <ActionButton variant="primary" onClick={() => void handlePreparePR()} disabled={!prTitle.trim()}>
                    <GitPullRequest size={12} /> Prepare PR
                  </ActionButton>
                </div>

                {prBundle && (
                  <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                    {prBundle.body ? (
                      <MarkdownRenderer content={String(prBundle.body)} className="text-xs" />
                    ) : (
                      <pre className="font-mono text-[11px] overflow-x-auto text-[var(--j-slate)]">
                        {JSON.stringify(prBundle, null, 2)}
                      </pre>
                    )}
                  </div>
                )}
              </div>
            </SurfacePanel>

            <SurfacePanel
              title="CI Log Diagnosis & DevOps Audit"
              action={
                <ActionButton size="xs" variant="secondary" onClick={() => void handleDevopsAudit()} disabled={busy}>
                  <ShieldAlert size={12} /> Run Audit
                </ActionButton>
              }
            >
              <div className="space-y-3">
                <textarea
                  rows={5}
                  value={ciLogs}
                  onChange={(e) => setCiLogs(e.target.value)}
                  placeholder="Paste failing pytest, ruff, tsc, or Docker build logs..."
                  aria-label="CI logs input"
                  className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-xs text-[var(--j-ice)]"
                />
                <ActionButton variant="secondary" onClick={() => void handleCiDiag()} disabled={!ciLogs.trim()}>
                  Diagnose CI Log
                </ActionButton>
                {(ciDiag || devopsAudit) && (
                  <pre className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[11px] max-h-64 overflow-auto text-[var(--j-slate)]">
                    {JSON.stringify(ciDiag || devopsAudit, null, 2)}
                  </pre>
                )}
              </div>
            </SurfacePanel>
          </div>
        )}
      </div>
    </AppShell>
  );
}
