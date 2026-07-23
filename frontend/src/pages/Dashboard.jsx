import React, { useState, useEffect, useMemo } from 'react'
import { api, reportsAPI, bookingsAPI } from '../services/api'
import { useSettings } from '../context/SettingsContext'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, LineChart, Line } from 'recharts'
import { BedDouble, Users, DoorOpen, AlertCircle, DollarSign, TrendingUp, Clock, Zap, Ban, Wrench, Search, Calendar, ChevronDown } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'react-toastify'
import GuestSearchInput from '../components/GuestSearchInput'
import ISTClock from '../components/ISTClock'
import { formatDateTime, todayDateStringIST } from '../utils/datetime'

const COLORS = ['#2E7D32', '#C62828', '#1565C0', '#E65100']

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [filterCategory, setFilterCategory] = useState('all')
  const [shiftNotes, setShiftNotes] = useState(() => localStorage.getItem('shiftNotes') || '')
  const [searchTerm, setSearchTerm] = useState('')
  const [revenueExpanded, setRevenueExpanded] = useState(false)
  const [dueCheckouts, setDueCheckouts] = useState([])
  const [advanceBookings, setAdvanceBookings] = useState([])
  const { settings } = useSettings()
  const navigate = useNavigate()

  const handleSaveNotes = () => {
    localStorage.setItem('shiftNotes', shiftNotes)
    toast.success('Notes saved!')
  }

  const fetchDashboard = async () => {
    try {
      const res = await reportsAPI.dashboard()
      setData(res.data)

      // Fetch today's checkouts
      const checkinsRes = await api.get('/checkins?status=active&page_size=100')
      const todayStr = todayDateStringIST()
      const due = (checkinsRes.data || []).filter(c =>
        c.expected_checkout && c.expected_checkout.startsWith(todayStr)
      )
      setDueCheckouts(due)

      // Upcoming/advance bookings for the next 7 days, grouped by date below.
      try {
        const advRes = await bookingsAPI.upcomingArrivals(7)
        setAdvanceBookings(advRes.data || [])
      } catch {
        setAdvanceBookings([])
      }
    } catch {
      toast.error('Failed to load dashboard')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    fetchDashboard()
    const interval = setInterval(fetchDashboard, 120000) // refresh every 2 min
    // R8a: refetch when the user comes back to this tab — covers the
    // "checked in from Rooms, now looking at Dashboard" case so counts
    // don't look stale until the next 2-minute tick.
    const onFocus = () => fetchDashboard()
    // The AI agent emits `lms:agent:data_changed` after any write tool
    // succeeds — refresh so the dashboard reflects agent-driven mutations
    // (check-ins, room state changes, bookings, etc.) immediately instead of
    // waiting for the 2-minute tick.
    const onDataChange = () => fetchDashboard()
    window.addEventListener('focus', onFocus)
    window.addEventListener('lms:data_changed', onDataChange)
    window.addEventListener('lms:agent:data_changed', onDataChange)
    return () => {
      clearInterval(interval)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('lms:data_changed', onDataChange)
      window.removeEventListener('lms:agent:data_changed', onDataChange)
    }
  }, [])

  // Group upcoming bookings by check-in date so the dashboard can show how
  // many advance reservations are landing on each upcoming day. Hook must run
  // on every render (before any early return) to satisfy the Rules of Hooks.
  const advanceByDate = useMemo(() => {
    const map = new Map()
    for (const b of advanceBookings) {
      if (!b?.checkin_date) continue
      const key = b.checkin_date
      const cur = map.get(key) || { date: key, bookings: 0, rooms: 0, guests: 0 }
      cur.bookings += 1
      cur.rooms += b.rooms_count || 1
      cur.guests += (b.adults || 0) + (b.children || 0)
      map.set(key, cur)
    }
    return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date))
  }, [advanceBookings])

  if (loading) return (
    <div className="flex items-center justify-center h-64">
      <div className="w-12 h-12 border-4 border-navy border-t-gold rounded-full animate-spin" />
    </div>
  )

  const kpis = data?.kpis || {}

  const totalAdvanceBookings = advanceBookings.length
  const totalAdvanceRooms = advanceBookings.reduce((s, b) => s + (b.rooms_count || 1), 0)
  const ownerAttentionCount = (kpis.overdue_count || 0) + (kpis.due_checkout_today || 0) + (kpis.maintenance_rooms || 0) + (kpis.blocked_rooms || 0)
  const revenuePerOccupiedRoom = (kpis.occupied_rooms || 0) > 0
    ? Math.round((kpis.today_revenue || 0) / (kpis.occupied_rooms || 1))
    : 0
  const pilgrimRushReady = (kpis.available_rooms || 0) >= Math.max(2, totalAdvanceRooms) && (kpis.maintenance_rooms || 0) === 0

  // R4: cards ordered by ATTENTION PRIORITY, not just by category.
  // "Things you need to act on" first (Overdue, Due Checkout, Available
  // for the next walk-in), then revenue/utilisation, then reference counts.
  const kpiCards = [
    { label: 'Overdue', value: kpis.overdue_count, icon: AlertCircle, color: 'text-red-700', bg: 'bg-red-50', alert: kpis.overdue_count > 0, onClick: () => navigate('/checkins?status=overdue') },
    { label: 'Due Checkout', value: kpis.due_checkout_today, icon: Clock, color: 'text-orange-600', bg: 'bg-orange-50', onClick: () => navigate('/rooms?filter=checkout_due') },
    { label: 'Available', value: kpis.available_rooms, icon: DoorOpen, color: 'text-green-600', bg: 'bg-green-50', onClick: () => navigate('/rooms?filter=available') },
    { label: 'Occupied', value: kpis.occupied_rooms, icon: Users, color: 'text-red-600', bg: 'bg-red-50', onClick: () => navigate('/rooms?filter=occupied') },
    { label: "Today's Revenue", value: `₹${(kpis.today_revenue || 0).toLocaleString('en-IN')}`, icon: DollarSign, color: 'text-gold', bg: 'bg-amber-50' },
    { label: 'Occupancy %', value: `${kpis.occupancy_rate || 0}%`, icon: TrendingUp, color: 'text-indigo-600', bg: 'bg-indigo-50' },
    { label: 'Total Guests', value: kpis.total_customers, icon: Users, color: 'text-purple-600', bg: 'bg-purple-50', onClick: () => navigate('/customers') },
    { label: 'Total Rooms', value: kpis.total_rooms, icon: BedDouble, color: 'text-blue-600', bg: 'bg-blue-50' },
    { label: 'Blocked', value: kpis.blocked_rooms ?? 0, icon: Ban, color: 'text-gray-600', bg: 'bg-gray-100', onClick: () => navigate('/rooms?filter=blocked') },
    { label: 'Maintenance', value: kpis.maintenance_rooms ?? 0, icon: Wrench, color: 'text-amber-700', bg: 'bg-amber-50', onClick: () => navigate('/rooms?filter=maintenance') },
  ]

  // R4: relative-time formatter for the activity feed ("2h ago", "5m ago").
  const relativeTime = (iso) => {
    if (!iso) return ''
    const diff = (Date.now() - new Date(iso).getTime()) / 1000
    if (diff < 60) return 'just now'
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
    return `${Math.floor(diff / 86400)}d ago`
  }

  const roomTypeLabels = {
    deluxe_ac: 'Deluxe AC', ac: 'AC', non_ac: 'Non-AC', house: 'House'
  }

  return (
    <div className="space-y-5 sm:space-y-6 xl:space-y-8 max-w-7xl mx-auto p-0 sm:p-1 xl:p-3 min-h-0 min-w-0">
      {/* Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 bg-navy p-4 sm:p-6 xl:p-8 rounded-3xl shadow-lg gold-sheen animate-fade-up">
        <div>
          <h1 className="text-4xl font-bold text-gold font-display tracking-tight">{settings.hotel_name}</h1>
          <p className="text-white/60 text-sm mt-1 font-medium uppercase tracking-wider">Owner command center · India IST operations</p>
        </div>
        <ISTClock variant="dark" />
      </div>

      {/* Owner pulse: the first things a lodge owner wants to know */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 animate-fade-up">
        <div className="premium-card lux-hover p-5 lg:col-span-2 border-l-4 border-l-gold">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[11px] font-bold text-slate-400 uppercase tracking-[0.16em]">Owner Pulse</p>
              <h2 className="font-display text-2xl font-bold text-navy mt-1">Today’s lodge health</h2>
              <p className="text-sm text-slate-500 mt-1">Quick view for pilgrim rush, family stays, payments, and front-desk action.</p>
            </div>
            <div className={`px-3 py-1 rounded-full text-xs font-bold ${ownerAttentionCount > 0 ? 'bg-amber-100 text-amber-800' : 'bg-emerald-100 text-emerald-700'}`}>
              {ownerAttentionCount > 0 ? `${ownerAttentionCount} action${ownerAttentionCount === 1 ? '' : 's'}` : 'All clear'}
            </div>
          </div>
          <div className="grid grid-cols-1 xs:grid-cols-2 sm:grid-cols-4 gap-3 mt-5">
            <button onClick={() => navigate('/rooms?filter=available')} className="text-left rounded-2xl bg-emerald-50 border border-emerald-100 p-4 lux-hover">
              <p className="text-[10px] uppercase font-bold text-emerald-700 tracking-wider">Ready rooms</p>
              <p className="text-3xl font-display font-bold text-emerald-900">{kpis.available_rooms || 0}</p>
            </button>
            <button onClick={() => navigate('/checkins?status=overdue')} className="text-left rounded-2xl bg-red-50 border border-red-100 p-4 lux-hover">
              <p className="text-[10px] uppercase font-bold text-red-700 tracking-wider">Overdue</p>
              <p className="text-3xl font-display font-bold text-red-900">{kpis.overdue_count || 0}</p>
            </button>
            <button onClick={() => navigate('/rooms?filter=blocked')} className="text-left rounded-2xl bg-slate-50 border border-slate-200 p-4 lux-hover">
              <p className="text-[10px] uppercase font-bold text-slate-500 tracking-wider">Blocked</p>
              <p className="text-3xl font-display font-bold text-slate-900">{kpis.blocked_rooms || 0}</p>
            </button>
            <button onClick={() => navigate('/reports')} className="text-left rounded-2xl bg-amber-50 border border-amber-100 p-4 lux-hover">
              <p className="text-[10px] uppercase font-bold text-amber-700 tracking-wider">₹ / occupied</p>
              <p className="text-2xl font-display font-bold text-amber-900">₹{revenuePerOccupiedRoom.toLocaleString('en-IN')}</p>
            </button>
          </div>
        </div>

        <div className="premium-card lux-hover p-5">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-navy text-white flex items-center justify-center"><Zap size={18} /></div>
            <div>
              <p className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">Pilgrim Rush</p>
              <p className="font-bold text-navy">{pilgrimRushReady ? 'Ready' : 'Needs attention'}</p>
            </div>
          </div>
          <p className="text-sm text-slate-500 mt-4">
            {pilgrimRushReady
              ? 'Enough ready rooms for near-term arrivals and no maintenance backlog.'
              : 'Review blocked/maintenance rooms and advance arrivals before temple rush hours.'}
          </p>
          <button onClick={() => navigate('/rooms')} className="mt-4 text-xs font-bold text-gold hover:text-gold-dark">Open room board →</button>
        </div>

        <div className="premium-card lux-hover p-5">
          <p className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">Owner Actions</p>
          <div className="mt-4 space-y-2">
            <button onClick={() => navigate('/checkins')} className="w-full flex justify-between rounded-xl bg-navy text-white px-4 py-3 text-sm font-semibold hover:bg-navy-light transition">New check-in <span>→</span></button>
            <button onClick={() => navigate('/bookings')} className="w-full flex justify-between rounded-xl bg-white border border-slate-200 px-4 py-3 text-sm font-semibold text-navy hover:border-gold transition">Bookings <span>→</span></button>
            <button onClick={() => navigate('/settings')} className="w-full flex justify-between rounded-xl bg-white border border-slate-200 px-4 py-3 text-sm font-semibold text-navy hover:border-gold transition">Payment QR/settings <span>→</span></button>
          </div>
        </div>
      </div>

      {/* Quick Search with Autocomplete */}
      <div className="premium-card lux-hover p-4 sm:p-6">
        <div className="max-w-2xl mx-auto flex flex-col xs:flex-row gap-3 xs:items-center">
          <GuestSearchInput
            value={searchTerm}
            onChange={setSearchTerm}
            onSelect={(customer) => navigate(`/customers?search=${customer.phone}`)}
            placeholder="Quick search guest by name or phone..."
            className="flex-1"
            inputClassName="!py-4 !text-base"
          />
          <button
            onClick={() => navigate(`/customers?search=${searchTerm}`)}
            className="bg-slate-900 text-white px-6 py-4 rounded-xl text-sm font-medium hover:bg-slate-800 transition-colors shadow-sm whitespace-nowrap"
          >
            Search
          </button>
        </div>
      </div>

      {/* ACTION BUTTONS */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <button 
          onClick={() => navigate('/checkins')}
          className="p-4 sm:p-6 xl:p-8 premium-card lux-hover hover:border-amber-500/50 transition-all flex items-center justify-between group gold-sheen"
        >
          <div className="flex items-center gap-5">
            <div className="w-14 h-14 bg-slate-900 text-white rounded-xl flex items-center justify-center group-hover:bg-amber-600 transition-colors shadow-sm">
              <DoorOpen size={24} />
            </div>
            <div className="text-left">
              <p className="text-xl font-bold text-slate-900">New Check-in</p>
              <p className="text-sm text-slate-500 mt-1">Register a new guest arrival</p>
            </div>
          </div>
          <span className="text-2xl text-slate-400 group-hover:text-amber-600 transition-colors group-hover:translate-x-1 transform transition-transform">➔</span>
        </button>
        
        <button 
          onClick={() => navigate('/rooms?filter=available')}
          className="p-4 sm:p-6 xl:p-8 premium-card lux-hover hover:border-amber-500/50 transition-all flex items-center justify-between group gold-sheen"
        >
          <div className="flex items-center gap-5">
            <div className="w-14 h-14 bg-white border-2 border-slate-900 text-slate-900 rounded-xl flex items-center justify-center group-hover:border-amber-600 group-hover:text-amber-600 transition-colors shadow-sm">
              <BedDouble size={24} />
            </div>
            <div className="text-left">
              <p className="text-xl font-bold text-slate-900">Room Availability</p>
              <p className="text-sm text-slate-500 mt-1">Check vacant rooms & suites</p>
            </div>
          </div>
          <span className="text-2xl text-slate-400 group-hover:text-amber-600 transition-colors group-hover:translate-x-1 transform transition-transform">➔</span>
        </button>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 xs:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-6">
        <div className="bg-white p-4 sm:p-5 xl:p-6 rounded-2xl shadow-sm border border-slate-100 flex flex-col justify-between cursor-pointer hover:shadow-md transition-shadow relative overflow-hidden group" onClick={() => navigate('/rooms?filter=available')}>
          <div className="absolute top-0 left-0 w-1 h-full bg-slate-900 group-hover:bg-amber-500 transition-colors"></div>
          <div className="flex justify-between items-center mb-4">
            <span className="text-sm font-semibold text-slate-500 uppercase tracking-wider">Available Rooms</span>
            <DoorOpen size={20} className="text-slate-400" />
          </div>
          <p className="text-4xl font-bold text-slate-900 font-display">{kpis.available_rooms ?? 0}</p>
        </div>

        <div className="bg-white p-4 sm:p-5 xl:p-6 rounded-2xl shadow-sm border border-slate-100 flex flex-col justify-between cursor-pointer hover:shadow-md transition-shadow relative overflow-hidden group" onClick={() => navigate('/rooms?filter=occupied')}>
          <div className="absolute top-0 left-0 w-1 h-full bg-slate-900 group-hover:bg-amber-500 transition-colors"></div>
          <div className="flex justify-between items-center mb-4">
            <span className="text-sm font-semibold text-slate-500 uppercase tracking-wider">Occupied Rooms</span>
            <Users size={20} className="text-slate-400" />
          </div>
          <p className="text-4xl font-bold text-slate-900 font-display">{kpis.occupied_rooms ?? 0}</p>
        </div>

        <div className="bg-white p-4 sm:p-5 xl:p-6 rounded-2xl shadow-sm border border-slate-100 flex flex-col justify-between cursor-pointer hover:shadow-md transition-shadow relative overflow-hidden group" onClick={() => navigate('/checkins?status=overdue')}>
          <div className="absolute top-0 left-0 w-1 h-full bg-slate-900 group-hover:bg-amber-500 transition-colors"></div>
          <div className="flex justify-between items-center mb-4">
            <span className="text-sm font-semibold text-slate-500 uppercase tracking-wider">Overdue Guests</span>
            <AlertCircle size={20} className="text-slate-400" />
          </div>
          <p className="text-4xl font-bold text-slate-900 font-display">{kpis.overdue_count ?? 0}</p>
        </div>

        <div className="bg-white p-4 sm:p-5 xl:p-6 rounded-2xl shadow-sm border border-slate-100 flex flex-col relative overflow-hidden">
          <div className="absolute top-0 left-0 w-1 h-full bg-amber-500"></div>
          <div className="flex justify-between items-center mb-4">
            <span className="text-sm font-semibold text-slate-500 uppercase tracking-wider">Today's Revenue</span>
            <DollarSign size={20} className="text-slate-400" />
          </div>
          <div className="flex items-end justify-between gap-2">
            <p className="text-3xl font-bold text-slate-900 font-display">₹{(kpis.today_revenue || 0).toLocaleString('en-IN')}</p>
            <button
              onClick={() => setRevenueExpanded(v => !v)}
              className="flex items-center gap-1 text-xs font-semibold text-amber-600 hover:text-amber-700 pb-1"
              title="View payment breakdown"
            >
              Breakdown
              <ChevronDown size={14} className={`transition-transform ${revenueExpanded ? 'rotate-180' : ''}`} />
            </button>
          </div>

          {revenueExpanded && (
            <div className="mt-4 pt-4 border-t border-slate-100 space-y-2 animate-fade-in">
              {(() => {
                const rb = data?.revenue_breakdown || {}
                const rows = [
                  { key: 'cash', label: 'Cash', color: 'bg-emerald-500' },
                  { key: 'upi', label: 'UPI', color: 'bg-violet-500' },
                  { key: 'phonepe', label: 'PhonePe', color: 'bg-emerald-500' },
                  { key: 'gpay', label: 'GPay', color: 'bg-green-500' },
                  { key: 'paytm', label: 'Paytm', color: 'bg-sky-500' },
                  { key: 'card', label: 'Card', color: 'bg-blue-500' },
                  { key: 'bank_transfer', label: 'Bank Transfer', color: 'bg-cyan-600' },
                  { key: 'online', label: 'Online', color: 'bg-indigo-500' },
                  { key: 'other', label: 'Other', color: 'bg-slate-400' },
                ]
                const visible = rows.filter(r => (rb[r.key] || 0) > 0)
                if (visible.length === 0) {
                  return <p className="text-xs text-slate-400">No payments recorded today yet.</p>
                }
                return visible.map(r => (
                  <div key={r.key} className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2 text-slate-600">
                      <span className={`w-2.5 h-2.5 rounded-full ${r.color}`}></span>
                      {r.label}
                    </span>
                    <span className="font-semibold text-slate-800">
                      ₹{(rb[r.key] || 0).toLocaleString('en-IN')}
                    </span>
                  </div>
                ))
              })()}
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Room Breakdown with Progress Bars */}
        <div className="bg-white p-4 sm:p-6 xl:p-8 rounded-2xl shadow-sm border border-slate-100">
          <div className="flex justify-between items-center mb-6">
            <h3 className="font-bold text-slate-900 text-xl font-display">Room Breakdown</h3>
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">By Category</span>
          </div>
          <div className="space-y-6">
            {[...(data?.room_breakdown || [])]
              .sort((a, b) => b.available - a.available)
              .map((cat, i) => {
                const total = cat.total || 1;
                const vacantPercent = (cat.available / total) * 100;
                return (
                  <div key={i} className="cursor-pointer group" onClick={() => navigate(`/rooms?type=${cat.room_type}`)}>
                    <div className="flex justify-between items-center mb-2">
                      <div>
                        <p className="font-semibold text-slate-900 group-hover:text-amber-600 transition-colors">{roomTypeLabels[cat.room_type] || cat.room_type}</p>
                        <p className="text-xs text-slate-500">Total: {cat.total}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-sm font-bold text-slate-900">{cat.available} Vacant</p>
                        <p className="text-xs text-slate-500">{cat.occupied} Occupied · {cat.blocked || 0} Blocked · {cat.maintenance || 0} Maint.</p>
                      </div>
                    </div>
                    <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                      <div 
                        className="h-full bg-slate-900 group-hover:bg-amber-500 transition-all duration-500" 
                        style={{ width: `${vacantPercent}%` }}
                      ></div>
                    </div>
                  </div>
                )
              })}
          </div>
        </div>

        {/* Today's Check-outs */}
        <div className="bg-white p-4 sm:p-6 xl:p-8 rounded-2xl shadow-sm border border-slate-100">
          <div className="flex justify-between items-center mb-6">
            <h3 className="font-bold text-slate-900 text-xl font-display">Today's Departures</h3>
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">{dueCheckouts.length} Scheduled</span>
          </div>
          {dueCheckouts.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-10 text-center">
              <p className="text-slate-400 text-sm font-medium">No departures scheduled for today.</p>
            </div>
          ) : (
            <div className="space-y-4 max-h-[300px] overflow-y-auto pr-2 custom-scrollbar">
              {dueCheckouts.map((ch, i) => (
                <div key={i} className="flex justify-between items-center p-4 border border-slate-100 rounded-xl hover:border-slate-200 transition-colors">
                  <div className="flex items-center gap-4">
                    <div className="w-12 h-12 bg-slate-100 text-slate-900 rounded-lg flex items-center justify-center font-bold text-lg border border-slate-200">
                      {ch.room_number}
                    </div>
                    <div>
                      <p className="font-bold text-slate-900">{ch.customer?.first_name} {ch.customer?.last_name}</p>
                      <p className="text-xs text-slate-500 font-medium">{ch.customer?.phone}</p>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-semibold text-amber-600 bg-amber-50 px-3 py-1 rounded-full">
                      {formatDateTime(ch.expected_checkout).replace(/^[^ ]+ /, '')}
                    </p>
                    <button 
                      onClick={() => navigate(`/rooms?room=${ch.room_id}`)}
                      className="text-xs text-slate-500 hover:text-slate-900 font-medium mt-1 underline"
                    >
                      View Suite
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Advance Bookings — Date-wise */}
      <div className="bg-white p-4 sm:p-6 xl:p-8 rounded-2xl shadow-sm border border-slate-100">
        <div className="flex justify-between items-center mb-6">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-slate-900 text-white rounded-lg flex items-center justify-center">
              <Calendar size={18} />
            </div>
            <div>
              <h3 className="font-bold text-slate-900 text-xl font-display">Advance Bookings</h3>
              <p className="text-xs text-slate-500 font-medium">Next 7 days · confirmed & pending reservations</p>
            </div>
          </div>
          <div className="text-right">
            <p className="text-2xl font-bold text-slate-900 font-display leading-none">{totalAdvanceBookings}</p>
            <p className="text-[11px] text-slate-500 font-semibold uppercase tracking-wider mt-1">
              {totalAdvanceRooms} room{totalAdvanceRooms === 1 ? '' : 's'}
            </p>
          </div>
        </div>

        {advanceByDate.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-10 text-center">
            <p className="text-slate-400 text-sm font-medium">No advance bookings in the next 7 days.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 xs:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-7 gap-3">
            {advanceByDate.map((d) => {
              // Parse "YYYY-MM-DD" as a local date so we don't shift by a day
              // when the browser is east/west of UTC.
              const [yyyy, mm, dd] = d.date.split('-').map(Number)
              const dt = new Date(yyyy, mm - 1, dd)
              const todayStr = todayDateStringIST()
              const isToday = d.date === todayStr
              return (
                <button
                  key={d.date}
                  onClick={() => navigate(`/bookings?date=${d.date}`)}
                  className={`text-left p-4 rounded-xl border transition-all hover:shadow-md ${
                    isToday
                      ? 'border-amber-400 bg-amber-50 hover:border-amber-500'
                      : 'border-slate-200 bg-white hover:border-slate-900'
                  }`}
                >
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    {dt.toLocaleDateString('en-IN', { weekday: 'short' })}
                  </p>
                  <p className="text-lg font-bold text-slate-900 font-display leading-tight">
                    {dt.toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })}
                  </p>
                  <div className="mt-3 flex items-baseline gap-1">
                    <span className="text-3xl font-bold text-slate-900 font-display leading-none">{d.bookings}</span>
                    <span className="text-xs text-slate-500 font-medium">booking{d.bookings === 1 ? '' : 's'}</span>
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    {d.rooms} room{d.rooms === 1 ? '' : 's'} · {d.guests} guest{d.guests === 1 ? '' : 's'}
                  </p>
                  {isToday && (
                    <p className="text-[10px] font-bold text-amber-700 mt-2 uppercase tracking-wider">Today</p>
                  )}
                </button>
              )
            })}
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Shift Notes */}
        <div className="bg-white p-4 sm:p-6 xl:p-8 rounded-2xl shadow-sm border border-slate-100">
          <div className="flex justify-between items-center mb-6">
            <h3 className="font-bold text-slate-900 text-xl font-display">Concierge Notes</h3>
            <button 
              onClick={handleSaveNotes}
              className="px-5 py-2 bg-slate-900 text-white text-xs font-semibold rounded-lg hover:bg-slate-800 transition-colors uppercase tracking-wider"
            >
              Save Notes
            </button>
          </div>
          <textarea
            value={shiftNotes}
            onChange={(e) => setShiftNotes(e.target.value)}
            placeholder="Type notes for the next shift... (e.g., Suite 102 requires VIP setup)"
            className="w-full h-40 p-4 border border-slate-200 rounded-xl focus:ring-2 focus:ring-amber-500 focus:border-amber-500 text-sm placeholder-slate-400"
          />
        </div>

        {/* Recent Activity */}
        <div className="bg-white p-4 sm:p-6 xl:p-8 rounded-2xl shadow-sm border border-slate-100">
          <div className="flex justify-between items-center mb-6">
            <h3 className="font-bold text-slate-900 text-xl font-display">Audit Log</h3>
            <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider">Recent Activity</span>
          </div>
          {(data?.activity || []).length === 0 ? (
            <p className="text-slate-400 text-sm text-center py-10 font-medium">No recent logs.</p>
          ) : (
            <div className="space-y-4 max-h-[300px] overflow-y-auto pr-2 custom-scrollbar">
              {(data?.activity || []).map((item, i) => (
                <div key={i} className="flex items-start gap-4 p-4 border border-slate-50 rounded-xl hover:bg-slate-50 transition-colors">
                  <span className="text-xl flex-shrink-0 bg-white w-8 h-8 rounded-full flex items-center justify-center shadow-sm border border-slate-100">{item.icon}</span>
                  <div className="flex-1">
                    <p className="text-sm text-slate-700 font-medium">{item.message}</p>
                    <p className="text-xs text-slate-400 mt-1 font-medium">
                      {relativeTime(item.time)}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
