import React, { useState } from 'react'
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
  const [sidebarOpen, setSidebarOpen] = useState(false) // Default closed for mobile
  const navigate = useNavigate()

  // Close sidebar on navigation (mobile)
  const handleNavClick = () => {
    if (window.innerWidth < 1024) setSidebarOpen(false)
  }

  const logoSrc = settings.logo_path?.startsWith('/uploads')
    ? settings.logo_path
    : '/logo.jpg'

  return (
    <div className="flex h-screen overflow-hidden bg-[#FDF8EE]">
      {/* Backdrop for mobile */}
      {sidebarOpen && (
        <div 
          className="fixed inset-0 bg-black/50 backdrop-blur-sm z-40 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside className={`
        fixed inset-y-0 left-0 z-50 transform ${sidebarOpen ? 'translate-x-0' : '-translate-x-full'}
        lg:relative lg:translate-x-0 transition-all duration-300 ease-in-out
        ${sidebarOpen ? 'w-64' : 'w-16'} flex-shrink-0 bg-navy text-white flex flex-col shadow-xl
      `}>
        {/* Logo area */}
        <div className="p-4 border-b border-white/10 flex items-center justify-between gap-3 min-h-[72px]">
          <div className="flex items-center gap-3">
            <img
              src={logoSrc}
              alt="Logo"
              className="w-10 h-10 rounded-full object-cover ring-2 ring-gold flex-shrink-0"
              onError={e => { e.target.src = '/logo.jpg' }}
            />
            {(sidebarOpen || window.innerWidth >= 1024) && (
              <div className="overflow-hidden">
                <h1 className="font-display font-bold text-gold text-sm leading-tight line-clamp-1">
                  {settings.hotel_name}
                </h1>
                <p className="text-[10px] text-white/50 leading-tight mt-0.5 line-clamp-2">
                  {settings.hotel_tagline}
                </p>
              </div>
            )}
          </div>
          <button 
            onClick={() => setSidebarOpen(false)}
            className="lg:hidden text-white/50 hover:text-white"
          >
            <X size={20} />
          </button>
        </div>

        {/* Nav */}
        <nav className="flex-1 py-4 overflow-y-auto">
          {navItems.map(({ to, icon: Icon, label, adminOnly }) => {
            if (adminOnly && !isAdmin) return null
            return (
              <NavLink
                key={to} to={to}
                onClick={handleNavClick}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-4 py-3 mx-2 rounded-lg transition-all duration-200 text-sm font-medium mb-1 ${
                    isActive
                      ? 'bg-gold text-white shadow-md'
                      : 'text-white/70 hover:bg-white/10 hover:text-white'
                  }`
                }
              >
                <Icon size={18} className="flex-shrink-0" />
                {(sidebarOpen || window.innerWidth >= 1024) && <span>{label}</span>}
              </NavLink>
            )
          })}
        </nav>

        {/* User info */}
        <div className="p-4 border-t border-white/10">
          {(sidebarOpen || window.innerWidth >= 1024) ? (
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
          ) : (
            <button onClick={logout} className="w-full flex justify-center text-white/50 hover:text-red-400" title="Logout">
              <LogOut size={18} />
            </button>
          )}
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top bar */}
        <header className="bg-white border-b border-gray-200 px-4 py-3 flex items-center gap-4 shadow-sm h-[72px]">
          <button
            onClick={() => setSidebarOpen(!sidebarOpen)}
            className="text-navy/60 hover:text-navy transition-colors p-1"
          >
            {sidebarOpen ? <X size={22} /> : <Menu size={22} />}
          </button>
          <div className="flex-1" />
          <span className="hidden sm:block text-xs text-gray-400 font-body">
            {new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
          </span>
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
