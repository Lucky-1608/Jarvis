import { useEffect, useState } from 'react';
import { apiFetch } from '../../lib/api';
import { useJarvisStore } from '../../store/jarvisStore';

interface Step {
  id: number;
  description: string;
  agent_id: string;
  tool_name: string | null;
  params: Record<string, unknown>;
  status: string;
  depends_on: number[];
  approval_id: string | null;
  verification_status: string;
  error: string | null;
  expected_output: string;
}

interface Plan {
  id: string;
  status: string;
  response?: { content: string };
  steps: Step[];
}

interface Trace {
  plan: Plan;
  artifacts: Array<{
    id: string;
    status: string;
    protocol?: { sender: string; objective: string };
    output?: { content: string };
  }>;
  tool_calls: Array<{
    id: string;
    tool: string;
    status: string;
    parameters: unknown;
    result: unknown;
    error?: string;
  }>;
}

const actionClass = 'rounded border border-white/15 px-2.5 py-1.5 text-xs text-zinc-100 hover:border-cyan-400 focus-visible:outline focus-visible:outline-cyan-400 disabled:opacity-50';

function WorkflowDetail({ id, revision }: { id: string; revision: number }) {
  const [trace, setTrace] = useState<Trace | null>(null);
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [failure, setFailure] = useState('');
  const [busy, setBusy] = useState(false);
  const [remembered, setRemembered] = useState<string[]>([]);
  const [refresh, setRefresh] = useState(0);
  const base = `/api/plans/${encodeURIComponent(id)}`;
  const status = trace?.plan.status;

  useEffect(() => {
    const controller = new AbortController();
    const load = async () => {
      const result = await apiFetch<Trace>(`${base}/trace`, { signal: controller.signal });
      if (result.ok && !controller.signal.aborted) setTrace(result.data);
    };
    const delay = window.setTimeout(() => void load(), 150);
    const interval = window.setInterval(() => void load(), 3000);
    return () => {
      controller.abort();
      clearTimeout(delay);
      clearInterval(interval);
    };
  }, [base, revision, refresh]);

  const operate = async (path: string, approval?: { id: string; granted: boolean }) => {
    setBusy(true);
    setFailure('');
    try {
      if (approval) {
        const decision = await apiFetch(`/api/trust/approvals/${approval.id}/${approval.granted ? 'approve' : 'reject'}`, {
          method: 'POST',
        });
        if (!decision.ok) {
          setFailure('Could not record the decision. Refresh the workflow and try again.');
          return;
        }
      }
      const result = await apiFetch<Plan>(`${base}/${path}`, { method: 'POST' });
      if (!result.ok) {
        setFailure('The workflow is busy or unavailable. You can retry from its latest saved state.');
        return;
      }
      if (result.data.response?.content) useJarvisStore.getState().addMessage(result.data.response.content, false);
    } finally {
      setBusy(false);
      setRefresh(value => value + 1);
    }
  };

  const save = async () => {
    if (!steps) return;
    const result = await apiFetch(base, {
      method: 'PUT',
      body: JSON.stringify({
        steps: steps.map(step => ({ ...step, tool_params: step.params })),
      }),
    });
    if (!result.ok) {
      setFailure('Could not save the plan. Check that it is still pending.');
      return;
    }
    setSteps(null);
    setFailure('');
    setRefresh(value => value + 1);
  };

  const remember = async (artifactId: string) => {
    const result = await apiFetch<{ memory_ids: string[] }>(`${base}/artifacts/${artifactId}/remember`, {
      method: 'POST',
    });
    if (result.ok && result.data.memory_ids.length) setRemembered(ids => [...ids, artifactId]);
    else setFailure('That finding could not be saved. Check your memory settings.');
  };

  return (
    <details className="w-full rounded-lg border border-white/15 bg-[#0a0f1e]/95 text-zinc-200 shadow-xl backdrop-blur-lg">
      <summary className="cursor-pointer px-3 py-2 text-sm text-cyan-200 focus-visible:outline focus-visible:outline-cyan-400">
        Workflow activity <span className="ml-2 text-xs text-zinc-400">{status?.replaceAll('_', ' ')}</span>
      </summary>
      <div className="max-h-[38dvh] space-y-3 overflow-y-auto border-t border-white/10 p-3 text-sm">
        {!trace && <p role="status">Loading saved workflow…</p>}
        {failure && <p role="alert" className="text-rose-300">{failure}</p>}
        <ol className="space-y-2">
          {(steps ?? trace?.plan.steps ?? []).map(step => (
            <li key={step.id} className="border-b border-white/10 pb-2">
              {steps ? <input aria-label={`Task ${step.id + 1}`} value={step.description}
                className="w-full rounded border border-white/20 bg-black/30 p-1.5"
                onChange={e => setSteps(steps.map(item => item.id === step.id ? { ...item, description: e.target.value } : item))}
              /> : <p>{step.description}</p>}
              <p className="text-xs text-zinc-400">
                {step.tool_name || (step.agent_id === 'master_orchestrator' ? 'JARVIS' : step.agent_id)}
                {' / '}{step.status.replaceAll('_', ' ')}
                {step.depends_on.length > 0 && ` / after tasks ${step.depends_on.map(i => i + 1).join(', ')}`}
              </p>
              {step.error && <p className="text-xs text-amber-300">{step.error}</p>}
              {step.status === 'awaiting_approval' && step.approval_id && (
                <div className="mt-2 flex flex-wrap gap-2">
                  <details className="w-full text-xs">
                    <summary className="cursor-pointer">Action parameters</summary>
                    <pre className="max-h-32 overflow-auto whitespace-pre-wrap">{JSON.stringify(step.params, null, 2)}</pre>
                  </details>
                  <button className={actionClass} disabled={busy}
                    onClick={() => void operate('resume', { id: step.approval_id!, granted: true })}>Approve action</button>
                  <button className={actionClass} disabled={busy}
                    onClick={() => void operate('resume', { id: step.approval_id!, granted: false })}>Reject action</button>
                </div>
              )}
            </li>
          ))}
        </ol>
        <div className="flex flex-wrap gap-2">
          {status === 'pending' && (steps ? (
            <>
              <button className={actionClass} onClick={() => void save()}>Save changes</button>
              <button className={actionClass} onClick={() => setSteps(null)}>Discard edits</button>
            </>
          ) : (
            <>
              <button className={actionClass} disabled={busy} onClick={() => void operate('execute')}>Run plan</button>
              <button className={actionClass} disabled={busy} onClick={() => setSteps(trace!.plan.steps)}>Edit plan</button>
            </>
          ))}
          {status === 'running' && <button className={actionClass} disabled={busy}
            onClick={() => void operate('resume')}>Resume from checkpoint</button>}
          {(!status || ['pending', 'running', 'awaiting_approval'].includes(status)) &&
            <button className={actionClass} onClick={() => void operate('cancel')}>Cancel workflow</button>}
        </div>
        {trace?.tool_calls.map(call => (
          <details key={call.id} className="text-xs">
            <summary className="cursor-pointer text-cyan-200">{call.tool} / {call.status}</summary>
            <pre className="max-h-36 overflow-auto whitespace-pre-wrap">{JSON.stringify(call, null, 2)}</pre>
          </details>
        ))}
        {trace?.artifacts.filter(artifact => artifact.output?.content).map(artifact => (
          <details key={artifact.id} className="text-xs">
            <summary className="cursor-pointer">{artifact.protocol?.sender} / {artifact.status}</summary>
            <p className="max-h-36 overflow-auto whitespace-pre-wrap py-2">{artifact.output?.content}</p>
            {artifact.status === 'completed' && (
              <button className={actionClass} disabled={remembered.includes(artifact.id)}
                onClick={() => void remember(artifact.id)}>
                {remembered.includes(artifact.id) ? 'Saved to memory' : 'Remember this finding'}
              </button>
            )}
          </details>
        ))}
      </div>
    </details>
  );
}

export function WorkflowActivity() {
  const id = useJarvisStore(state => state.workflowId);
  const revision = useJarvisStore(state => state.workflowRevision);
  if (!id) return null;
  return (
    <aside aria-label="Current workflow" className="absolute right-4 top-36 z-30 w-[calc(100%_-_2rem)] max-w-sm">
      <WorkflowDetail key={id} id={id} revision={revision} />
    </aside>
  );
}
