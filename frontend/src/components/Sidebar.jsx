import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ChevronDown, ChevronRight, Database, LogOut, PanelLeftClose } from 'lucide-react';
import { useAuth } from '../auth/AuthContext';
import { useAppSettings } from '../context/AppSettingsContext';
import { MenuIcon } from '../config/menuIcons.jsx';
import { apiFetch } from '../api';

const STORAGE_SECTIONS = 'sidebar-collapsed-sections';
const STORAGE_GROUPS = 'sidebar-collapsed-groups';

function loadCollapsedSet(key) {
  try {
    const raw = localStorage.getItem(key);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? new Set(parsed) : new Set();
  } catch {
    return new Set();
  }
}

function saveCollapsedSet(key, set) {
  try {
    localStorage.setItem(key, JSON.stringify([...set]));
  } catch {
    /* ignore */
  }
}

function isChildIcon(icon) {
  return icon === 'Minus' || String(icon || '').startsWith('Sub:');
}

function displayIcon(icon) {
  const name = String(icon || '');
  return name.startsWith('Sub:') ? name.slice(4) : name;
}

/** Sub-menu (icon Minus atau Sub:NamaIkon) digabung ke item induk sebelumnya dalam section yang sama. */
function buildMenuGroups(items) {
  const groups = [];
  let parent = null;
  let children = [];

  const flush = () => {
    if (!parent) return;
    if (children.length > 0) {
      groups.push({ type: 'group', item: parent, children: [...children] });
    } else {
      groups.push({ type: 'link', item: parent });
    }
    parent = null;
    children = [];
  };

  for (const item of items) {
    if (isChildIcon(item.icon)) {
      if (parent) children.push(item);
      else groups.push({ type: 'link', item });
    } else {
      flush();
      parent = item;
    }
  }
  flush();
  return groups;
}

function pathInSection(items, pathname, menuPaths) {
  return items.some((item) => isNavItemActive(item.path, pathname, menuPaths));
}

/** Hindari parent menu aktif saat halaman sub-menu (mis. /delivery-routes vs /delivery-routes/report). */
function isNavItemActive(itemPath, pathname, menuPaths) {
  if (pathname === itemPath) return true;
  if (itemPath === '/' || !pathname.startsWith(`${itemPath}/`)) return false;
  const hasMoreSpecificMenu = menuPaths.some(
    (p) =>
      p !== itemPath &&
      p.startsWith(`${itemPath}/`) &&
      (pathname === p || pathname.startsWith(`${p}/`)),
  );
  return !hasMoreSpecificMenu;
}

function pathInGroup(group, pathname, menuPaths) {
  if (group.type === 'link') {
    return isNavItemActive(group.item.path, pathname, menuPaths);
  }
  const { item, children } = group;
  if (isNavItemActive(item.path, pathname, menuPaths)) return true;
  return children.some((c) => isNavItemActive(c.path, pathname, menuPaths));
}

const Sidebar = ({ onToggleHide, onMobileClose, isMobile = false }) => {
  const { user, logout } = useAuth();
  const { settings } = useAppSettings();
  const navigate = useNavigate();
  const location = useLocation();
  const pathname = location.pathname;

  const [collapsedSections, setCollapsedSections] = useState(() => loadCollapsedSet(STORAGE_SECTIONS));
  const [collapsedGroups, setCollapsedGroups] = useState(() => loadCollapsedSet(STORAGE_GROUPS));
  const [dbToolsAvailable, setDbToolsAvailable] = useState(false);
  const [pendingCourier, setPendingCourier] = useState(0);

  useEffect(() => {
    fetch('/api/db-tools/status', { credentials: 'include' })
      .then((r) => { if (r.ok) setDbToolsAvailable(true); })
      .catch(() => {});
  }, []);

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const menus = user?.menus ?? [];
  const canSeeCourier = menus.some((item) => item.path === '/courier-orders');

  useEffect(() => {
    if (!canSeeCourier) {
      setPendingCourier(0);
      return undefined;
    }
    let cancelled = false;
    const load = () => {
      apiFetch('/api/courier-orders/approval-alert')
        .then((data) => {
          if (!cancelled) setPendingCourier(Number(data?.pending) || 0);
        })
        .catch(() => {});
    };
    load();
    window.addEventListener('focus', load);
    window.addEventListener('courier-approval-changed', load);
    const timer = window.setInterval(load, 60000);
    return () => {
      cancelled = true;
      window.removeEventListener('focus', load);
      window.removeEventListener('courier-approval-changed', load);
      window.clearInterval(timer);
    };
  }, [canSeeCourier, pathname]);
  const menuPaths = useMemo(() => menus.map((m) => m.path), [menus]);
  const sections = useMemo(() => {
    const acc = {};
    const order = [];
    for (const item of menus) {
      if (!acc[item.section]) {
        acc[item.section] = [];
        order.push(item.section);
      }
      acc[item.section].push(item);
    }
    return order.map((section) => [section, acc[section]]);
  }, [menus]);

  const ensureActiveExpanded = useCallback(() => {
    setCollapsedSections((prev) => {
      const next = new Set(prev);
      let changed = false;
      for (const [section, items] of sections) {
        if (section === 'Utama') continue;
        if (pathInSection(items, pathname, menuPaths) && next.has(section)) {
          next.delete(section);
          changed = true;
        }
      }
      return changed ? next : prev;
    });

    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      let changed = false;
      for (const [, items] of sections) {
        for (const group of buildMenuGroups(items)) {
          if (group.type !== 'group') continue;
          const id = group.item.id;
          if (pathInGroup(group, pathname, menuPaths) && next.has(id)) {
            next.delete(id);
            changed = true;
          }
        }
      }
      return changed ? next : prev;
    });
  }, [sections, pathname, menuPaths]);

  useEffect(() => {
    ensureActiveExpanded();
  }, [ensureActiveExpanded]);

  useEffect(() => {
    saveCollapsedSet(STORAGE_SECTIONS, collapsedSections);
  }, [collapsedSections]);

  useEffect(() => {
    saveCollapsedSet(STORAGE_GROUPS, collapsedGroups);
  }, [collapsedGroups]);

  const toggleSection = (section) => {
    setCollapsedSections((prev) => {
      const next = new Set(prev);
      if (next.has(section)) next.delete(section);
      else next.add(section);
      return next;
    });
  };

  const toggleGroup = (id) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleNavClick = () => {
    if (onMobileClose) onMobileClose();
  };

  const renderNavLink = (item, { sub = false } = {}) => {
    const active = isNavItemActive(item.path, pathname, menuPaths);
    return (
      <Link
        key={item.id}
        to={item.path}
        className={`nav-link ${sub ? 'nav-link-sub' : ''} ${active ? 'active' : ''}`}
        onClick={handleNavClick}
      >
        {sub && displayIcon(item.icon) === 'Minus' ? (
          <span className="nav-link-icon-spacer" aria-hidden="true" />
        ) : (
          <MenuIcon name={displayIcon(item.icon)} size={20} />
        )}
        <span className="nav-link-label">
          {item.label}
        </span>
        {item.path === '/courier-orders' && pendingCourier > 0 && (
          <span className="nav-alert-badge" title={`${pendingCourier} order belum disetujui finance`}>
            {pendingCourier > 99 ? '99+' : pendingCourier}
          </span>
        )}
      </Link>
    );
  };

  const renderGroup = (group) => {
    if (group.type === 'link') {
      return renderNavLink(group.item);
    }

    const { item, children } = group;
    const isOpen = !collapsedGroups.has(item.id);
    const childActive = children.some((c) => isNavItemActive(c.path, pathname, menuPaths));
    const parentOwnsPage = !children.some((child) => child.path === item.path);
    const parentActive = parentOwnsPage && isNavItemActive(item.path, pathname, menuPaths);
    const headerClass = `nav-group-header ${parentActive ? 'active' : ''} ${childActive ? 'has-active-child' : ''}`;
    const chevron = isOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />;

    return (
      <div key={item.id} className="nav-group">
        {parentOwnsPage ? (
          <div className={headerClass}>
            <Link to={item.path} className="nav-group-title" onClick={handleNavClick}>
              <MenuIcon name={item.icon} size={20} />
              <span className="nav-link-label">{item.label}</span>
            </Link>
            <button
              type="button"
              className="nav-group-chevron"
              onClick={() => toggleGroup(item.id)}
              aria-expanded={isOpen}
              aria-label={isOpen ? 'Sembunyikan sub menu' : 'Tampilkan sub menu'}
            >
              {chevron}
            </button>
          </div>
        ) : (
          <button
            type="button"
            className={headerClass}
            onClick={() => toggleGroup(item.id)}
            aria-expanded={isOpen}
            aria-label={isOpen ? 'Sembunyikan sub menu' : 'Tampilkan sub menu'}
          >
            <MenuIcon name={item.icon} size={20} />
            <span className="nav-link-label">{item.label}</span>
            {chevron}
          </button>
        )}
        {isOpen && (
          <div className="sidebar-submenu">
            {children.map((child) => renderNavLink(child, { sub: true }))}
          </div>
        )}
      </div>
    );
  };

  return (
    <aside className={`sidebar ${isMobile ? 'sidebar-mobile' : ''}`}>
      <div className="sidebar-brand">
        <div className="sidebar-brand-info">
          {settings.logo_base64 && (
            <img
              src={settings.logo_base64.startsWith('data:') ? settings.logo_base64 : `data:image/png;base64,${settings.logo_base64}`}
              alt="Logo"
              className="sidebar-brand-logo"
            />
          )}
          <div>
            <h2 className="sidebar-brand-title">
              {settings.app_name}
            </h2>
            {settings.app_subtitle && (
              <p className="sidebar-brand-subtitle">{settings.app_subtitle}</p>
            )}
          </div>
        </div>
        {onToggleHide && (
          <button
            type="button"
            className="sidebar-hide-btn"
            onClick={onToggleHide}
            aria-label="Sembunyikan sidebar"
            title="Sembunyikan sidebar"
          >
            <PanelLeftClose size={22} />
          </button>
        )}
      </div>

      {user && (
        <div className="sidebar-user">
          <div className="sidebar-user-name">{user.full_name}</div>
          <div className="sidebar-user-role">{user.role_label}</div>
        </div>
      )}

      <nav className="sidebar-nav">
        {sections.map(([section, items]) => {
          const groups = buildMenuGroups(items);
          const sectionOpen = section === 'Utama' || !collapsedSections.has(section);
          const sectionPending = items.some((item) => item.path === '/courier-orders') ? pendingCourier : 0;

          return (
            <React.Fragment key={section}>
              {section !== 'Utama' && (
                <button
                  type="button"
                  className="sidebar-section sidebar-section-btn"
                  onClick={() => toggleSection(section)}
                  aria-expanded={sectionOpen}
                >
                  <span>{section}</span>
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                    {!sectionOpen && sectionPending > 0 && (
                      <span className="nav-alert-badge" title={`${sectionPending} order belum disetujui finance`}>
                        {sectionPending > 99 ? '99+' : sectionPending}
                      </span>
                    )}
                    {sectionOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </span>
                </button>
              )}
              {sectionOpen &&
                groups.map((group) =>
                  section === 'Utama' ? renderNavLink(group.item) : renderGroup(group),
                )}
            </React.Fragment>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        {dbToolsAvailable && (
          <Link to="/db-tools" className={`nav-link ${pathname === '/db-tools' ? 'active' : ''}`} style={{ marginBottom: '0.5rem', fontSize: '0.85rem' }} onClick={handleNavClick}>
            <Database size={16} />
            <span>DB Tools</span>
          </Link>
        )}
        <button type="button" className="logout-btn" onClick={handleLogout}>
          <LogOut size={18} />
          <span>Logout</span>
        </button>
      </div>
    </aside>
  );
};

export default Sidebar;
