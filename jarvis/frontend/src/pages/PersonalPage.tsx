import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Calendar, CheckCircle2, Clock, Plus, Sparkles, Target } from 'lucide-react';

export function PersonalPage() {
  const [goals, setGoals] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [briefing, setBriefing] = useState<any>(null);
  const [title, setTitle] = useState('');
  const [deadline, setDeadline] = useState('');
  const [priority, setPriority] = useState('high');
  const [jobName, setJobName] = useState('');
  const [jobGoal, setJobGoal] = useState('');
  const [timezone, setTimezone] = useState('UTC');

  const loadAll = async () => {
    const [gRes, jRes, bRes] = await Promise.all([
      api.get<{ goals?: any[] }>('/api/personal/goals'),
      api.get<{ jobs?: any[] }>('/api/personal/jobs'),
      api.get('/api/personal/briefing'),
    ]);
    if (gRes.ok) setGoals(gRes.data.goals || []);
    if (jRes.ok) setJobs(jRes.data.jobs || []);
    if (bRes.ok) setBriefing(bRes.data);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const createGoal = async () => {
    if (!title.trim()) return;
    const res = await api.post('/api/personal/goals', {
      title: title.trim(),
      priority,
      due_at: deadline || undefined,
    });
    if (res.ok) {
      setTitle('');
      setDeadline('');
      toast({ title: 'Goal Saved', description: 'Personal goal persisted to database.' });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const updateProgress = async (goalId: string, progress: number) => {
    const res = await api.patch(`/api/personal/goals/${goalId}`, {
      progress_pct: progress,
      status: progress >= 100 ? 'completed' : 'in_progress',
    });
    if (res.ok) loadAll().catch(() => {});
  };

  const createScheduledJob = async () => {
    if (!jobName.trim() || !jobGoal.trim()) return;
    const res = await api.post('/api/personal/jobs', {
      name: jobName.trim(),
      goal_prompt: jobGoal.trim(),
      schedule_type: 'daily',
      timezone,
    });
    if (res.ok) {
      setJobName('');
      setJobGoal('');
      toast({ title: 'Scheduled', description: 'Durable timezone-aware job created.' });
      loadAll().catch(() => {});
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="Personal Workspace"
        description="User-scoped goals, progress tracking, deadline-aware briefings, and durable timezone-aware schedules"
      />

      <div className="p-6 max-w-7xl mx-auto w-full grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Goals */}
        <div className="lg:col-span-2 flex flex-col gap-4">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Target size={14} /> Add Personal Goal
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Goal title..."
                className="md:col-span-1 px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
              />
              <input
                type="date"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
              />
              <div className="flex gap-2">
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="flex-1 px-2 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
                >
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </select>
                <button
                  onClick={createGoal}
                  className="px-3 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs flex items-center gap-1"
                >
                  <Plus size={14} /> Add
                </button>
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            {goals.length === 0 ? (
              <div className="p-6 rounded-lg bg-black/25 border border-white/5 text-xs text-zinc-500 text-center">
                No personal goals recorded yet.
              </div>
            ) : (
              goals.map((g) => (
                <div key={g.id} className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-2">
                  <div className="flex items-center justify-between">
                    <div className="font-medium text-sm text-white flex items-center gap-2">
                      <CheckCircle2 size={14} className={g.status === 'completed' ? 'text-green-400' : 'text-zinc-500'} />
                      {g.title}
                    </div>
                    <span className="text-[10px] uppercase px-2 py-0.5 rounded bg-white/10 text-zinc-300">
                      {g.priority} • {g.status}
                    </span>
                  </div>
                  <div className="flex items-center gap-3 text-xs">
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={Math.round(g.progress || 0)}
                      onChange={(e) => updateProgress(g.id, Number(e.target.value))}
                      className="flex-1 accent-[var(--accent-cyan)]"
                    />
                    <span className="font-mono text-[var(--accent-cyan)] w-10 text-right">
                      {Math.round(g.progress || 0)}%
                    </span>
                  </div>
                  {g.deadline && (
                    <div className="text-[11px] text-zinc-400 flex items-center gap-1">
                      <Calendar size={12} /> Deadline: {g.deadline}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* Personalized Briefing & Durable Schedules */}
        <div className="flex flex-col gap-4">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-2">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Sparkles size={14} className="text-[var(--accent-cyan)]" /> Personalized Briefing
            </h3>
            {briefing ? (
              <div className="text-xs text-zinc-300 space-y-2">
                <p>{briefing.summary}</p>
                {briefing.upcoming_deadlines?.length > 0 && (
                  <div className="text-amber-300">
                    Upcoming deadlines: {briefing.upcoming_deadlines.length}
                  </div>
                )}
                {briefing.proactive_suggestions?.map((s: string, i: number) => (
                  <div key={i} className="p-2 rounded bg-white/5 text-zinc-200">
                    • {s}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-zinc-500">Loading briefing...</p>
            )}
          </div>

          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-2.5">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Clock size={14} /> Durable Scheduled Jobs ({jobs.length})
            </h3>
            <input
              value={jobName}
              onChange={(e) => setJobName(e.target.value)}
              placeholder="Schedule name (e.g., Morning Briefing)"
              className="px-2.5 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white"
            />
            <input
              value={jobGoal}
              onChange={(e) => setJobGoal(e.target.value)}
              placeholder="Goal or reminder prompt"
              className="px-2.5 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white"
            />
            <div className="flex gap-2">
              <input
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                placeholder="Timezone (e.g., UTC, Asia/Kolkata)"
                className="flex-1 px-2.5 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white"
              />
              <button onClick={createScheduledJob} className="px-3 py-1.5 rounded bg-white/10 text-xs text-white">
                Save
              </button>
            </div>
            <div className="flex flex-col gap-1.5 mt-1">
              {jobs.map((j) => (
                <div key={j.id} className="p-2 rounded bg-black/40 border border-white/5 text-[11px]">
                  <div className="text-zinc-200 font-medium">{j.name}</div>
                  <div className="text-zinc-500">{j.schedule_type} • {j.timezone}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </PageShell>
  );
}
