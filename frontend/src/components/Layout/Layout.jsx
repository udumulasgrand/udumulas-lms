import React, { useState, useEffect, useMemo } from 'react'
import { Outlet, NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import AgentBadge from '../Agent/AgentBadge'
import ISTClock from '../ISTClock'
import {
  LayoutDashboard, BedDouble, Users, LogIn, Bell, BarChart2,
  Upload, Settings, Menu, X, LogOut, ChevronRight, ChevronDown, Shield,
  Calendar, Building2, Sparkles, ClipboardList, IndianRupee, Hotel
} from 'lucide-react'

// Keep the navigation permanently docked only on a genuinely desktop-sized,
// fine-pointer device. 10–13 inch tablets frequently report 1024–1366 CSS
// pixels in landscape (and Chrome's "Desktop site" can report even more), so
// a width-only check incorrectly consumed a large part of the screen with the
// sidebar. Tablets now use the full-width canvas and open the menu as a drawer.
const DESKTOP_NAV_MEDIA = '(min-width: 1280px) and (hover: hover) and (pointer: fine)'

function desktopNavMatches() {
  return typeof window !== 'undefined' && window.matchMedia(DESKTOP_NAV_MEDIA).matches
}

const navGroups = [
  {
    key: 'frontdesk',
    label: 'Front Desk',
    icon: Hotel,
    items: [
      { to: '/dashboard', icon: LayoutDashboard, label: 'Owner Dashboard' },
      { to: '/checkins', icon: LogIn, label: 'Check-ins', perm: 'checkins.read' },
      { to: '/rooms', icon: BedDouble, label: 'Room Board', perm: 'rooms.read' },
    ],
  },
  {
    key: 'guests',
    label: 'Guests & Reservations',
    icon: Calendar,
    items: [
      { to: '/customers', icon: Users, label: 'Guest Records', perm: 'customers.read' },
      { to: '/bookings', icon: ClipboardList, label: 'Bookings', perm: 'bookings.read' },
      { to: '/agencies', icon: Building2, label: 'Partners / OTA', adminOnly: true },
    ],
  },
  {
    key: 'operations',
    label: 'Operations',
    icon: Sparkles,
    items: [
      { to: '/alerts', icon: Bell, label: 'Alerts', perm: 'alerts.read' },
      { to: '/import', icon: Upload, label: 'Import Guests', adminOnly: true },
    ],
  },
  {
    key: 'business',
    label: 'Business',
    icon: IndianRupee,
    items: [
      { to: '/reports', icon: BarChart2, label: 'Reports', perm: 'reports.view' },
    ],
  },
  {
    key: 'admin',
    label: 'Admin & Security',
    icon: Shield,
    items: [
      { to: '/users', icon: Shield, label: 'Staff & Access', adminOnly: true },
      { to: '/settings', icon: Settings, label: 'Settings', adminOnly: true },
    ],
  },
]

export default function Layout() {
  const { user, logout, isAdmin, can } = useAuth()
  const { settings } = useSettings()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [isDesktop, setIsDesktop] = useState(desktopNavMatches)
  const location = useLocation()

  const visibleGroups = useMemo(() => navGroups.map(group => ({
    ...group,
    items: group.items.filter(({ adminOnly, perm }) => {
      if (adminOnly && !isAdmin) return false
      if (perm && !can(perm)) return false
      return true
    }),
  })).filter(group => group.items.length > 0), [isAdmin, can])

  const activeGroupKey = useMemo(() => {
    for (const group of visibleGroups) {
      if (group.items.some(item => location.pathname === item.to || location.pathname.startsWith(`${item.to}/`))) {
        return group.key
      }
    }
    return visibleGroups[0]?.key || 'frontdesk'
  }, [visibleGroups, location.pathname])

  const [openGroups, setOpenGroups] = useState(() => new Set(['frontdesk', 'guests', 'business']))

  useEffect(() => {
    setOpenGroups(prev => new Set([...prev, activeGroupKey]))
  }, [activeGroupKey])

  useEffect(() => {
    const media = window.matchMedia(DESKTOP_NAV_MEDIA)
    const handleChange = (event) => {
      setIsDesktop(event.matches)
      // A docked desktop sidebar does not need separate drawer state.
      if (event.matches) setSidebarOpen(false)
    }

    handleChange(media)
    if (media.addEventListener) media.addEventListener('change', handleChange)
    else media.addListener(handleChange) // Safari 13 fallback

    return () => {
      if (media.removeEventListener) media.removeEventListener('change', handleChange)
      else media.removeListener(handleChange)
    }
  }, [])

  useEffect(() => {
    if (!isDesktop) setSidebarOpen(false)
  }, [location.pathname, isDesktop])

  const logoSrc = settings.logo_path?.startsWith('/uploads')
    ? settings.logo_path
    : '/logo.jpg'

  const showSidebar = isDesktop || sidebarOpen

  const toggleGroup = (key) => {
    setOpenGroups(prev => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  return (
    <div className="app-shell-h flex h-[100dvh] overflow-hidden premium-app-bg min-w-0">
      {sidebarOpen && !isDesktop && (
        <div
          className="fixed inset-0 bg-slate-950/60 backdrop-blur-md z-40 animate-fade-in"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      <aside className={`
        ${showSidebar ? 'translate-x-0' : '-translate-x-full'}
        ${isDesktop ? 'relative w-64 2xl:w-72' : 'fixed inset-y-0 left-0 w-[min(18rem,calc(100vw-1rem))] z-50'}
        flex-shrink-0 bg-navy text-white flex flex-col transition-transform duration-300 shadow-2xl sidebar-premium
      `}>
        <div className="p-4 border-b border-white/10 min-h-[84px]">
          <div className="flex items-center gap-3">
            <div className="relative">
              <img
                src={logoSrc}
                alt="Logo"
                className="w-12 h-12 rounded-2xl object-cover ring-2 ring-gold/80 flex-shrink-0 shadow-gold"
                onError={e => { e.target.src = '/logo.jpg' }}
              />
              <span className="absolute -right-1 -bottom-1 w-4 h-4 rounded-full bg-emerald-400 border-2 border-navy animate-pulse" />
            </div>
            <div className="overflow-hidden flex-1">
              <h1 className="font-display font-bold text-gold text-base leading-tight line-clamp-1">
                {settings.hotel_name}
              </h1>
              <p className="text-[10px] text-white/55 leading-tight mt-1 line-clamp-2 uppercase tracking-wider">
                Premium Lodge Operations
              </p>
            </div>
            {!isDesktop && (
              <button onClick={() => setSidebarOpen(false)} className="text-white/50 hover:text-white rounded-lg p-2 hover:bg-white/10" aria-label="Close navigation">
                <X size={20} />
              </button>
            )}
          </div>
        </div>

        <nav className="flex-1 py-4 px-3 overflow-y-auto space-y-3">
          {visibleGroups.map(({ key, label, icon: GroupIcon, items }) => {
            const open = openGroups.has(key)
            const groupActive = key === activeGroupKey
            return (
              <section key={key} className="nav-section">
                <button
                  type="button"
                  onClick={() => toggleGroup(key)}
                  className={`w-full flex items-center justify-between px-3 py-2 rounded-xl transition-all duration-200 ${
                    groupActive ? 'bg-white/10 text-gold' : 'text-white/55 hover:text-white hover:bg-white/5'
                  }`}
                >
                  <span className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-[0.16em]">
                    <GroupIcon size={14} /> {label}
                  </span>
                  {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                </button>
                {open && (
                  <div className="mt-1 space-y-1 animate-menu-drop">
                    {items.map(({ to, icon: Icon, label: itemLabel }) => (
                      <NavLink
                        key={to}
                        to={to}
                        className={({ isActive }) =>
                          `flex items-center gap-3 px-3 py-2.5 rounded-xl transition-all duration-200 text-sm font-medium group/nav ${
                            isActive
                              ? 'bg-gold text-white shadow-lg shadow-gold/20 translate-x-1'
                              : 'text-white/72 hover:bg-white/10 hover:text-white hover:translate-x-1'
                          }`
                        }
                      >
                        <Icon size={17} className="flex-shrink-0 transition-transform duration-200 group-hover/nav:scale-110" />
                        <span>{itemLabel}</span>
                      </NavLink>
                    ))}
                  </div>
                )}
              </section>
            )
          })}
        </nav>

        <div className="p-4 border-t border-white/10">
          <div className="rounded-2xl bg-white/7 border border-white/10 p-3 backdrop-blur-sm">
            <div className="flex items-center gap-2">
              <div className="w-9 h-9 rounded-xl bg-gold/25 flex items-center justify-center flex-shrink-0 ring-1 ring-gold/40">
                <span className="text-gold font-bold text-sm">
                  {user?.full_name?.[0] || 'A'}
                </span>
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-white text-xs font-semibold truncate">{user?.full_name}</p>
                <p className="text-white/50 text-[10px] flex items-center gap-1 uppercase tracking-wider">
                  {user?.role === 'admin' && <Shield size={10} className="text-gold" />}
                  {user?.role}
                </p>
              </div>
              <button onClick={logout} className="text-white/50 hover:text-red-300 hover:bg-red-500/10 transition-colors rounded-lg p-2" title="Logout">
                <LogOut size={16} />
              </button>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        <header className="app-header bg-white/80 backdrop-blur-xl border-b border-white/70 px-3 sm:px-4 py-3 flex items-center gap-3 sm:gap-4 shadow-sm sticky top-0 z-30 min-w-0">
          {!isDesktop && (
            <button
              type="button"
              onClick={() => setSidebarOpen(open => !open)}
              className="text-navy/60 hover:text-navy transition-colors flex-shrink-0 rounded-xl p-2 hover:bg-navy/5"
              aria-label={sidebarOpen ? 'Close navigation' : 'Open navigation'}
              aria-expanded={sidebarOpen}
            >
              {sidebarOpen ? <X size={20} /> : <Menu size={20} />}
            </button>
          )}
          <div className="hidden md:block min-w-0">
            <p className="text-[11px] uppercase tracking-[0.18em] text-slate-400 font-bold">Udumula’s Grand · Kottapakonda</p>
            <p className="text-sm font-semibold text-navy truncate">Temple-stay lodge command center</p>
          </div>
          <div className="flex-1" />
          <ISTClock variant="light" showDate={false} className="hidden sm:block" />
          <span className="text-xs text-gray-400 font-body sm:hidden">
            {new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })}
          </span>
        </header>

        <main className="app-main flex-1 overflow-y-auto overflow-x-hidden p-3 sm:p-4 md:p-5 xl:p-6 min-w-0">
          <div key={location.pathname} className="page-enter min-w-0 max-w-full">
            <Outlet />
          </div>
        </main>
      </div>

      {isAdmin && String(settings.agent_enabled ?? 'true').toLowerCase() !== 'false' && <AgentBadge />}
    </div>
  )
}
