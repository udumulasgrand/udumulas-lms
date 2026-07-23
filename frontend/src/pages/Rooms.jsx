import React, { useState, useEffect, useCallback } from 'react'
import { roomsAPI } from '../services/api'
import { toast } from 'react-toastify'
import { BedDouble, Wifi, Thermometer, Tv, RefreshCw, Filter } from 'lucide-react'
import CheckinModal from '../components/checkins/CheckinModal'
import RoomDetailModal from '../components/rooms/RoomDetailModal'
import { useLocation, useNavigate } from 'react-router-dom'
import AddRoomModal from '../components/rooms/AddRoomModal'

const STATUS_CONFIG = {
  available: { label: 'Available', color: 'room-available', dot: 'bg-green-500', badge: 'badge-available' },
  occupied: { label: 'Occupied', color: 'room-occupied', dot: 'bg-red-500', badge: 'badge-occupied' },
  checkout_due: { label: 'Checkout Due', color: 'room-checkout_due', dot: 'bg-orange-500', badge: 'badge-checkout_due' },
  maintenance: { label: 'Maintenance', color: 'room-maintenance', dot: 'bg-gray-400', badge: 'badge-maintenance' },
  blocked: { label: 'Blocked', color: 'room-maintenance', dot: 'bg-gray-400', badge: 'badge-maintenance' },
}

const ROOM_TYPE_ICONS = {
  deluxe_ac: '⭐', ac: '❄️', non_ac: '🌀', house: '🏠'
}

export default function Rooms() {
  const location = useLocation()
  const navigate = useNavigate()

  const urlParams = new URLSearchParams(location.search)
  const [rooms, setRooms] = useState([])
  const [allRooms, setAllRooms] = useState([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState(urlParams.get('filter') || 'all')
  const [typeFilter, setTypeFilter] = useState(urlParams.get('type') || 'all')
  const [floorFilter, setFloorFilter] = useState('all')
  const [checkinModal, setCheckinModal] = useState(null)  // room to checkin
  const [detailModal, setDetailModal] = useState(null)    // occupied room
  const [showAddModal, setShowAddModal] = useState(false)

  // Sync state when deep link URL changes
  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const uFilter = params.get('filter')
    const uType = params.get('type')
    if (uFilter && uFilter !== filter) setFilter(uFilter)
    if (uType && uType !== typeFilter) setTypeFilter(uType)
  }, [location.search])

  const handleFilterSelect = (newFilter) => {
    setFilter(newFilter)
    const params = new URLSearchParams(location.search)
    if (newFilter === 'all') {
      params.delete('filter')
    } else {
      params.set('filter', newFilter)
    }
    const q = params.toString()
    navigate({ search: q ? `?${q}` : '' }, { replace: true })
  }

  const handleTypeSelect = (newType) => {
    setTypeFilter(newType)
    const params = new URLSearchParams(location.search)
    if (newType === 'all') {
      params.delete('type')
    } else {
      params.set('type', newType)
    }
    const q = params.toString()
    navigate({ search: q ? `?${q}` : '' }, { replace: true })
  }

  const fetchRooms = useCallback(async () => {
    setLoading(true)
    try {
      const params = {}
      if (filter !== 'all') params.status = filter
      if (typeFilter !== 'all') params.type = typeFilter
      if (floorFilter !== 'all') params.floor = floorFilter
      
      const [res, allRes] = await Promise.all([
        roomsAPI.list(params),
        roomsAPI.list({}),
      ])
      setRooms(res.data || [])
      setAllRooms(allRes.data || [])
    } catch {
      toast.error('Failed to load rooms')
    } finally {
      setLoading(false)
    }
  }, [filter, typeFilter, floorFilter])

  useEffect(() => {
    fetchRooms()
  }, [fetchRooms])

  // Refetch when any room/check-in write succeeds in another modal/tab.
  useEffect(() => {
    const onDataChange = () => fetchRooms()
    window.addEventListener('lms:data_changed', onDataChange)
    window.addEventListener('lms:agent:data_changed', onDataChange)
    return () => {
      window.removeEventListener('lms:data_changed', onDataChange)
      window.removeEventListener('lms:agent:data_changed', onDataChange)
    }
  }, [fetchRooms])

  // Support Dashboard deep links like /rooms?room=12 by opening the room detail.
  useEffect(() => {
    const params = new URLSearchParams(location.search)
    const roomId = params.get('room')
    if (!roomId) return
    roomsAPI.get(roomId)
      .then(res => setDetailModal(res.data))
      .catch(() => toast.error('Room not found'))
  }, [location.search])

  const handleRoomClick = (room) => {
    setDetailModal(room)
  }

  const floors = [...new Set(rooms.map(r => r.floor))].sort()

  const statSource = allRooms.length ? allRooms : rooms
  const statCounts = statSource.reduce((acc, r) => {
    acc[r.status] = (acc[r.status] || 0) + 1
    return acc
  }, {})

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-display font-bold text-navy">Room Management</h1>
          <p className="text-xs sm:text-sm text-gray-500">
            {statSource.length} rooms · {statCounts.available || 0} available · {statCounts.occupied || 0} occupied · {statCounts.blocked || 0} blocked · {statCounts.maintenance || 0} maintenance
          </p>
        </div>
        <div className="responsive-actions w-full sm:w-auto">
          <button onClick={() => setShowAddModal(true)} className="flex items-center justify-center gap-2 px-4 py-2 bg-gold text-white rounded-xl text-sm hover:bg-opacity-90 transition-colors flex-1 sm:flex-none">
            + Add Room
          </button>
          <button onClick={fetchRooms} className="flex items-center justify-center gap-2 px-4 py-2 bg-white border border-gray-200 rounded-xl text-sm text-gray-600 hover:bg-gray-50 transition-colors flex-1 sm:flex-none">
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-x-4 gap-y-2 text-[11px] sm:text-xs bg-white/50 p-3 rounded-xl border border-gray-100">
        {Object.entries(STATUS_CONFIG).map(([key, cfg]) => (
          <button key={key} onClick={() => handleFilterSelect(filter === key ? 'all' : key)}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg transition-all cursor-pointer ${
              filter === key ? 'bg-white shadow border border-gray-200 ring-2 ring-navy/20 font-bold' : 'hover:bg-gray-100/80 font-medium text-gray-600'
            }`}>
            <div className={`w-2.5 h-2.5 rounded-full ${cfg.dot}`} />
            <span>{cfg.label} ({statCounts[key] || 0})</span>
          </button>
        ))}
      </div>

      {/* Filters */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-3 sm:p-4">
        <div className="flex flex-col gap-4">
          <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-1">
            <Filter size={14} className="text-gray-400 flex-shrink-0" />
            <div className="flex gap-2">
              {['all', 'available', 'occupied', 'checkout_due', 'maintenance', 'blocked'].map(f => (
                <button key={f} onClick={() => handleFilterSelect(f)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                    filter === f ? 'bg-navy text-white shadow-md' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}>
                  {f === 'all' ? 'All' : f.replace('_', ' ').replace(/\b\w/g, c => c.toUpperCase())}
                </button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-1 border-t border-gray-50 pt-3">
             <div className="flex gap-2">
              {['all', 'deluxe_ac', 'ac', 'non_ac', 'house'].map(t => (
                <button key={t} onClick={() => handleTypeSelect(t)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                    typeFilter === t ? 'bg-gold text-white shadow-md' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}>
                  {t === 'all' ? 'All Types' : t.replace('_', ' ').toUpperCase()}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Room grid by floor */}
      {loading ? (
        <div className="flex justify-center py-20">
          <div className="w-10 h-10 border-4 border-navy border-t-gold rounded-full animate-spin" />
        </div>
      ) : (
        <div className="space-y-6">
          {floors.map(floor => {
            const floorRooms = rooms.filter(r => r.floor === floor)
            if (floorRooms.length === 0) return null
            return (
              <div key={floor}>
                <h2 className="font-display font-semibold text-navy mb-3 flex items-center gap-2">
                  <span className="w-7 h-7 bg-navy text-white rounded-lg flex items-center justify-center text-sm font-bold">
                    {floor}
                  </span>
                  Floor {floor}
                  <span className="text-gray-400 text-sm font-body font-normal">({floorRooms.length} rooms)</span>
                </h2>
                <div className="grid grid-cols-1 xs:grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-6 2xl:grid-cols-8 gap-3">
                  {floorRooms.map(room => {
                    const cfg = STATUS_CONFIG[room.status] || STATUS_CONFIG.available
                    return (
                      <div
                        key={room.room_id}
                        className={`room-card ${cfg.color}`}
                        onClick={() => handleRoomClick(room)}
                      >
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-lg font-display font-bold text-navy">
                            {room.room_number}
                          </span>
                          <span className={`w-2.5 h-2.5 rounded-full ${cfg.dot}`} />
                        </div>
                        <div className="text-xl mb-1">{ROOM_TYPE_ICONS[room.room_type] || '🏨'}</div>
                        <p className="text-[10px] text-gray-500 leading-tight">
                          {room.room_type?.replace('_', ' ').toUpperCase()}
                        </p>
                        <p className="text-xs font-semibold text-navy mt-1">
                          ₹{room.base_tariff?.toLocaleString('en-IN')}
                        </p>
                        {room.active_checkin && (
                          <p className="text-[10px] text-gray-500 truncate mt-1">
                            {room.active_checkin.customer_name?.split(' ')[0]}
                          </p>
                        )}
                        <div className={`mt-2 text-[10px] font-medium px-1.5 py-0.5 rounded text-center ${cfg.badge}`}>
                          {cfg.label}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Add Room Modal */}
      {showAddModal && (
        <AddRoomModal
          onClose={() => setShowAddModal(false)}
          onSuccess={() => { setShowAddModal(false); fetchRooms() }}
        />
      )}

      {/* Checkin Modal */}
      {checkinModal && (
        <CheckinModal
          room={checkinModal}
          onClose={() => setCheckinModal(null)}
          onSuccess={() => { setCheckinModal(null); fetchRooms() }}
        />
      )}

      {/* Room Detail Modal */}
      {detailModal && (
        <RoomDetailModal
          room={detailModal}
          onClose={() => setDetailModal(null)}
          onCheckout={() => { setDetailModal(null); fetchRooms() }}
        />
      )}
    </div>
  )
}
