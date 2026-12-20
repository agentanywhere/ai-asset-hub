'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Search,
  Cpu,
  MessageSquare,
  Database,
  FileArchive,
  Boxes,
  HelpCircle,
  Key,
  ScrollText,
  Rocket,
  Plug,
  FlaskConical,
  ClipboardCheck,
  Shield,
  Compass,
  Activity,
  BarChart2,
  GitBranch,
} from 'lucide-react';
import clsx from 'clsx';
import { api } from '@/lib/api';

const mainNav = [
  { href: '/', label: 'Asset catalog', icon: LayoutDashboard },
  { href: '/search', label: 'Search', icon: Search },
  { href: '/discover', label: 'Discover', icon: Compass },
  { href: '/models', label: 'Models', icon: Cpu },
  { href: '/datasets', label: 'Datasets', icon: Database },
  { href: '/prompts', label: 'Prompts', icon: MessageSquare },
  { href: '/applications', label: 'Applications', icon: Rocket },
  { href: '/tools', label: 'Tools', icon: Plug },
  { href: '/artifacts', label: 'Artifacts', icon: FileArchive },
  { href: '/modules', label: 'Modules', icon: Boxes },
  { href: '/experiments', label: 'Experiments', icon: FlaskConical },
  { href: '/evaluations', label: 'Evaluations', icon: ClipboardCheck },
] as const;

const helpNav = [{ href: '/help', label: 'Help', icon: HelpCircle }] as const;
const governanceNav = [{ href: '/admin/governance', label: 'Governance', icon: Shield }] as const;
const adminOnlyNav = [
  { href: '/settings/api-keys', label: 'API keys', icon: Key },
  { href: '/admin/observability', label: 'Observability', icon: Activity },
  { href: '/admin/audit', label: 'Audit log', icon: ScrollText },
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const [isAdmin, setIsAdmin] = useState(false);
  const [showGovernance, setShowGovernance] = useState(false);
  const [showInsights, setShowInsights] = useState(false);
  const [pendingApprovals, setPendingApprovals] = useState(0);

  useEffect(() => {
    let cancelled = false;
    async function loadPendingCount() {
      try {
        const me = await api.getMe();
        if (cancelled) return;
        const admin = me.role === 'admin';
        setIsAdmin(admin);
        setShowGovernance(admin || me.role === 'editor');
        if (!admin) {
          setPendingApprovals(0);
        } else {
          const pending = await api.getPendingModuleApprovals(200);
          if (!cancelled) setPendingApprovals(pending.length);
        }
        const edition = await api.getEdition().catch(() => ({ edition: 'community' }));
        if (!cancelled && edition.edition === 'enterprise') setShowInsights(true);
      } catch {
        if (!cancelled) {
          setIsAdmin(false);
          setShowGovernance(false);
          setShowInsights(false);
          setPendingApprovals(0);
        }
      }
    }
    loadPendingCount();
    return () => {
      cancelled = true;
    };
  }, []);

  const nav = [
    ...mainNav,
    ...(showInsights
      ? ([
          { href: '/insights', label: 'Insights', icon: BarChart2 },
          { href: '/lineage/explore', label: 'Lineage', icon: GitBranch },
        ] as const)
      : []),
    ...(showGovernance ? governanceNav : []),
    ...(isAdmin ? adminOnlyNav : []),
    ...helpNav,
  ];

  return (
    <aside className="sidebar">
      <div className="sidebar-header">
        <div className="sidebar-logo">
          <span className="logo-accent">AI</span>
          <span className="logo-text">Asset Hub</span>
        </div>
      </div>
      <nav className="sidebar-nav" aria-label="Sidebar">
        {nav.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            className={clsx('nav-item', pathname === href && 'active')}
          >
            <Icon size={18} className="nav-icon" strokeWidth={2.2} />
            <span>{label}</span>
            {href === '/modules' && isAdmin && pendingApprovals > 0 && (
              <span className="nav-count-chip" title={`${pendingApprovals} pending approvals`}>
                {pendingApprovals}
              </span>
            )}
          </Link>
        ))}
      </nav>
    </aside>
  );
}
