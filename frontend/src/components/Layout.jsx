import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  FilePlus2,
  GitCompareArrows,
  History,
  Settings,
  FlaskConical,
} from 'lucide-react';
import { Logo, HealthBadge, DisclosureBanner } from './ui';

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/dashboard#upload', label: 'New Document', icon: FilePlus2 },
  { to: '/comparison', label: 'Document Comparison', icon: GitCompareArrows },
  { to: '/evaluation', label: 'Evaluation', icon: FlaskConical },
  { to: '/history', label: 'Review History', icon: History },
  { to: '/settings', label: 'Settings', icon: Settings },
];

function navClass({ isActive }, hashMatch) {
  const active = hashMatch ?? isActive;
  return `flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition whitespace-nowrap ${
    active
      ? 'bg-teal-600 text-white shadow-card'
      : 'text-slate-300 hover:bg-white/10 hover:text-white'
  }`;
}

export default function Layout() {
  const location = useLocation();
  const onDashboard = location.pathname === '/dashboard';
  const uploadActive = onDashboard && location.hash === '#upload';

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Sidebar (desktop) / top bar (mobile) */}
      <aside className="shrink-0 bg-navy-900 lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-64 lg:flex-col">
        <div className="flex items-center justify-between px-5 py-4 lg:py-6">
          <Logo dark />
          <div className="lg:hidden">
            <HealthBadge />
          </div>
        </div>
        <nav className="slim-scroll flex gap-1.5 overflow-x-auto px-3 pb-4 lg:flex-col lg:overflow-visible lg:px-3 lg:pb-0">
          {NAV.map((item) => {
            const Icon = item.icon;
            const isUpload = item.to.includes('#upload');
            const isDashboard = item.to === '/dashboard';
            return (
              <NavLink
                key={item.label}
                to={item.to}
                end={item.end}
                className={(state) =>
                  navClass(state, isUpload ? uploadActive : isDashboard ? onDashboard && !uploadActive : undefined)
                }
              >
                <Icon className="h-[18px] w-[18px] shrink-0" />
                {item.label}
              </NavLink>
            );
          })}
        </nav>
        <div className="mt-auto hidden px-5 py-5 lg:block">
          <p className="text-xs leading-relaxed text-slate-400">
            Multilingual proofreading and document comparison with meaning protection for
            English, Hindi, Bengali, Assamese and Telugu (తెలుగు) government documents.
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 hidden items-center justify-end gap-3 border-b border-line bg-surface/85 px-6 py-3 backdrop-blur lg:flex">
          <HealthBadge />
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <DisclosureBanner className="mb-6" />
          <Outlet />
        </main>
        <footer className="border-t border-line px-6 py-4 text-center text-xs text-muted">
          BhashaGuard AI · Corrections are suggestions — a human reviewer always makes the final
          decision.
        </footer>
      </div>
    </div>
  );
}
