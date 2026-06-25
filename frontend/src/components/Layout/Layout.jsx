import React, { useState, useEffect } from 'react'
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import AgentBadge from '../Agent/AgentBadge'
import {
  LayoutDashboard, BedDouble, Users, LogIn, Bell, BarChart2,
  Upload, Settings, Menu, X, LogOut, ChevronRight, Shield,
  Calendar, Building2
} from 'lucide-react'

const navItems = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/rooms', icon: BedDouble, label: 'Rooms', perm: 'rooms.read' },
  { to: '/customers', icon: Users, label: 'Customers', perm: 'customers.read' },
  { to: '/checkins', icon: LogIn, label: 'Check-ins', perm: 'checkins.read' },
  { to: '/bookings', icon: Calendar, label: 'Bookings', perm: 'bookings.read' },
  { to: '/agencies', icon: Building2, label: 'Partners', adminOnly: true },
  { to: '/alerts', icon: Bell, label: 'Alerts', perm: 'alerts.read' },
  { to: '/reports', icon: BarChart2, label: 'Reports', perm: 'reports.view' },
  { to: '/import', icon: Upload, label: 'Import', adminOnly: true },
  { to: '/users', icon: Shield, label: 'Staff', adminOnly: true },
  { to: '/settings', icon: Settings, label: 'Settings', adminOnly: true },
]

export default function Layout() {
  const { user, logout, isAdmin, can } = useAuth()
  const { settings } = useSettings()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [isDesktop, setIsDesktop] = useState(window.innerWidth >= 1024)
  const navigate = useNavigate()
  const location = useLocation()

  // Track viewport size
  useEffect(() => {
    const handleResize = () => {
      const desktop = window.innerWidth >= 1024
      setIsDesktop(desktop)
      if (!desktop) setSidebarOpen(false)
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  // Close mobile sidebar on navigation
  useEffect(() => {
    if (!isDesktop) setSidebarOpen(false)
  }, [location.pathname, isDesktop])

  const logoSrc = settings.logo_path?.startsWith('/uploads')
    ? settings.logo_path
    : '/logo.jpg'

  const showSidebar = isDesktop || sidebarOpen

  return (
    <div className="flex h-screen overflow-hidden bg-[#FDF8EE]">
      {/* Mobile overlay */}
      {sidebarOpen && !isDesktop && (
        <div
          className="fixed inset-0 bg-black/50 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside className={`
        ${showSidebar ? 'translate-x-0' : '-translate-x-full'}
        ${isDesktop ? 'relative w-64' : 'fixed inset-y-0 left-0 w-64 z-50'}
        flex-shrink-0 bg-navy text-white flex flex-col transition-transform duration-300 shadow-xl
      `}>
        {/* Logo area */}
        <div className="p-4 border-b border-white/10 flex items-center gap-3 min-h-[72px]">
          <img
            src={logoSrc}
            alt="Logo"
            className="w-10 h-10 rounded-full object-cover ring-2 ring-gold flex-shrink-0"
            onError={e => { e.target.src = '/logo.jpg' }}
          />
          <div className="overflow-hidden flex-1">
            <h1 className="font-display font-bold text-gold text-sm leading-tight line-clamp-1">
              {settings.hotel_name}
            </h1>
            <p className="text-[10px] text-white/50 leading-tight mt-0.5 line-clamp-2">
              {settings.hotel_tagline}
            </p>
          </div>
          {/* Close button on mobile */}
          {!isDesktop && (
            <button onClick={() => setSidebarOpen(false)} className="text-white/50 hover:text-white lg:hidden">
              <X size={20} />
            </button>
          )}
        </div>

        {/* Nav */}
        <nav className="flex-1 py-4 overflow-y-auto">
          {navItems.map(({ to, icon: Icon, label, adminOnly, perm }) => {
            if (adminOnly && !isAdmin) return null
            if (perm && !can(perm)) return null
            return (
              <NavLink
                key={to} to={to}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-4 py-3 mx-2 rounded-lg transition-all duration-200 text-sm font-medium mb-1 ${
                    isActive
                      ? 'bg-gold text-white shadow-md'
                      : 'text-white/70 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon size={18} className="flex-shrink-0" />
                <span>{label}</span>
              </NavLink>
            )
          })}
        </nav>

        {/* User info */}
        <div className="p-4 border-t border-white/10">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-full bg-gold/30 flex items-center justify-center flex-shrink-0">
              <span className="text-gold font-bold text-sm">
                {user?.full_name?.[0] || 'A'}
              </span>
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-white text-xs font-semibold truncate">{user?.full_name}</p>
              <p className="text-white/50 text-[10px] flex items-center gap-1">
                {user?.role === 'admin' && <Shield size={10} className="text-gold" />}
                {user?.role}
              </p>
            </div>
            <button onClick={logout} className="text-white/50 hover:text-red-400 transition-colors" title="Logout">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        {/* Top bar */}
        <header className="bg-white border-b border-gray-200 px-3 sm:px-4 py-3 flex items-center gap-3 sm:gap-4 shadow-sm">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="text-navy/60 hover:text-navy transition-colors flex-shrink-0"
          >
            {sidebarOpen && isDesktop ? <X size={20} /> : <Menu size={20} />}
          </button>
          <div className="flex-1" />
          <span className="text-xs text-gray-400 font-body hidden sm:block">
            {new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
          </span>
          <span className="text-xs text-gray-400 font-body sm:hidden">
            {new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}
          </span>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-y-auto p-3 sm:p-4 lg:p-6">
          <Outlet />
        </main>
      </div>

      {/* Floating AI agent — admin-only operational console */}
      {isAdmin && String(settings.agent_enabled ?? 'true').toLowerCase() !== 'false' && <AgentBadge />}
    </div>
  )
}
