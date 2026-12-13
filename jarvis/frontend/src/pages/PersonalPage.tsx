import { useEffect, useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  Clock,
  CreditCard,
  ListChecks,
  Plus,
  Sparkles,
  Target,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function PersonalPage() {
  const [tab, setTab] = useState<'goals' | 'tasks' | 'trackers'>(() =>
    window.location.hash.includes('tab=tasks') ? 'tasks' : 'goals'
  );
  const [goals, setGoals] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [briefing, setBriefing] = useState<any>(null);
  const [trackers, setTrackers] = useState<any>(null);

  // Goal form
  const [title, setTitle] = useState('');
  const [deadline, setDeadline] = useState('');
  const [priority, setPriority] = useState('high');

  // Task / Scheduled Job form (aligned with backend ScheduleJobRequest)
  const [jobTitle, setJobTitle] = useState('');
  const [jobType, setJobType] = useState<'reminder' | 'goal_check' | 'workflow' | 'briefing'>('reminder');
  const [runAtIso, setRunAtIso] = useState(() => new Date(Date.now() + 3600_000).toISOString().slice(0, 16));
  const [timezone, setTimezone] = useState('UTC');

  // Trackers & Meeting action extractor
  const [habitName, setHabitName] = useState('');
  const [subVendor, setSubVendor] = useState('');
  const [subCost, setSubCost] = useState('20');
  const [transcript, setTranscript] = useState('');
  const [meetingActions, setMeetingActions] = useState<any>(null);

  const loadAll = async () => {
    const [gRes, jRes, bRes, tRes] = await Promise.all([
      api.get<{ goals?: any[] }>('/api/personal/goals'),
      api.get<{ jobs?: any[] }>('/api/personal/jobs'),
      api.get('/api/personal/briefing'),
      api.get('/api/personal/trackers'),
    ]);
    if (gRes.ok) setGoals(gRes.data.goals || []);
    if (jRes.ok) setJobs(jRes.data.jobs || []);
    if (bRes.ok) setBriefing(bRes.data);
    if (tRes.ok) setTrackers(tRes.data);
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=tasks')) setTab('tasks');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const createGoal = async () => {
    if (title.trim().length < 2) return;
    const res = await api.post('/api/personal/goals', {
      title: title.trim(),
      priority,
      due_at: deadline || undefined,
    });
    if (res.ok) {
      setTitle('');
      setDeadline('');
      toast({ title: 'Goal saved' });
      await loadAll();
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const updateProgress = async (goalId: string, progress: number) => {
    const res = await api.patch(`/api/personal/goals/${goalId}`, {
      progress_pct: progress,
      status: progress >= 100 ? 'completed' : 'in_progress',
    });
    if (res.ok) await loadAll();
  };

  const createScheduledJob = async () => {
    if (jobTitle.trim().length < 2 || !runAtIso) return;
    const iso = runAtIso.endsWith('Z') ? runAtIso : `${runAtIso}:00Z`;
    const res = await api.post('/api/personal/jobs', {
      job_type: jobType,
      title: jobTitle.trim(),
      run_at_iso: iso,
      timezone,
    });
    if (res.ok) {
      setJobTitle('');
      toast({ title: 'Task scheduled', description: `Scheduled for ${iso} (${timezone})` });
      await loadAll();
    } else {
      toast({ title: 'Schedule failed', description: res.detail, variant: 'destructive' });
    }
  };

  const addHabit = async () => {
    if (habitName.trim().length < 2) return;
    const res = await api.post('/api/personal/habits', { name: habitName.trim(), cadence: 'daily' });
    if (res.ok) {
      setHabitName('');
      await loadAll();
    }
  };

  const addSubscription = async () => {
    if (!subVendor.trim()) return;
    const res = await api.post('/api/personal/subscriptions', {
      vendor: subVendor.trim(),
      monthly_cost_usd: Number(subCost) || 0,
    });
    if (res.ok) {
      setSubVendor('');
      await loadAll();
    }
  };

  const extractMeeting = async () => {
    if (transcript.trim().length < 5) return;
    const res = await api.post('/api/personal/meetings/extract', { transcript: transcript.trim() });
    if (res.ok) setMeetingActions(res.data);
  };

  return (
    <AppShell
      title="Goals & Task Manager"
      subtitle="Personal goals, durable scheduled tasks, daily briefings, habits & meeting action extraction"
      subbar={
        <TabBar
          tabs={[
            { id: 'goals', label: 'Goal Manager', count: goals.length },
            { id: 'tasks', label: 'Task Manager', count: jobs.length },
            { id: 'trackers', label: 'Habits & Meetings' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {tab === 'goals' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8 space-y-4">
              <SurfacePanel title="Add Goal" action={<Target size={14} className="text-[var(--j-cyan)]" />}>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-2.5">
                  <input
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    placeholder="Goal title..."
                    aria-label="Goal title"
                    className="md:col-span-2 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <input
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    aria-label="Goal due date"
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <div className="flex gap-2">
                    <select
                      value={priority}
                      onChange={(e) => setPriority(e.target.value)}
                      aria-label="Goal priority"
                      className="flex-1 px-2 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    >
                      <option value="critical">Critical</option>
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                    <ActionButton variant="primary" onClick={() => void createGoal()}>
                      <Plus size={13} /> Add
                    </ActionButton>
                  </div>
                </div>
              </SurfacePanel>

              {goals.length === 0 ? (
                <EmptyState title="No personal goals yet" description="Add a goal above to track progress and deadline alerts." />
              ) : (
                <div className="space-y-2.5">
                  {goals.map((g) => {
                    const pct = Math.round(g.progress_pct ?? g.progress ?? 0);
                    return (
                      <SurfaceCard key={g.id} className="space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <div className="font-medium text-sm text-[var(--j-ice)] flex items-center gap-2">
                            <CheckCircle2
                              size={15}
                              className={g.status === 'completed' ? 'text-[var(--j-success)]' : 'text-[var(--j-muted)]'}
                            />
                            {g.title}
                          </div>
                          <div className="flex items-center gap-1.5">
                            <StatusPill tone={g.priority === 'critical' || g.priority === 'high' ? 'warning' : 'neutral'}>
                              {g.priority}
                            </StatusPill>
                            <StatusPill tone={g.status === 'completed' ? 'success' : 'info'}>{g.status}</StatusPill>
                          </div>
                        </div>
                        <div className="flex items-center gap-3 text-xs">
                          <input
                            type="range"
                            min={0}
                            max={100}
                            value={pct}
                            aria-label={`Progress for ${g.title}`}
                            onChange={(e) => void updateProgress(g.id, Number(e.target.value))}
                            className="flex-1"
                          />
                          <span className="font-mono text-[var(--j-cyan)] w-10 text-right tabular-nums">{pct}%</span>
                        </div>
                        {(g.due_at || g.deadline) && (
                          <div className="text-[11px] text-[var(--j-slate)] flex items-center gap-1.5 font-mono">
                            <Calendar size={12} /> Due: {g.due_at || g.deadline}
                          </div>
                        )}
                      </SurfaceCard>
                    );
                  })}
                </div>
              )}
            </div>

            <SurfacePanel className="lg:col-span-4 h-fit" title="Personalized Briefing" action={<Sparkles size={14} className="text-[var(--j-cyan)]" />}>
              {briefing ? (
                <div className="text-xs text-[var(--j-slate)] space-y-2.5 leading-relaxed">
                  <p className="text-[var(--j-ice)]">{briefing.summary}</p>
                  {briefing.upcoming_deadlines?.length > 0 && (
                    <StatusPill tone="warning">
                      {briefing.upcoming_deadlines.length} upcoming deadline(s)
                    </StatusPill>
                  )}
                  {briefing.proactive_suggestions?.map((s: string, i: number) => (
                    <div key={i} className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-[var(--j-ice)]">
                      • {s}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[var(--j-muted)]">Loading briefing...</p>
              )}
            </SurfacePanel>
          </div>
        )}

        {tab === 'tasks' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel className="lg:col-span-5" title="Schedule Durable Task" subtitle="Timezone-aware reminders, goal checks & briefings">
              <div className="space-y-3">
                <input
                  value={jobTitle}
                  onChange={(e) => setJobTitle(e.target.value)}
                  placeholder="Task or reminder title..."
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <div className="grid grid-cols-2 gap-2">
                  <select
                    value={jobType}
                    onChange={(e) => setJobType(e.target.value as typeof jobType)}
                    aria-label="Job type"
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  >
                    <option value="reminder">Reminder</option>
                    <option value="goal_check">Goal Check</option>
                    <option value="workflow">Workflow</option>
                    <option value="briefing">Briefing</option>
                  </select>
                  <input
                    value={timezone}
                    onChange={(e) => setTimezone(e.target.value)}
                    placeholder="UTC / Asia/Kolkata"
                    aria-label="Timezone"
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  />
                </div>
                <input
                  type="datetime-local"
                  value={runAtIso}
                  onChange={(e) => setRunAtIso(e.target.value)}
                  aria-label="Run at date and time"
                  className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                />
                <ActionButton variant="primary" onClick={() => void createScheduledJob()} className="w-full">
                  <Clock size={13} /> Schedule Task
                </ActionButton>
              </div>
            </SurfacePanel>

            <SurfacePanel className="lg:col-span-7" title={`Scheduled Tasks (${jobs.length})`}>
              {jobs.length === 0 ? (
                <EmptyState title="No scheduled tasks" description="Create a reminder, briefing, or workflow schedule on the left." />
              ) : (
                <div className="space-y-2">
                  {jobs.map((j) => (
                    <div
                      key={j.id}
                      className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between text-xs"
                    >
                      <div>
                        <div className="font-medium text-[var(--j-ice)]">{j.title || j.name}</div>
                        <div className="font-mono text-[10.5px] text-[var(--j-muted)]">
                          {j.job_type || j.schedule_type} · {j.run_at || j.next_run_at || ''} · {j.timezone}
                        </div>
                      </div>
                      <StatusPill tone={j.status === 'completed' ? 'success' : 'info'}>{j.status || 'scheduled'}</StatusPill>
                    </div>
                  ))}
                </div>
              )}
            </SurfacePanel>
          </div>
        )}

        {tab === 'trackers' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfacePanel title="Habits & Subscriptions" action={<CreditCard size={14} className="text-[var(--j-cyan)]" />}>
              <div className="space-y-4">
                <div className="flex gap-2">
                  <input
                    value={habitName}
                    onChange={(e) => setHabitName(e.target.value)}
                    placeholder="New daily habit..."
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <ActionButton variant="primary" size="xs" onClick={() => void addHabit()}>
                    Add Habit
                  </ActionButton>
                </div>
                <div className="space-y-1.5">
                  {(trackers?.habits || []).map((h: any) => (
                    <div
                      key={h.id}
                      className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between text-xs"
                    >
                      <span>
                        {h.name} <span className="font-mono text-[10px] text-[var(--j-muted)]">streak {h.streak || 0}</span>
                      </span>
                      <ActionButton
                        size="xs"
                        variant="success"
                        onClick={() => void api.post(`/api/personal/habits/${h.id}/complete`, {}).then(loadAll)}
                      >
                        Check in
                      </ActionButton>
                    </div>
                  ))}
                </div>

                <div className="pt-3 border-t border-[var(--j-border)] space-y-2">
                  <div className="text-xs font-medium text-[var(--j-slate)]">
                    Subscriptions (${trackers?.monthly_subscription_total_usd ?? 0}/mo)
                  </div>
                  <div className="flex gap-2">
                    <input
                      value={subVendor}
                      onChange={(e) => setSubVendor(e.target.value)}
                      placeholder="Vendor"
                      className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    />
                    <input
                      type="number"
                      value={subCost}
                      onChange={(e) => setSubCost(e.target.value)}
                      className="w-20 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                    />
                    <ActionButton size="xs" variant="secondary" onClick={() => void addSubscription()}>
                      Add
                    </ActionButton>
                  </div>
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel title="Meeting Action Extractor" action={<ListChecks size={14} className="text-[var(--j-success)]" />}>
              <div className="space-y-3">
                <textarea
                  rows={5}
                  value={transcript}
                  onChange={(e) => setTranscript(e.target.value)}
                  placeholder="Paste meeting notes or transcript (e.g., Action: Alice will ship API docs by Friday. TODO: Bob to verify staging)..."
                  className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <ActionButton variant="primary" onClick={() => void extractMeeting()} disabled={transcript.trim().length < 5}>
                  Extract Action Items
                </ActionButton>
                {meetingActions && (
                  <div className="space-y-1.5">
                    <StatusPill tone="success">{meetingActions.action_count || 0} action(s) extracted</StatusPill>
                    {(meetingActions.actions || []).map((a: any, i: number) => (
                      <div key={i} className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs">
                        {typeof a === 'string' ? a : a.text || a.action || JSON.stringify(a)}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>
          </div>
        )}
      </div>
    </AppShell>
  );
}
