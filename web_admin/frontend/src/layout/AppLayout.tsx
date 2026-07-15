import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Sidebar } from './Sidebar';

const SIDEBAR_COLLAPSED_KEY = 'web-admin.sidebar.collapsed';
const MOBILE_MQ = '(max-width: 768px)';

interface AppLayoutProps {
  children: ReactNode;
}

function readCollapsedFromStorage(): boolean {
  try {
    const raw = localStorage.getItem(SIDEBAR_COLLAPSED_KEY);
    if (raw === '1') return true;
    if (raw === '0') return false;
    return false;
  } catch {
    return false;
  }
}

function writeCollapsedToStorage(collapsed: boolean): void {
  try {
    localStorage.setItem(SIDEBAR_COLLAPSED_KEY, collapsed ? '1' : '0');
  } catch {
    // Ignore quota / private-mode failures; UI state still works in-memory.
  }
}

function getIsMobile(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia(MOBILE_MQ).matches;
}

export function AppLayout({ children }: AppLayoutProps) {
  const [collapsed, setCollapsed] = useState<boolean>(() => readCollapsedFromStorage());
  const [isMobile, setIsMobile] = useState<boolean>(() => getIsMobile());
  const [mobileOpen, setMobileOpen] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const drawerWasOpenRef = useRef(false);

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return;
    }
    const mql = window.matchMedia(MOBILE_MQ);
    const onChange = (event: MediaQueryListEvent) => {
      setIsMobile(event.matches);
      // Entering mobile: force closed drawer. Leaving mobile: drop drawer/overlay residue.
      setMobileOpen(false);
    };
    // Sync once in case hydration/SSR mismatch (none today, but safe).
    setIsMobile(mql.matches);
    setMobileOpen(false);
    mql.addEventListener('change', onChange);
    return () => mql.removeEventListener('change', onChange);
  }, []);

  const closeDrawer = useCallback(() => {
    setMobileOpen(false);
  }, []);

  useEffect(() => {
    if (!isMobile || !mobileOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isMobile, mobileOpen]);

  useEffect(() => {
    if (isMobile && mobileOpen) {
      drawerWasOpenRef.current = true;
      return;
    }
    if (drawerWasOpenRef.current) {
      // Closing an off-canvas drawer must not leave keyboard focus in an
      // inert/hidden navigation tree.
      menuButtonRef.current?.focus();
      drawerWasOpenRef.current = false;
    }
  }, [isMobile, mobileOpen]);

  const handleToggle = useCallback(() => {
    if (isMobile) {
      setMobileOpen((open) => !open);
      return;
    }
    setCollapsed((prev) => {
      const next = !prev;
      writeCollapsedToStorage(next);
      return next;
    });
  }, [isMobile]);

  const handleNavigate = useCallback(() => {
    if (isMobile) {
      setMobileOpen(false);
    }
  }, [isMobile]);

  const layoutClass = [
    'app-layout',
    !isMobile && collapsed ? 'app-layout--collapsed' : '',
    isMobile ? 'app-layout--mobile' : '',
    isMobile && mobileOpen ? 'app-layout--drawer-open' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={layoutClass}>
      <Sidebar
        collapsed={!isMobile && collapsed}
        mobileOpen={mobileOpen}
        isMobile={isMobile}
        onToggle={handleToggle}
        onNavigate={handleNavigate}
      />
      {isMobile && mobileOpen && (
        <div
          className="app-layout__overlay"
          aria-hidden="true"
          onClick={closeDrawer}
          data-testid="sidebar-overlay"
        />
      )}
      <main className="app-layout__main">
        {isMobile && (
          <div className="app-layout__topbar">
            <button
              type="button"
              className="app-layout__menu-btn"
              onClick={handleToggle}
              aria-label={mobileOpen ? '关闭导航' : '打开导航'}
              aria-controls="primary-sidebar"
              aria-expanded={mobileOpen}
              data-testid="mobile-menu-button"
              ref={menuButtonRef}
            >
              ☰
            </button>
            <span className="app-layout__topbar-title">Web Admin</span>
          </div>
        )}
        {children}
      </main>
    </div>
  );
}
