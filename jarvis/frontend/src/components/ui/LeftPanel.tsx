import { useState } from 'react';
import { motion } from 'framer-motion';
import {
  Activity,
  BarChart3,
  BookOpen,
  Brain,
  Briefcase,
  Code2,
  Eye,
  Folder,
  Headphones,
  LogOut,
  Mic,
  Network,
  Settings,
  ShieldCheck,
  Sparkles,
  Target,
  Users,
  Wrench,
} from 'lucide-react';
import { Link, useLocation } from 'wouter';
import { clearAuthSession, getCurrentUser } from '../../lib/api';

const navSections = [
  {
    title: 'Core Platform',
    items: [
      { id: 'command', icon: Folder, label: 'Command Center', path: '/' },
      { id: 'agents', icon: Users, label: 'Agent Studio', path: '/agents' },
      { id: 'tools', icon: Wrench, label: 'Integration Hub', path: '/tools' },
      { id: 'workflows', icon: Network, label: 'Automation Studio', path: '/workflows' },
    ],
  },
  {
    title: 'Domain Studios',
    items: [
      { id: 'research', icon: BookOpen, label: 'Research Lab', path: '/research' },
      { id: 'developer', icon: Code2, label: 'Developer Studio', path: '/developer' },
      { id: 'personal', icon: Target, label: 'Personal Workspace', path: '/personal' },
      { id: 'support', icon: Headphones, label: 'Customer Ops', path: '/support' },
      { id: 'analytics', icon: BarChart3, label: 'Analytics Studio', path: '/analytics' },
    ],
  },
  {
    title: 'Multimodal & Memory',
    items: [
      { id: 'multimodal', icon: Sparkles, label: 'Multimodal Center', path: '/multimodal' },
      { id: 'vision', icon: Eye, label: 'Vision Lab', path: '/vision' },
      { id: 'voice', icon: Mic, label: 'Voice Studio', path: '/voice' },
      { id: 'memory', icon: Brain, label: 'Memory Manager', path: '/memory' },
    ],
  },
  {
    title: 'Trust & Operations',
    items: [
      { id: 'trust', icon: ShieldCheck, label: 'Trust Center', path: '/trust' },
      { id: 'monitor', icon: Activity, label: 'System Monitor', path: '/monitor' },
      { id: 'settings', icon: Settings, label: 'Settings & Models', path: '/settings' },
    ],
  },
];

export function LeftPanelContent({
  className = '',
  onNavigate,
}: {
  className?: string;
  onNavigate?: () => void;
}) {
  const [location] = useLocation();
  const [, setHovered] = useState<string | null>(null);
  const user = getCurrentUser();

  const handleSignOut = () => {
    clearAuthSession();
    window.dispatchEvent(new CustomEvent('jarvis:unauthorized'));
  };

  return (
    <div className={`flex flex-col h-full bg-[var(--bg-panel)] ${className}`}>
      {/* Header */}
      <div className="h-16 flex items-center px-5 border-b border-[var(--border-subtle)] shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-full bg-gradient-to-tr from-[var(--accent-cyan)] to-[var(--accent-blue)] flex items-center justify-center shadow-[0_0_15px_rgba(0,212,255,0.4)]">
            <div className="w-6 h-6 rounded-full bg-[#020408] flex items-center justify-center">
              <div className="w-2 h-2 rounded-full bg-[var(--accent-cyan)] animate-pulse" />
            </div>
          </div>
          <div>
            <h1 className="text-[var(--text-primary)] font-semibold tracking-wider text-sm">
              JARVIS OS
            </h1>
            <p className="text-[var(--text-muted)] text-[10px] tracking-widest uppercase">
              Multi-Agent Platform
            </p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav
        aria-label="Primary Workspace Navigation"
        className="flex-1 overflow-y-auto py-4 px-3 flex flex-col gap-4"
      >
        {navSections.map((section) => (
          <div key={section.title} className="flex flex-col gap-0.5">
            <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest text-zinc-500">
              {section.title}
            </div>
            {section.items.map((item) => {
              const isActive = location === item.path;
              return (
                <Link
                  key={item.id}
                  href={item.path}
                  className="block w-full"
                  onClick={onNavigate}
                >
                  <motion.div
                    onHoverStart={() => setHovered(item.id)}
                    onHoverEnd={() => setHovered(null)}
                    className={`
                      relative flex items-center gap-3 px-3 py-2 rounded-md cursor-pointer transition-colors duration-200
                      ${
                        isActive
                          ? 'bg-[rgba(0,212,255,0.12)] text-[var(--accent-cyan)]'
                          : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[rgba(255,255,255,0.03)]'
                      }
                    `}
                  >
                    {isActive && (
                      <div className="absolute left-0 top-1/2 -translate-y-1/2 w-1 h-5 bg-[var(--accent-cyan)] rounded-r-full shadow-[0_0_10px_rgba(0,212,255,0.8)]" />
                    )}
                    <item.icon size={16} />
                    <span className="text-xs font-medium tracking-wide truncate">
                      {item.label}
                    </span>
                  </motion.div>
                </Link>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Footer User Identity & Sign Out */}
      <div className="p-3 border-t border-[var(--border-subtle)] flex items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <Briefcase size={14} className="text-[var(--accent-cyan)] shrink-0" />
          <div className="truncate">
            <div className="text-zinc-200 font-medium truncate">
              {user?.username || 'Authorized Session'}
            </div>
            <div className="text-[10px] uppercase tracking-wider text-zinc-500">
              {user?.role || 'operator'}
            </div>
          </div>
        </div>
        <button
          onClick={handleSignOut}
          title="Sign out"
          aria-label="Sign out"
          className="p-1.5 rounded hover:bg-white/10 text-zinc-400 hover:text-red-400 transition-colors"
        >
          <LogOut size={14} />
        </button>
      </div>
    </div>
  );
}

export function LeftPanel() {
  return (
    <motion.div
      initial={{ x: -40, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ duration: 0.25 }}
      className="hidden lg:flex w-64 h-full border-r border-[var(--border-subtle)] backdrop-blur-xl flex-col z-10 shrink-0"
    >
      <LeftPanelContent />
    </motion.div>
  );
}
