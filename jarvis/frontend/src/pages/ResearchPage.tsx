import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { AlertTriangle, BookOpen, Download, FileText, Search, Sparkles } from 'lucide-react';

export function ResearchPage() {
  const [query, setQuery] = useState('');
  const [docTitle, setDocTitle] = useState('');
  const [docContent, setDocContent] = useState('');
  const [useWeb, setUseWeb] = useState(false);
  const [loading, setLoading] = useState(false);
  const [report, setReport] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [markdown, setMarkdown] = useState<string>('');

  const loadHistory = async () => {
    const res = await api.get<{ sessions?: any[] }>('/api/research/sessions');
    if (res.ok) setHistory(res.data.sessions || []);
  };

  useEffect(() => {
    loadHistory().catch(() => {});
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
      });
      if (res.ok) {
        setReport(res.data);
        loadHistory().catch(() => {});
      } else {
        toast({ title: 'Research Error', description: res.detail, variant: 'destructive' });
      }
    } finally {
      setLoading(false);
    }
  };

  const handleExportMarkdown = async (sessionId: string) => {
    const res = await api.get<string>(`/api/research/sessions/${sessionId}/export.md`);
    if (res.ok) {
      setMarkdown(typeof res.data === 'string' ? res.data : JSON.stringify(res.data));
      toast({ title: 'Exported', description: 'Grounded Markdown report generated.' });
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="Research Lab"
        description="Multi-source evidence retrieval, claim-level citations, contradiction detection, and Markdown export"
      />
      <div className="p-6 max-w-7xl mx-auto w-full grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 flex flex-col gap-4">
          <div className="p-4 rounded-lg bg-[rgba(0,0,0,0.35)] border border-white/10 flex flex-col gap-3">
            <label className="text-xs uppercase tracking-wider text-zinc-400">Research Question</label>
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g., Compare our API rate limits and architecture requirements..."
              className="w-full px-3 py-2 rounded bg-black/50 border border-white/15 text-sm text-white focus:border-[var(--accent-cyan)] outline-none"
            />
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <input
                value={docTitle}
                onChange={(e) => setDocTitle(e.target.value)}
                placeholder="Optional document title..."
                className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
              />
              <label className="flex items-center gap-2 text-xs text-zinc-300 px-2">
                <input
                  type="checkbox"
                  checked={useWeb}
                  onChange={(e) => setUseWeb(e.target.checked)}
                />
                Include live web search (SSRF-guarded)
              </label>
            </div>
            <textarea
              value={docContent}
              onChange={(e) => setDocContent(e.target.value)}
              rows={4}
              placeholder="Optional document excerpt / announcement text to index and cross-check..."
              className="w-full px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <div className="flex justify-end">
              <button
                onClick={handleRunResearch}
                disabled={loading || !query.trim()}
                className="px-4 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs font-semibold flex items-center gap-2 hover:bg-[var(--accent-cyan)]/30 disabled:opacity-50"
              >
                <Search size={14} /> {loading ? 'Investigating...' : 'Run Grounded Research'}
              </button>
            </div>
          </div>

          {report && (
            <div className="p-5 rounded-lg bg-[rgba(0,0,0,0.35)] border border-white/10 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                  <Sparkles size={16} className="text-[var(--accent-cyan)]" /> Evidence-Backed Report
                </h3>
                {report.session_id && (
                  <button
                    onClick={() => handleExportMarkdown(report.session_id)}
                    className="px-3 py-1 rounded bg-white/5 border border-white/15 text-xs text-zinc-200 flex items-center gap-1.5 hover:bg-white/10"
                  >
                    <Download size={12} /> Export Markdown
                  </button>
                )}
              </div>

              {report.sub_questions?.length > 0 && (
                <div className="text-xs text-zinc-400">
                  <span className="uppercase tracking-wider text-[10px] text-zinc-500">Decomposed Sub-Questions:</span>
                  <ul className="list-disc pl-5 mt-1 space-y-0.5 text-zinc-300">
                    {report.sub_questions.map((sq: string, i: number) => (
                      <li key={i}>{sq}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="text-sm text-zinc-200 whitespace-pre-wrap leading-relaxed bg-black/30 p-3 rounded border border-white/5">
                {report.report_markdown || report.summary || 'No evidence found.'}
              </div>

              {report.contradictions?.length > 0 && (
                <div className="p-3 rounded bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200">
                  <div className="font-semibold flex items-center gap-1.5 mb-1">
                    <AlertTriangle size={14} /> Contradictions Detected ({report.contradictions.length})
                  </div>
                  {report.contradictions.map((c: any, idx: number) => (
                    <div key={idx} className="mt-1 text-amber-100/90">
                      • {c.summary || c.description || JSON.stringify(c)}
                    </div>
                  ))}
                </div>
              )}

              {report.sources?.length > 0 && (
                <div>
                  <h4 className="text-xs uppercase tracking-wider text-zinc-400 mb-2">
                    Verified Sources ({report.sources.length})
                  </h4>
                  <div className="flex flex-col gap-2">
                    {report.sources.map((s: any) => (
                      <div key={s.citation_id || s.id} className="p-2.5 rounded bg-black/40 border border-white/10 text-xs">
                        <div className="flex items-center justify-between text-[var(--accent-cyan)] font-mono">
                          <span>[{s.citation_id}] {s.title}</span>
                          <span className="text-[10px] text-zinc-400">{s.source_type}</span>
                        </div>
                        <p className="text-zinc-300 mt-1">{s.excerpt}</p>
                        {s.url && <div className="text-[10px] text-zinc-500 mt-1 truncate">{s.url}</div>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {markdown && (
                <pre className="p-3 rounded bg-black/60 border border-white/10 text-[11px] text-zinc-300 overflow-x-auto max-h-64">
                  {markdown}
                </pre>
              )}
            </div>
          )}
        </div>

        <div className="p-4 rounded-lg bg-[rgba(0,0,0,0.35)] border border-white/10 flex flex-col gap-3 h-fit">
          <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
            <BookOpen size={14} /> Research History ({history.length})
          </h3>
          {history.length === 0 ? (
            <p className="text-xs text-zinc-500">No persisted research sessions yet.</p>
          ) : (
            <div className="flex flex-col gap-2">
              {history.map((h) => (
                <div
                  key={h.session_id}
                  onClick={() => handleExportMarkdown(h.session_id)}
                  className="p-2.5 rounded bg-black/40 border border-white/5 hover:border-[var(--accent-cyan)]/40 cursor-pointer text-xs"
                >
                  <div className="text-zinc-200 font-medium line-clamp-2 flex items-center gap-1.5">
                    <FileText size={12} className="text-[var(--accent-cyan)] shrink-0" />
                    {h.query}
                  </div>
                  <div className="text-[10px] text-zinc-500 mt-1">
                    {h.source_count || 0} sources • {h.contradiction_count || 0} contradictions
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </PageShell>
  );
}
