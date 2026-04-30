import React, { useState, useEffect } from 'react'
import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import { useSettings } from '../../context/SettingsContext'
import {
  LayoutDashboard, BedDouble, Users, LogIn, Bell, BarChart2,
  Upload, Settings, Menu, X, LogOut, ChevronRight, Shield,
  Calendar, Building2
} from 'lucide-react'

const navItems = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/rooms', icon: BedDouble, label: 'Rooms' },
  { to: '/customers', icon: Users, label: 'Customers' },
  { to: '/checkins', icon: LogIn, label: 'Check-ins' },
  { to: '/bookings', icon: Calendar, label: 'Bookings' },
  { to: '/agencies', icon: Building2, label: 'Partners', adminOnly: true },
  { to: '/alerts', icon: Bell, label: 'Alerts' },
  { to: '/reports', icon: BarChart2, label: 'Reports' },
  { to: '/import', icon: Upload, label: 'Import' },
  { to: '/users', icon: Shield, label: 'Staff', adminOnly: true },
  { to: '/settings', icon: Settings, label: 'Settings', adminOnly: true },
]

export default function Layout() {
  const { user, logout, isAdmin } = useAuth()
  const { settings } = useSettings()
  const [sidebarOpen, setSidebarOpen] = useState(window.innerWidth >= 1024)
  const [isMobile, setIsMobile] = useState(window.innerWidth < 1024)
  const navigate = useNavigate()

  // Handle responsive behavior
  useEffect(() => {
    const handleResize = () => {
      const mobile = window.innerWidth < 1024
      setIsMobile(mobile)
      if (!mobile) setSidebarOpen(true) // Always show full sidebar on desktop
      else setSidebarOpen(false) // Hide on mobile by default
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  // Close sidebar on navigation (mobile)
  const handleNavClick = () => {
    if (isMobile) setSidebarOpen(false)
  }

  const logoSrc = settings.logo_path?.startsWith('/uploads')
    ? settings.logo_path
    : '/logo.jpg'

  return (
    <div className="flex h-screen overflow-hidden bg-[#FDF8EE]">
      {/* Backdrop for mobile */}
      {isMobile && sidebarOpen && (
        <div 
          className="fixed inset-0 bg-black/60 backdrop-blur-md z-40 transition-opacity duration-300"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside className={`
        ${isMobile ? 'fixed inset-y-0 left-0 z-50' : 'relative'}
        ${isMobile && !sidebarOpen ? '-translate-x-full' : 'translate-x-0'}
        ${sidebarOpen ? 'w-64' : 'w-20'}
        flex-shrink-0 bg-navy text-white flex flex-col transition-all duration-300 ease-in-out shadow-2xl
      `}>
        {/* Logo area */}
        <div className="p-4 border-b border-white/10 flex items-center justify-between gap-3 min-h-[72px] overflow-hidden">
          <div className="flex items-center gap-3">
            <img
              src={logoSrc}
              alt="Logo"
              className="w-10 h-10 rounded-full object-cover ring-2 ring-gold flex-shrink-0"
              onError={e => { e.target.src = '/logo.jpg' }}
            />
            {sidebarOpen && (
              <div className="animate-in fade-in slide-in-from-left-2 duration-300">
                <h1 className="font-display font-bold text-gold text-sm leading-tight whitespace-nowrap">
                  {settings.hotel_name}
                </h1>
                <p className="text-[10px] text-white/50 leading-tight mt-0.5 line-clamp-1">
                  {settings.hotel_tagline}
                </p>
              </div>
            )}
          </div>
          {isMobile && (
            <button onClick={() => setSidebarOpen(false)} className="text-white/50 hover:text-white">
              <X size={20} />
            </button>
          )}
        </div>

        {/* Nav */}
        <nav className="flex-1 py-6 overflow-y-auto custom-scrollbar">
          {navItems.map(({ to, icon: Icon, label, adminOnly }) => {
            if (adminOnly && !isAdmin) return null
            return (
              <NavLink
                key={to} to={to}
                onClick={handleNavClick}
                className={({ isActive }) =>
                  `flex items-center gap-4 px-4 py-3.5 mx-3 rounded-xl transition-all duration-200 group mb-1 ${
                    isActive
                      ? 'bg-gold text-white shadow-lg shadow-gold/20'
                      : 'text-white/60 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon size={20} className={`flex-shrink-0 transition-transform duration-200 ${sidebarOpen ? '' : 'mx-auto group-hover:scale-110'}`} />
                {sidebarOpen && <span className="font-medium text-sm truncate">{label}</span>}
              </NavLink>
            )
          })}
        </nav>

        {/* User info */}
        <div className="p-4 border-t border-white/10 bg-navy-dark/30">
          {sidebarOpen ? (
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gold/20 border border-gold/30 flex items-center justify-center flex-shrink-0">
                <span className="text-gold font-bold text-base">
                  {user?.full_name?.[0] || 'A'}
                </span>
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-white text-xs font-bold truncate">{user?.full_name}</p>
                <p className="text-white/40 text-[10px] flex items-center gap-1 uppercase tracking-wider font-bold">
                  {user?.role === 'admin' && <Shield size={10} className="text-gold" />}
                  {user?.role}
                </p>
              </div>
              <button onClick={logout} className="text-white/30 hover:text-red-400 transition-colors" title="Logout">
                <LogOut size={18} />
              </button>
            </div>
          ) : (
            <button onClick={logout} className="w-full flex justify-center text-white/30 hover:text-red-400 py-2" title="Logout">
              <LogOut size={22} />
            </button>
          )}
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top bar */}
        <header className="bg-white border-b border-gray-100 px-6 py-3 flex items-center gap-4 shadow-sm z-30 h-[72px]">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="text-navy/40 hover:text-navy transition-colors p-2 hover:bg-gray-50 rounded-xl"
          >
            {sidebarOpen ? <Menu size={24} className="rotate-90 transition-transform" /> : <Menu size={24} />}
          </button>
          <div className="flex-1" />
          <div className="hidden md:flex flex-col items-end">
            <span className="text-[10px] text-gray-400 font-bold uppercase tracking-widest">Today's Date</span>
            <span className="text-xs text-navy font-semibold">
              {new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
            </span>
          </div>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
