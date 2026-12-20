import { useEffect, useState } from 'react';
import { Database, Headphones, ShieldCheck, TrendingUp } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { ActionButton, MetricTile, SurfacePanel } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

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
    void loadData();
  }, []);

  const seedDemo = async () => {
    const res = await api.post('/api/support/seed-demo');
    if (res.ok) {
      toast({ title: 'Catalog ready', description: 'Demo products and policies seeded.' });
      await loadData();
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
      toast({ title: 'Customer created', description: `ID: ${res.data.id}` });
    }
  };

  const submitEnquiry = async () => {
    if (!customerId || !subject.trim() || !message.trim()) {
      toast({ title: 'Missing fields', description: 'Select a customer ID and enter subject & message.', variant: 'destructive' });
      return;
    }
    const res = await api.post('/api/support/enquiries', {
      customer_id: customerId,
      subject,
      message,
    });
    if (res.ok) {
      setTicketOut(res.data);
      await loadData();
    } else {
      toast({ title: 'Enquiry error', description: res.detail, variant: 'destructive' });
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
      await loadData();
    }
  };

  return (
    <AppShell
      title="Customer Operations"
      subtitle="Policy-grounded ticketing, refund approval gates, and sales lead qualification"
      actions={
        <ActionButton size="xs" variant="secondary" onClick={() => void seedDemo()}>
          <Database size={12} /> Seed Demo Catalog
        </ActionButton>
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {dashboard && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
            <MetricTile label="Resolved Tickets" value={dashboard.ticket_counts?.resolved ?? 0} tone="success" />
            <MetricTile label="Escalated Tickets" value={dashboard.ticket_counts?.escalated ?? 0} tone="warning" />
            <MetricTile
              label="Qualified Leads"
              value={(dashboard.lead_counts?.hot ?? 0) + (dashboard.lead_counts?.warm ?? 0)}
              tone="cyan"
            />
            <MetricTile label="Catalog / Policies" value={`${catalog.products.length} / ${catalog.policies.length}`} />
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <SurfacePanel title="Customer Support Desk" action={<Headphones size={14} className="text-[var(--j-cyan)]" />}>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <input
                  value={custName}
                  onChange={(e) => setCustName(e.target.value)}
                  placeholder="Name"
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                />
                <input
                  value={custEmail}
                  onChange={(e) => setCustEmail(e.target.value)}
                  placeholder="Email"
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                />
                <ActionButton size="xs" variant="secondary" onClick={() => void createCustomer()}>
                  Create Customer
                </ActionButton>
              </div>
              <input
                value={customerId}
                onChange={(e) => setCustomerId(e.target.value)}
                placeholder="Customer ID (cust_...)"
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono"
              />
              <input
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Ticket subject (e.g., Refund request)"
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
              />
              <textarea
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                rows={3}
                placeholder="Customer enquiry..."
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
              />
              <ActionButton variant="primary" onClick={() => void submitEnquiry()} className="w-full">
                Process Enquiry
              </ActionButton>
              {ticketOut && (
                <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1">
                  <div className="font-mono text-[var(--j-cyan)]">
                    Ticket {ticketOut.ticket_id} · {ticketOut.status}
                  </div>
                  <p className="text-[var(--j-ice)]">{ticketOut.reply}</p>
                  {ticketOut.approval_id && (
                    <div className="text-[var(--j-warning)] flex items-center gap-1">
                      <ShieldCheck size={12} /> Manager approval queued: {ticketOut.approval_id}
                    </div>
                  )}
                </div>
              )}
            </div>
          </SurfacePanel>

          <SurfacePanel title="Sales Lead Qualification" action={<TrendingUp size={14} className="text-[var(--j-success)]" />}>
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <input
                  value={leadName}
                  onChange={(e) => setLeadName(e.target.value)}
                  placeholder="Contact name"
                  className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                />
                <input
                  value={leadEmail}
                  onChange={(e) => setLeadEmail(e.target.value)}
                  placeholder="Contact email"
                  className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                />
              </div>
              <input
                value={leadCompany}
                onChange={(e) => setLeadCompany(e.target.value)}
                placeholder="Company"
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
              />
              <textarea
                value={leadEnquiry}
                onChange={(e) => setLeadEnquiry(e.target.value)}
                rows={3}
                placeholder="Inbound business enquiry..."
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
              />
              <ActionButton variant="success" onClick={() => void submitLead()} className="w-full">
                Qualify Lead & Draft Follow-Up
              </ActionButton>
              {leadOut && (
                <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1.5">
                  <div className="font-mono text-[var(--j-success)]">
                    {leadOut.lead_id} · {leadOut.qualification?.toUpperCase()} (score {leadOut.score})
                  </div>
                  <p className="text-[var(--j-ice)]">{leadOut.follow_up_draft}</p>
                </div>
              )}
            </div>
          </SurfacePanel>
        </div>
      </div>
    </AppShell>
  );
}
