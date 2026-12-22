'use client';

import { useEffect, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Bell, ChevronDown, LogOut, Megaphone, Menu, Network, PanelLeftClose, PanelLeftOpen, Settings2, Sparkles, Target, UserRound, Users, X } from 'lucide-react';
import ThemeToggle from '@/components/ThemeToggle';
import type { AuthUser } from '@/lib/api';
import { clearSession, getSessionUser, userDisplayName, userInitials } from '@/lib/auth';

export type AppSection = 'people' | 'discover' | 'leads' | 'campaigns' | 'profile' | 'settings';

type AppShellProps = {
  section: AppSection;
  breadcrumb: string;
  children: ReactNode;
  contentClassName?: string;
};

const SIDEBAR_COLLAPSED_KEY = 'peoplegraph.sidebar.collapsed';

const navigation: { label: string; section: AppSection; href: string; icon: typeof Users }[] = [
  { label: 'People', section: 'people', href: '/workspace', icon: Users },
  { label: 'Discover', section: 'discover', href: '/discover', icon: Sparkles },
  { label: 'Leads', section: 'leads', href: '/leads', icon: Target },
  { label: 'Campaigns', section: 'campaigns', href: '/campaigns', icon: Megaphone },
  { label: 'Profile', section: 'profile', href: '/profile', icon: UserRound },
];

export default function AppShell({ section, breadcrumb, children, contentClassName }: AppShellProps) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  useEffect(() => {
    const session = getSessionUser();
    if (!session) {
      router.replace('/');
      return;
    }
    setUser(session);
    try {
      setCollapsed(window.localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1');
    } catch {
      // Ignore storage failures and keep the expanded default.
    }
    setReady(true);
  }, [router]);

  function toggleCollapsed() {
    setCollapsed((current) => {
      const next = !current;
      try {
        window.localStorage.setItem(SIDEBAR_COLLAPSED_KEY, next ? '1' : '0');
      } catch {
        // Preference persistence is optional.
      }
      return next;
    });
  }

  function handleLogout() {
    clearSession();
    setMobileNavOpen(false);
    router.replace('/');
  }

  if (!ready || !user) {
    return (
      <main className="app-shell app-shell-loading" aria-busy="true">
        <p className="app-shell-loading-copy">Loading workspace…</p>
      </main>
    );
  }

  const initials = userInitials(user);
  const displayName = userDisplayName(user);
  const sidebarClass = [
    'app-sidebar',
    mobileNavOpen ? 'app-sidebar-open' : '',
    collapsed ? 'app-sidebar-collapsed' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <main className={`app-shell ${collapsed ? 'app-shell-collapsed' : ''}`}>
      <aside className={sidebarClass}>
        <div className="sidebar-brand">
          <button
            type="button"
            className="sidebar-collapse"
            onClick={toggleCollapsed}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
          <div className="brand-mark"><Network size={18} /></div>
          <span className="sidebar-brand-text">PeopleGraph <b>AI</b></span>
          <button className="sidebar-close" onClick={() => setMobileNavOpen(false)} aria-label="Close navigation">
            <X size={18} />
          </button>
        </div>

        <div className="workspace-switch" title="PeopleGraph">
          <div className="workspace-avatar">{initials.slice(0, 1)}</div>
          <div className="workspace-label">
            <strong>PeopleGraph</strong>
            <span>Growth workspace</span>
          </div>
          <ChevronDown size={15} className="workspace-chevron" />
        </div>

        <div className="nav-section-label">WORKSPACE</div>
        <nav className="app-nav" aria-label="Main navigation">
          {navigation.map(({ label, section: itemSection, href, icon: Icon }) => {
            const active = itemSection === section;
            return (
              <Link
                key={label}
                href={href}
                className={`app-nav-link ${active ? 'app-nav-active' : ''}`}
                aria-current={active ? 'page' : undefined}
                title={label}
                onClick={() => setMobileNavOpen(false)}
              >
                <Icon size={17} strokeWidth={1.8} />
                <span>{label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="sidebar-bottom">
          <Link
            href="/settings"
            className={`app-nav-link ${section === 'settings' ? 'app-nav-active' : ''}`}
            aria-current={section === 'settings' ? 'page' : undefined}
            title="Settings"
            onClick={() => setMobileNavOpen(false)}
          >
            <Settings2 size={17} strokeWidth={1.8} />
            <span>Settings</span>
          </Link>
          <button type="button" className="app-nav-link app-nav-button" title="Logout" onClick={handleLogout}>
            <LogOut size={17} strokeWidth={1.8} />
            <span>Logout</span>
          </button>
          <div className="sidebar-user" title={displayName}>
            <div className="sidebar-avatar">{initials}</div>
            <div className="sidebar-user-copy">
              <strong>{displayName}</strong>
              <span>{user.email}</span>
            </div>
          </div>
        </div>
      </aside>

      {mobileNavOpen && (
        <button className="sidebar-backdrop" onClick={() => setMobileNavOpen(false)} aria-label="Close menu" />
      )}

      <section className="app-main">
        <header className="app-topbar">
          <button className="mobile-menu-button" onClick={() => setMobileNavOpen(true)} aria-label="Open navigation">
            <Menu size={20} />
          </button>
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span className="breadcrumb-slash">/</span>
            <strong>{breadcrumb}</strong>
          </div>
          <div className="topbar-actions">
            <ThemeToggle />
            <button className="icon-button" type="button" aria-label="Notifications">
              <Bell size={17} />
              <span />
            </button>
            <span className="topbar-divider" />
            <button className="topbar-avatar" type="button" aria-label="Your account">
              {initials}
            </button>
          </div>
        </header>

        <div className={contentClassName ?? 'app-content'}>{children}</div>
      </section>
    </main>
  );
}
