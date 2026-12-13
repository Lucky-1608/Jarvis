import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bookmark,
  BookOpen,
  Download,
  FileText,
  Plus,
  Search,
  Sparkles,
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
} from '../components/ui/WorkspacePrimitives';
import { api, getAccessToken, getApiKey, getBaseUrl } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function ResearchPage() {
  const [tab, setTab] = useState<'investigate' | 'bookmarks' | 'universal'>('investigate');
  const [query, setQuery] = useState('');
  const [docTitle, setDocTitle] = useState('');
  const [docContent, setDocContent] = useState('');
  const [synthesize, setSynthesize] = useState(false);
  const [useWeb, setUseWeb] = useState(false);
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [markdown, setMarkdown] = useState<string>('');

  // Bookmarks
  const [bookmarks, setBookmarks] = useState<any[]>([]);
  const [bmTitle, setBmTitle] = useState('');
  const [bmRef, setBmRef] = useState('');
  const [bmCollection, setBmCollection] = useState('engineering');
  const [bmNotes, setBmNotes] = useState('');

  // Universal Search
  const [uniQuery, setUniQuery] = useState('');
  const [uniResults, setUniResults] = useState<any>(null);

  const loadAll = async () => {
    const [hRes, bRes] = await Promise.all([
      api.get<{ sessions?: any[] }>('/api/research/sessions'),
      api.get<{ bookmarks?: any[] }>('/api/research/bookmarks'),
    ]);
    if (hRes.ok) setHistory(hRes.data.sessions || []);
    if (bRes.ok) setBookmarks(bRes.data.bookmarks || []);
  };

  useEffect(() => {
    void loadAll();
  }, []);

  const handleRunResearch = async () => {
    if (!query.trim()) return;
    setLoading(true);
    setMarkdown('');
    try {
      const documents = docContent.trim()
        ? [{ title: docTitle.trim() || 'Uploaded Document', content: docContent.trim() }]
        : [];
      const res = await api.post('/api/research/run', {
        query: query.trim(),
        documents,
        enable_web: useWeb,
        enable_synthesis: synthesize,
      });
      if (res.ok) {
        setReport(res.data);
        await loadAll();
      } else {
        toast({ title: 'Research error', description: res.detail, variant: 'destructive' });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleExportMarkdown = async (sessionId: string) => {
    try {
      const base = await getBaseUrl();
      const headers: Record<string, string> = {};
      const token = getAccessToken();
      const key = getApiKey();
      if (token) headers['Authorization'] = `Bearer ${token}`;
      else if (key) headers['X-API-Key'] = key;

      const res = await fetch(`${base}/api/research/sessions/${encodeURIComponent(sessionId)}/export.md`, {
        headers,
      });
      if (!res.ok) {
        toast({ title: 'Export failed', description: `HTTP ${res.status}`, variant: 'destructive' });
        return;
      }
      const text = await res.text();
      setMarkdown(text);
      const blob = new Blob([text], { type: 'text/markdown' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `jarvis-research-${sessionId}.md`;
      a.click();
      URL.revokeObjectURL(url);
      toast({ title: 'Markdown exported' });
    } catch (err: any) {
      toast({ title: 'Export failed', description: err?.message || 'Network error', variant: 'destructive' });
    }
  };

  const handleAddBookmark = async () => {
    if (bmTitle.trim().length < 2 || !bmRef.trim()) return;
    const res = await api.post('/api/research/bookmarks', {
      title: bmTitle.trim(),
      url_or_ref: bmRef.trim(),
      collection: bmCollection.trim() || 'general',
      notes: bmNotes.trim(),
    });
    if (res.ok) {
      setBmTitle('');
      setBmRef('');
      setBmNotes('');
      toast({ title: 'Bookmark saved' });
      await loadAll();
    } else {
      toast({ title: 'Bookmark error', description: res.detail, variant: 'destructive' });
    }
  };

  const handleUniversalSearch = async () => {
    if (uniQuery.trim().length < 2) return;
    const res = await api.post('/api/research/search-all', { query: uniQuery.trim() });
    if (res.ok) setUniResults(res.data);
  };

  return (
    <AppShell
      title="Research Lab"
      subtitle="Multi-source evidence synthesis, citations, contradiction checks, bookmarks & universal search"
      subbar={
        <TabBar
          tabs={[
            { id: 'investigate', label: 'Deep Research', count: history.length },
            { id: 'bookmarks', label: 'Bookmarks', count: bookmarks.length },
            { id: 'universal', label: 'Universal Search' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {tab === 'investigate' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8 space-y-4">
              <SurfacePanel title="Grounded Investigation" subtitle="Cross-check pasted documents, memory, and SSRF-guarded web sources">
                <div className="space-y-3">
                  <input
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Research question (e.g., Compare API rate limits and fallback guarantees)..."
                    aria-label="Research question"
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] text-xs text-[var(--j-ice)]"
                  />
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <input
                      value={docTitle}
                      onChange={(e) => setDocTitle(e.target.value)}
                      placeholder="Optional source document title..."
                      className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    />
                    <label className="flex items-center gap-2 text-xs text-[var(--j-slate)] px-2 cursor-pointer">
                      <input type="checkbox" checked={useWeb} onChange={(e) => setUseWeb(e.target.checked)} />
                      Include live web search
                    </label>
                    <label className="flex items-center gap-2 text-xs">
                      <input type="checkbox" checked={synthesize} onChange={(e) => setSynthesize(e.target.checked)} />
                      Send excerpts to the configured model for a summary
                    </label>
                  </div>
                  <textarea
                    value={docContent}
                    onChange={(e) => setDocContent(e.target.value)}
                    rows={4}
                    placeholder="Optional source document excerpt to index and cross-check..."
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  />
                  <div className="flex justify-end">
                    <ActionButton variant="primary" onClick={() => void handleRunResearch()} disabled={loading || !query.trim()}>
                      <Search size={13} /> {loading ? 'Investigating...' : 'Run Research'}
                    </ActionButton>
                  </div>
                </div>
              </SurfacePanel>

              {report && (
                <SurfacePanel
                  title="Evidence-Backed Report"
                  action={
                    report.session_id && (
                      <ActionButton size="xs" variant="secondary" onClick={() => void handleExportMarkdown(report.session_id)}>
                        <Download size={12} /> Export Markdown
                      </ActionButton>
                    )
                  }
                >
                  <div className="space-y-4">
                    {report.sub_questions?.length > 0 && (
                      <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs">
                        <div className="font-medium text-[var(--j-slate)] mb-1">Decomposed sub-questions</div>
                        <ul className="list-disc pl-4 space-y-0.5 text-[var(--j-ice)]">
                          {report.sub_questions.map((sq: string, i: number) => (
                            <li key={i}>{sq}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div className="p-4 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                      <MarkdownRenderer content={report.report_markdown || report.summary || 'No evidence found.'} />
                    </div>

                    {report.contradictions?.length > 0 && (
                      <div className="p-3 rounded-lg bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/35 text-xs">
                        <div className="font-medium text-[var(--j-warning)] flex items-center gap-1.5 mb-1">
                          <AlertTriangle size={14} /> Contradictions detected ({report.contradictions.length})
                        </div>
                        {report.contradictions.map((c: any, idx: number) => (
                          <div key={idx} className="text-[var(--j-slate)] mt-1">
                            • {c.summary || c.description || JSON.stringify(c)}
                          </div>
                        ))}
                      </div>
                    )}

                    {report.sources?.length > 0 && (
                      <div className="space-y-2">
                        <div className="text-xs font-medium text-[var(--j-slate)]">
                          Verified Sources ({report.sources.length})
                        </div>
                        {report.sources.map((s: any) => (
                          <div key={s.citation_id || s.id} className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs">
                            <div className="flex items-center justify-between font-mono text-[var(--j-cyan)]">
                              <span>
                                [{s.citation_id}] {s.title}
                              </span>
                              <StatusPill tone="neutral">{s.source_type}</StatusPill>
                            </div>
                            <p className="text-[var(--j-slate)] mt-1">{s.excerpt}</p>
                            {s.url && <div className="text-[10px] font-mono text-[var(--j-muted)] mt-1 truncate">{s.url}</div>}
                          </div>
                        ))}
                      </div>
                    )}

                    {markdown && (
                      <pre className="p-3 rounded-lg bg-[#07090d] border border-[var(--j-border)] text-[11px] font-mono text-[var(--j-slate)] overflow-x-auto max-h-48">
                        {markdown}
                      </pre>
                    )}
                  </div>
                </SurfacePanel>
              )}
            </div>

            <SurfacePanel className="lg:col-span-4 h-fit" title={`Research History (${history.length})`} action={<BookOpen size={14} className="text-[var(--j-cyan)]" />}>
              {history.length === 0 ? (
                <EmptyState title="No sessions yet" description="Run a grounded investigation to save cited reports." />
              ) : (
                <div className="space-y-2 max-h-[520px] overflow-y-auto">
                  {history.map((h) => (
                    <button
                      key={h.session_id}
                      type="button"
                      onClick={() => void handleExportMarkdown(h.session_id)}
                      className="w-full text-left p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] hover:border-[var(--j-cyan)]/40 text-xs cursor-pointer"
                    >
                      <div className="font-medium text-[var(--j-ice)] line-clamp-2 flex items-start gap-1.5">
                        <FileText size={13} className="text-[var(--j-cyan)] shrink-0 mt-0.5" />
                        <span>{h.query}</span>
                      </div>
                      <div className="font-mono text-[10px] text-[var(--j-muted)] mt-1">
                        {h.source_count || 0} sources · {h.contradiction_count || 0} contradictions
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </SurfacePanel>
          </div>
        )}

        {tab === 'bookmarks' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel className="lg:col-span-4" title="Save Research Bookmark">
              <div className="space-y-2.5">
                <input
                  value={bmTitle}
                  onChange={(e) => setBmTitle(e.target.value)}
                  placeholder="Title"
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <input
                  value={bmRef}
                  onChange={(e) => setBmRef(e.target.value)}
                  placeholder="URL or document reference"
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                />
                <input
                  value={bmCollection}
                  onChange={(e) => setBmCollection(e.target.value)}
                  placeholder="Collection (e.g. architecture)"
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <textarea
                  rows={3}
                  value={bmNotes}
                  onChange={(e) => setBmNotes(e.target.value)}
                  placeholder="Key takeaways..."
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <ActionButton variant="primary" onClick={() => void handleAddBookmark()} className="w-full">
                  <Plus size={13} /> Save Bookmark
                </ActionButton>
              </div>
            </SurfacePanel>

            <SurfacePanel className="lg:col-span-8" title={`Collections & Bookmarks (${bookmarks.length})`}>
              {bookmarks.length === 0 ? (
                <EmptyState title="No bookmarks saved" description="Save papers, URLs, and engineering references into named collections." />
              ) : (
                <div className="space-y-2">
                  {bookmarks.map((b) => (
                    <SurfaceCard key={b.id} className="p-3 text-xs space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[var(--j-ice)] flex items-center gap-1.5">
                          <Bookmark size={13} className="text-[var(--j-cyan)]" /> {b.title || 'Bookmark'}
                        </span>
                        <StatusPill tone="violet">{b.collection}</StatusPill>
                      </div>
                      {b.url_or_ref && <div className="font-mono text-[11px] text-[var(--j-cyan)] truncate">{b.url_or_ref}</div>}
                      <p className="text-[var(--j-slate)]">{b.content}</p>
                    </SurfaceCard>
                  ))}
                </div>
              )}
            </SurfacePanel>
          </div>
        )}

        {tab === 'universal' && (
          <SurfacePanel title="Universal Personal Search" subtitle="Search across authorized memory, past research sessions, and workspace code">
            <div className="space-y-4">
              <div className="flex gap-2">
                <input
                  value={uniQuery}
                  onChange={(e) => setUniQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && void handleUniversalSearch()}
                  placeholder="Search memories, research sessions, and source code simultaneously..."
                  className="flex-1 px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <ActionButton variant="primary" onClick={() => void handleUniversalSearch()} disabled={uniQuery.trim().length < 2}>
                  <Sparkles size={13} /> Search All
                </ActionButton>
              </div>

              {uniResults && (
                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 text-xs">
                  <SurfaceCard className="space-y-2">
                    <div className="font-medium text-[var(--j-violet)]">Memories ({uniResults.memories?.length || 0})</div>
                    {(uniResults.memories || []).map((m: any) => (
                      <div key={m.id} className="p-2 rounded bg-[var(--j-canvas)] border border-[var(--j-border)]">
                        <div className="text-[var(--j-ice)]">{m.content}</div>
                      </div>
                    ))}
                  </SurfaceCard>
                  <SurfaceCard className="space-y-2">
                    <div className="font-medium text-[var(--j-cyan)]">Research ({uniResults.research_sessions?.length || 0})</div>
                    {(uniResults.research_sessions || []).map((s: any) => (
                      <div key={s.session_id} className="p-2 rounded bg-[var(--j-canvas)] border border-[var(--j-border)]">
                        <div className="text-[var(--j-ice)]">{s.query}</div>
                      </div>
                    ))}
                  </SurfaceCard>
                  <SurfaceCard className="space-y-2">
                    <div className="font-medium text-[var(--j-success)]">Code Hits ({uniResults.code_hits?.length || 0})</div>
                    {(uniResults.code_hits || []).map((c: any, i: number) => (
                      <div key={i} className="p-2 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono">
                        <div className="text-[var(--j-cyan)] truncate">
                          {c.file}:{c.line}
                        </div>
                        <div className="text-[11px] text-[var(--j-slate)] truncate">{c.snippet}</div>
                      </div>
                    ))}
                  </SurfaceCard>
                </div>
              )}
            </div>
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}
