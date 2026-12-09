import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Database, Headphones, ShieldCheck, TrendingUp } from 'lucide-react';

export function SupportPage() {
  const [catalog, setCatalog] = useState<{ products: any[]; policies: any[] }>({ products: [], policies: [] });
  const [dashboard, setDashboard] = useState<any>(null);
  const [custName, setCustName] = useState('Demo Customer');
  const [custEmail, setCustEmail] = useState('customer@demo.local');
  const [customerId, setCustomerId] = useState('');
  const [subject, setSubject] = useState('');
  const [message, setMessage] = useState('');
  const [ticketOut, setTicketOut] = useState<any>(null);
  const [leadName, setLeadName] = useState('');
  const [leadEmail, setLeadEmail] = useState('');
  const [leadCompany, setLeadCompany] = useState('');
  const [leadEnquiry, setLeadEnquiry] = useState('');
  const [leadOut, setLeadOut] = useState<any>(null);

  const loadData = async () => {
    const [catRes, dashRes] = await Promise.all([
      api.get('/api/support/catalog'),
      api.get('/api/support/dashboard'),
    ]);
    if (catRes.ok) setCatalog(catRes.data);
    if (dashRes.ok) setDashboard(dashRes.data);
  };

  useEffect(() => {
    loadData().catch(() => {});
  }, []);

  const seedDemo = async () => {
    const res = await api.post('/api/support/seed-demo');
    if (res.ok) {
      toast({ title: 'Catalog Ready', description: 'Demo products and policies seeded.' });
      loadData().catch(() => {});
    } else {
      toast({ title: 'Notice', description: res.detail, variant: 'destructive' });
    }
  };

  const createCustomer = async () => {
    const res = await api.post('/api/support/customers', {
      full_name: custName,
      email: custEmail,
      tier: 'standard',
    });
    if (res.ok) {
      setCustomerId(res.data.id);
      toast({ title: 'Customer Profile Created', description: `ID: ${res.data.id}` });
    }
  };

  const submitEnquiry = async () => {
    if (!customerId || !subject.trim() || !message.trim()) {
      toast({ title: 'Missing fields', description: 'Create/select a customer ID and enter subject & message.', variant: 'destructive' });
      return;
    }
    const res = await api.post('/api/support/enquiries', {
      customer_id: customerId,
      subject,
      message,
    });
    if (res.ok) {
      setTicketOut(res.data);
      loadData().catch(() => {});
    } else {
      toast({ title: 'Enquiry Error', description: res.detail, variant: 'destructive' });
    }
  };

  const submitLead = async () => {
    if (!leadName.trim() || !leadEmail.trim() || !leadEnquiry.trim()) return;
    const res = await api.post('/api/support/leads', {
      contact_name: leadName,
      contact_email: leadEmail,
      company: leadCompany,
      enquiry: leadEnquiry,
    });
    if (res.ok) {
      setLeadOut(res.data);
      loadData().catch(() => {});
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="Customer Operations"
        description="Permissioned customer records, policy-grounded ticketing, refund approval gates, sales lead qualification, and escalation"
        actions={
          <button
            onClick={seedDemo}
            className="px-3 py-1.5 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs flex items-center gap-1.5"
          >
            <Database size={14} /> Seed Demo Catalog
          </button>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        {dashboard && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Resolved Tickets</div>
              <div className="text-xl font-mono text-green-400">{dashboard.ticket_counts?.resolved ?? 0}</div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Escalated Tickets</div>
              <div className="text-xl font-mono text-amber-400">{dashboard.ticket_counts?.escalated ?? 0}</div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Qualified Leads (Hot/Warm)</div>
              <div className="text-xl font-mono text-[var(--accent-cyan)]">
                {(dashboard.lead_counts?.hot ?? 0) + (dashboard.lead_counts?.warm ?? 0)}
              </div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Catalog Products / Policies</div>
              <div className="text-xl font-mono text-white">
                {catalog.products.length} / {catalog.policies.length}
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Customer Support Enquiry */}
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <Headphones size={14} /> Customer Support Desk (Scoped & Cited)
            </h3>
            <div className="grid grid-cols-3 gap-2">
              <input value={custName} onChange={(e) => setCustName(e.target.value)} placeholder="Name" className="px-2 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
              <input value={custEmail} onChange={(e) => setCustEmail(e.target.value)} placeholder="Email" className="px-2 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
              <button onClick={createCustomer} className="px-2 py-1.5 rounded bg-white/10 text-xs text-white">Create Customer</button>
            </div>
            <input value={customerId} onChange={(e) => setCustomerId(e.target.value)} placeholder="Authenticated Customer ID (cust_...)" className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono" />
            <input value={subject} onChange={(e) => setSubject(e.target.value)} placeholder="Ticket subject (e.g., Refund request)" className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={3} placeholder="Customer enquiry..." className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
            <button onClick={submitEnquiry} className="px-3 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs font-medium">
              Process Enquiry
            </button>
            {ticketOut && (
              <div className="p-3 rounded bg-black/50 border border-white/10 text-xs space-y-1">
                <div className="font-mono text-[var(--accent-cyan)]">
                  Ticket {ticketOut.ticket_id} • {ticketOut.status}
                </div>
                <p className="text-zinc-200">{ticketOut.reply}</p>
                {ticketOut.approval_id && (
                  <div className="text-amber-300 flex items-center gap-1">
                    <ShieldCheck size={12} /> Manager approval queued: {ticketOut.approval_id}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Sales Lead Qualification */}
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
              <TrendingUp size={14} /> Sales Lead Qualification & Follow-Up Draft
            </h3>
            <div className="grid grid-cols-2 gap-2">
              <input value={leadName} onChange={(e) => setLeadName(e.target.value)} placeholder="Contact Name" className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
              <input value={leadEmail} onChange={(e) => setLeadEmail(e.target.value)} placeholder="Contact Email" className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
            </div>
            <input value={leadCompany} onChange={(e) => setLeadCompany(e.target.value)} placeholder="Company" className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
            <textarea value={leadEnquiry} onChange={(e) => setLeadEnquiry(e.target.value)} rows={3} placeholder="Inbound business enquiry..." className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white" />
            <button onClick={submitLead} className="px-3 py-2 rounded bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-xs font-medium">
              Qualify Lead & Draft Follow-Up
            </button>
            {leadOut && (
              <div className="p-3 rounded bg-black/50 border border-white/10 text-xs space-y-1.5">
                <div className="font-mono text-emerald-300">
                  {leadOut.lead_id} • {leadOut.qualification?.toUpperCase()} (score {leadOut.score})
                </div>
                <p className="text-zinc-200">{leadOut.follow_up_draft}</p>
              </div>
            )}
          </div>
        </div>
      </div>
    </PageShell>
  );
}
