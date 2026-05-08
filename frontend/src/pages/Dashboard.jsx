import React, { useState, useEffect } from 'react'
import { reportsAPI } from '../services/api'
import { useSettings } from '../context/SettingsContext'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, LineChart, Line } from 'recharts'
import { BedDouble, Users, DoorOpen, AlertCircle, DollarSign, TrendingUp, Clock, Zap, Ban, Wrench } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'react-toastify'

const COLORS = ['#2E7D32', '#C62828', '#1565C0', '#E65100']

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const { settings } = useSettings()
  const navigate = useNavigate()

  const fetchDashboard = async () => {
    try {
      const res = await reportsAPI.dashboard()
      setData(res.data)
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
    window.addEventListener('focus', onFocus)
    return () => {
      clearInterval(interval)
      window.removeEventListener('focus', onFocus)
    }
  }, [])

  if (loading) return (
    <div className="flex items-center justify-center h-64">
      <div className="w-12 h-12 border-4 border-navy border-t-gold rounded-full animate-spin" />
    </div>
  )

  const kpis = data?.kpis || {}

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
    <div className="space-y-6">
      {/* Header — single greeting line, no duplicate "New Check-in" button
          (the icon below in Quick Actions does the same thing). */}
      <div>
        <h1 className="text-xl sm:text-2xl font-display font-bold text-navy">{settings.hotel_name}</h1>
        <p className="text-gray-500 text-sm mt-0.5">Operations Dashboard</p>
      </div>

      {/* R4: Quick Actions moved to TOP — these are the things reception does
          most often, so they get the prime real estate. */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
        {[
          { label: 'New Check-in', icon: '✅', to: '/checkins' },
          { label: 'Search Customer', icon: '🔍', to: '/customers' },
          { label: 'Room Availability', icon: '🏨', to: '/rooms?filter=available' },
          { label: 'Outstanding Dues', icon: '⚠️', to: '/checkins?status=overdue' },
        ].map((a, i) => (
          <button key={i} onClick={() => navigate(a.to)}
            className="card hover:shadow-md cursor-pointer transition-all text-center py-5 border-2 border-transparent hover:border-gold/30">
            <div className="text-3xl mb-1.5">{a.icon}</div>
            <p className="text-sm font-medium text-navy">{a.label}</p>
          </button>
        ))}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 xs:grid-cols-2 md:grid-cols-4 gap-3 sm:gap-4">
        {kpiCards.map((k, i) => (
          <div key={i}
            className={`kpi-card ${k.onClick ? 'cursor-pointer hover:ring-2 hover:ring-navy/20' : ''} ${k.alert ? 'ring-2 ring-red-300' : ''}`}
            onClick={k.onClick}>
            <div className="flex items-center justify-between mb-3">
              <div className={`w-10 h-10 rounded-lg ${k.bg} flex items-center justify-center`}>
                <k.icon size={20} className={k.color} />
              </div>
              {k.alert && <span className="w-2 h-2 bg-red-500 rounded-full animate-pulse" />}
            </div>
            <p className="text-2xl font-display font-bold text-navy">{k.value ?? '—'}</p>
            <p className="text-xs text-gray-500 mt-1">{k.label}</p>
          </div>
        ))}
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-6">
        {/* Room breakdown */}
        <div className="card">
          <h3 className="font-display font-semibold text-navy mb-4">Room Availability</h3>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={(data?.room_breakdown || []).map(r => ({
              name: roomTypeLabels[r.room_type] || r.room_type,
              Available: r.available, Occupied: r.occupied,
              Blocked: r.blocked, Maintenance: r.maintenance
            }))}>
              <XAxis dataKey="name" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Bar dataKey="Available" fill="#2E7D32" radius={[4,4,0,0]} />
              <Bar dataKey="Occupied" fill="#C62828" radius={[4,4,0,0]} />
              <Bar dataKey="Blocked" fill="#757575" radius={[4,4,0,0]} />
              <Bar dataKey="Maintenance" fill="#FF8F00" radius={[4,4,0,0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* Occupancy pie */}
        <div className="card">
          <h3 className="font-display font-semibold text-navy mb-4">Occupancy Split</h3>
          {kpis.total_rooms > 0 ? (
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie data={[
                  { name: 'Available', value: kpis.available_rooms },
                  { name: 'Occupied', value: kpis.occupied_rooms },
                  { name: 'Blocked', value: kpis.blocked_rooms },
                  { name: 'Maintenance', value: kpis.maintenance_rooms }
                ].filter(d => d.value > 0)}
                  cx="50%" cy="50%" outerRadius={80} dataKey="value" label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}>
                  {COLORS.map((color, i) => <Cell key={i} fill={color} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : <p className="text-gray-400 text-center mt-16 text-sm">No data</p>}
        </div>

        {/* Daily check-ins trend */}
        <div className="card">
          <h3 className="font-display font-semibold text-navy mb-4">30-Day Check-in Trend</h3>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={data?.daily_checkins || []}>
              <XAxis dataKey="day" tick={{ fontSize: 10 }} interval={6} />
              <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
              <Tooltip />
              <Line type="monotone" dataKey="count" stroke="#C9A84C" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Activity feed */}
      <div className="card">
        <h3 className="font-display font-semibold text-navy mb-4">Today's Activity</h3>
        {(data?.activity || []).length === 0 ? (
          <p className="text-gray-400 text-sm text-center py-8">No activity today yet.</p>
        ) : (
          <div className="space-y-2">
            {(data?.activity || []).map((item, i) => (
              <div key={i} className={`flex items-center gap-3 p-3 rounded-lg text-sm ${
                item.type === 'checkin' ? 'bg-green-50' : 'bg-red-50'
              }`}>
                <span className="text-lg">{item.icon}</span>
                <span className="flex-1 text-gray-700">{item.message}</span>
                <span className="text-xs text-gray-400 flex-shrink-0">
                  {/* R4: relative time first ("2h ago"), absolute time as tooltip */}
                  <span title={new Date(item.time).toLocaleString('en-IN')}>
                    {relativeTime(item.time)}
                  </span>
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
