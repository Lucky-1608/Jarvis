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
import { api, getBaseUrl } from '../lib/api';
import { toast } from '../hooks/use-toast';

type Analysis = {
  image_b64?: string;
  status?: string;
  approval_id?: string;
  summary?: string;
  confidence?: number;
  cosine_similarity?: number;
  elements?: Record<string, unknown>[];
};

async function imageData(file: File) {
  if (!['image/png', 'image/jpeg'].includes(file.type) || file.size > 3 * 1024 * 1024) {
    throw new Error('Select PNG or JPEG files no larger than 3 MiB each.');
  }
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = () => reject(new Error('Could not read the selected file.'));
    reader.readAsDataURL(file);
  });
}

export function VisionPage() {
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<Analysis | null>(null);
  const [pending, setPending] = useState<{ key: string; id: string } | null>(null);
  const [images, setImages] = useState<(File | null)[]>([null, null]);
  const [consent, setConsent] = useState(false);
  const [revision, setRevision] = useState(0);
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

  const performVisionAction = async (endpoint: string, payload: Record<string, unknown> = {}) => {
    setLoading(true);
    setError(null);
    setResult(null);
    const key = JSON.stringify([endpoint, payload]);
    const approval = pending?.key === key ? pending.id : undefined;
    const route = endpoint === 'preview' ? '/api/desktop/screenshot' : '/api/vision/' + endpoint;
    const res = await api.post<Analysis>(route, { ...payload, approval_id: approval });
    setLoading(false);
    if (!res.ok) {
      setError(res.detail || 'Vision request failed.');
      return;
    }
    if (res.data.status === 'awaiting_approval' && res.data.approval_id) {
      setPending({ key, id: res.data.approval_id });
      return;
    }
    if (approval) setPending(null);
    if (res.data.image_b64) setScreenshotB64(res.data.image_b64);
    if (endpoint !== 'preview') setResult(res.data);
    toast({ title: endpoint === 'preview' ? 'Frame captured' : 'Vision analysis complete' });
  };

  const compare = async (faces: boolean) => {
    const [first, second] = images;
    if (!first || !second || (faces && !consent)) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const url = new URL(await getBaseUrl() || window.location.origin, window.location.href);
      if (faces && !['localhost', '127.0.0.1', '[::1]'].includes(url.hostname)) {
        throw new Error('Use a loopback backend for face comparison.');
      }
      const request = { image1_b64: await imageData(first), image2_b64: await imageData(second) };
      const res = faces
        ? await api.post<Analysis>('/api/vision/face-comparison', { ...request, consent })
        : await api.post<Analysis>('/api/vision/compare', request);
      if (!res.ok) throw new Error(res.detail || 'Comparison unavailable.');
      if (faces) {
        const score = res.data.cosine_similarity;
        if (typeof score !== 'number') throw new Error('Missing similarity score.');
        setResult({ summary: 'Cosine similarity ' + score.toFixed(4) + ' (−1 to 1). Higher scores mean closer features. This cannot establish identity.' });
      } else setResult(res.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Comparison failed.');
    } finally {
      setImages([null, null]);
      setConsent(false);
      setRevision((n) => n + 1);
      setLoading(false);
    }
  };

  return (
    <AppShell
      title="Vision Systems Lab"
      subtitle="Screen analysis, accessibility inspection and local image comparison"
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
        {error && <ErrorBanner message={error} />}
        {pending && <div role="status" className="text-sm text-[var(--j-slate)]">
          Request {pending.id} awaits review. Use the approval menu, then repeat the same action.{' '}
          <ActionButton onClick={() => setPending(null)}>Detach request</ActionButton>
        </div>}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Live Captured Frame */}
          <SurfacePanel
            className="lg:col-span-7"
            title="Captured Screen Frame"
            subtitle="Explicit on-demand capture — covert background capture is disabled"
            action={
              <ActionButton size="xs" variant="secondary" onClick={() => void performVisionAction('preview', { monitor_index: 0 })} disabled={loading}>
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
            <SurfacePanel title="Vision Operations" subtitle="Screen analysis sends an approved frame to the configured vision model.">
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2">
                  <ActionButton variant="secondary" onClick={() => void performVisionAction('screenshot')} disabled={loading}>
                    <Camera size={13} /> Analyze Screen
                  </ActionButton>
                  <ActionButton variant="secondary" onClick={() => void performVisionAction('errors')} disabled={loading}>
                    <ScanLine size={13} /> Check UI Errors
                  </ActionButton>
                  <ActionButton
                    variant="secondary"
                    onClick={async () => {
                      setError(null);
                      setResult(null);
                      const res = await api.get<{ uia: { available: boolean; elements: Record<string, unknown>[] } }>('/api/vision/uia-inspect');
                      if (!res.ok) setError(res.detail || 'Inspection failed.');
                      else if (!res.data.uia?.available) setError('UI Automation is unavailable.');
                      else setResult({ summary: 'Accessibility nodes returned ' + res.data.uia.elements.length, elements: res.data.uia.elements });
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
                    aria-label="Object description to locate"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <ActionButton
                    variant="primary"
                    size="xs"
                    disabled={loading || !trackTarget.trim()}
                    onClick={() => void performVisionAction('find', { description: trackTarget.trim() })}
                  >
                    <Scan size={12} /> Locate
                  </ActionButton>
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel title="Compare two images" subtitle="Choose two JPEG or PNG files up to 3 MiB each.">
              <div className="space-y-3 text-xs">
                {['First image', 'Second image'].map((label, index) => (
                  <label key={label + revision} className="block">{label}
                    <input type="file" accept="image/jpeg,image/png" disabled={loading}
                      className="block mt-1 w-full" onChange={(event) => {
                        const value = event.currentTarget.files?.[0] || null;
                        setImages((files) => files.map((f, i) => i === index ? value : f));
                        setConsent(false);
                      }} />
                  </label>
                ))}
                <ActionButton disabled={loading || !images.every(Boolean)} onClick={() => void compare(false)}>
                  <BrainCircuit size={13} /> Compare Scenes
                </ActionButton>
                <label className="flex items-start gap-2">
                  <input type="checkbox" checked={consent} disabled={loading || !images.every(Boolean)}
                    onChange={(event) => setConsent(event.target.checked)} />
                  I have consent from everyone pictured for one local face comparison. No enrollment or authentication.
                </label>
                <ActionButton disabled={!consent || loading || !images.every(Boolean)} onClick={() => void compare(true)}>
                  Compare faces locally
                </ActionButton>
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
                {result?.elements && result.elements.length > 0 && (
                  <div className="max-h-44 overflow-y-auto space-y-1 font-mono text-[11px]">
                    {result.elements.slice(0, 25).map((el, i) => (
                      <div key={i} className="px-2.5 py-1.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] truncate">
                        <span className="text-[var(--j-cyan)]">[{String(el.type || el.control_type || 'node')}]</span>{' '}
                        <span>{String(el.content || el.name || el.class_name || '')}</span>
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
