import { useEffect, useState } from 'react';
import {
  BrainCircuit,
  Camera,
  Eye,
  Loader2,
  RefreshCw,
  Scan,
  ScanLine,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  StatusPill,
  SurfacePanel,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function VisionPage() {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [screenshotB64, setScreenshotB64] = useState<string>('');
  const [visionConfig, setVisionConfig] = useState<{ provider: string; model: string } | null>(null);
  const [trackTarget, setTrackTarget] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void api.get<{ vision_provider?: string; vision_model?: string }>('/api/models/providers').then((res) => {
      if (res.ok) {
        setVisionConfig({
          provider: res.data.vision_provider || 'unconfigured',
          model: res.data.vision_model || 'unconfigured',
        });
      }
    });
  }, []);

  const capturePreview = async () => {
    const cap = await api.post<{ image_b64?: string }>('/api/desktop/screenshot', { monitor_index: 0 });
    if (cap.ok && cap.data.image_b64) {
      setScreenshotB64(cap.data.image_b64);
    }
  };

  const performVisionAction = async (endpoint: string, payload: Record<string, unknown> = {}) => {
    setLoading(true);
    setError(null);
    if (endpoint === 'screenshot') {
      void capturePreview();
    }
    const res = await api.post<any>(`/api/vision/${endpoint}`, payload);
    setLoading(false);

    if (res.ok) {
      setResult(res.data);
      toast({
        title: 'Vision analysis complete',
        description: res.data.summary?.slice(0, 100) || 'Completed.',
      });
    } else {
      setError(res.detail || 'Vision request failed.');
      toast({ title: 'Vision action failed', description: res.detail, variant: 'destructive' });
    }
  };

  return (
    <AppShell
      title="Vision Systems Lab"
      subtitle="UIA-first screen understanding, OCR fallback, error detection, and visual tracking"
      actions={
        <div className="flex items-center gap-2">
          <StatusPill tone={visionConfig?.provider && visionConfig.provider !== 'unconfigured' ? 'info' : 'warning'} dot>
            {visionConfig ? `${visionConfig.provider} · ${visionConfig.model}` : 'Checking vision model...'}
          </StatusPill>
          <ActionButton size="xs" variant="primary" onClick={() => void performVisionAction('screenshot')} disabled={loading}>
            <Camera size={12} /> {loading ? 'Analyzing...' : 'Analyze Screen'}
          </ActionButton>
        </div>
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void performVisionAction('screenshot')} />}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Live Captured Frame */}
          <SurfacePanel
            className="lg:col-span-7"
            title="Captured Screen Frame"
            subtitle="Explicit on-demand capture — covert background capture is disabled"
            action={
              <ActionButton size="xs" variant="secondary" onClick={() => void capturePreview()} disabled={loading}>
                <RefreshCw size={12} /> Capture Frame
              </ActionButton>
            }
          >
            {loading ? (
              <div className="h-72 flex flex-col items-center justify-center gap-2 text-[var(--j-cyan)]">
                <Loader2 size={24} className="animate-spin" />
                <span className="text-xs font-mono">Analyzing screen...</span>
              </div>
            ) : screenshotB64 ? (
              <img
                src={`data:image/png;base64,${screenshotB64}`}
                alt="Captured screen preview"
                className="w-full rounded-lg border border-[var(--j-border)] object-contain max-h-[380px] bg-black"
              />
            ) : (
              <EmptyState
                title="Screen capture idle"
                description="Click Analyze Screen or Capture Frame to inspect the active display."
                icon={<Camera size={22} />}
              />
            )}
          </SurfacePanel>

          {/* Actions & Detected Elements */}
          <div className="lg:col-span-5 space-y-4">
            <SurfacePanel title="Vision Operations" subtitle="UIA-first analysis with configured vision fallback">
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  <ActionButton variant="secondary" onClick={() => void performVisionAction('screenshot')} disabled={loading}>
                    <Camera size={13} /> Analyze Screen
                  </ActionButton>
                  <ActionButton variant="secondary" onClick={() => void performVisionAction('errors')} disabled={loading}>
                    <ScanLine size={13} /> Check UI Errors
                  </ActionButton>
                  <ActionButton variant="secondary" onClick={() => void performVisionAction('compare', {})} disabled={loading}>
                    <BrainCircuit size={13} /> Compare Scenes
                  </ActionButton>
                  <ActionButton
                    variant="secondary"
                    onClick={async () => {
                      const res = await api.get('/api/vision/uia-inspect');
                      if (res.ok) setResult({ summary: `UIA inspection returned ${(res.data.elements || []).length} nodes.`, elements: res.data.elements || [] });
                    }}
                  >
                    <Eye size={13} /> UIA Inspect
                  </ActionButton>
                </div>

                <div className="flex gap-2 pt-2 border-t border-[var(--j-border)]">
                  <input
                    value={trackTarget}
                    onChange={(e) => setTrackTarget(e.target.value)}
                    placeholder="Object or element description to locate..."
                    aria-label="Object description to track"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <ActionButton
                    variant="primary"
                    size="xs"
                    disabled={loading || !trackTarget.trim()}
                    onClick={() => void performVisionAction('track', { description: trackTarget.trim() })}
                  >
                    <Scan size={12} /> Locate
                  </ActionButton>
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel
              title="Scene Understanding & Elements"
              subtitle={
                result?.confidence !== undefined
                  ? `Measured confidence: ${Math.round(Number(result.confidence) * 100)}%`
                  : 'Run an analysis to populate structured results'
              }
            >
              <div className="space-y-3 text-xs">
                <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[var(--j-ice)] leading-relaxed max-h-40 overflow-y-auto">
                  {result?.summary || 'Waiting for vision request.'}
                </div>
                {result?.elements?.length > 0 && (
                  <div className="max-h-44 overflow-y-auto space-y-1 font-mono text-[11px]">
                    {result.elements.slice(0, 25).map((el: any, i: number) => (
                      <div key={i} className="px-2.5 py-1.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] truncate">
                        <span className="text-[var(--j-cyan)]">[{el.type || el.control_type || 'node'}]</span>{' '}
                        <span>{el.content || el.name || el.class_name}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
