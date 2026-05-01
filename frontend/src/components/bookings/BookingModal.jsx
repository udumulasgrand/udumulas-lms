import React, { useState } from 'react'
import { bookingsAPI } from '../../services/api'
import { toast } from 'react-toastify'
import { X, Calendar as CalendarIcon, User, Phone, Mail, CreditCard, Clipboard } from 'lucide-react'

const ROOM_TYPES = [
  { value: 'deluxe_ac', label: 'Deluxe AC' },
  { value: 'ac', label: 'AC' },
  { value: 'non_ac', label: 'Non-AC' },
  { value: 'house', label: 'House' },
]

export default function BookingModal({ onClose, onSuccess }) {
  const [loading, setLoading] = useState(false)
  const [form, setForm] = useState({
    guest_name: '',
    guest_phone: '',
    guest_email: '',
    room_type: 'non_ac',
    checkin_date: '',
    checkout_date: '',
    adults: 1,
    children: 0,
    tariff_per_night: 0,
    special_requests: '',
    payment_status: 'unpaid'
  })

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!form.guest_name || !form.guest_phone || !form.checkin_date || !form.checkout_date) {
      toast.error('Please fill required fields')
      return
    }

    setLoading(true)
    try {
      await bookingsAPI.create(form)
      toast.success('Booking created successfully')
      onSuccess()
    } catch (err) {
      toast.error(err.response?.data?.detail || 'Failed to create booking')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[80] p-4 backdrop-blur-sm">
      <div className="bg-white rounded-2xl w-full max-w-lg shadow-2xl overflow-hidden animate-in zoom-in-95 duration-200">
        <div className="bg-navy p-6 text-white flex justify-between items-center">
          <div>
            <h3 className="text-xl font-bold font-playfair text-gold">New Direct Booking</h3>
            <p className="text-xs opacity-60 mt-1">Manual reservation for walk-in or phone guest</p>
          </div>
          <button onClick={onClose} className="hover:bg-white/10 p-2 rounded-full transition-colors">
            <X size={20} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-8 space-y-5 max-h-[70vh] overflow-y-auto custom-scrollbar">
          <div className="grid grid-cols-2 gap-4">
            <div className="col-span-2">
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Guest Name *</label>
              <div className="relative mt-1">
                <User size={14} className="absolute left-3 top-3 text-gray-400" />
                <input
                  type="text" required
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none transition-all"
                  placeholder="Full name"
                  value={form.guest_name}
                  onChange={e => setForm({ ...form, guest_name: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Phone *</label>
              <div className="relative mt-1">
                <Phone size={14} className="absolute left-3 top-3 text-gray-400" />
                <input
                  type="tel" required
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none transition-all"
                  placeholder="10-digit number"
                  value={form.guest_phone}
                  onChange={e => setForm({ ...form, guest_phone: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Email</label>
              <div className="relative mt-1">
                <Mail size={14} className="absolute left-3 top-3 text-gray-400" />
                <input
                  type="email"
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none transition-all"
                  placeholder="Optional"
                  value={form.guest_email}
                  onChange={e => setForm({ ...form, guest_email: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Check-in Date *</label>
              <input
                type="date" required
                className="w-full mt-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                value={form.checkin_date}
                onChange={e => setForm({ ...form, checkin_date: e.target.value })}
              />
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Check-out Date *</label>
              <input
                type="date" required
                className="w-full mt-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                value={form.checkout_date}
                onChange={e => setForm({ ...form, checkout_date: e.target.value })}
              />
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Room Type *</label>
              <select
                className="w-full mt-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                value={form.room_type}
                onChange={e => setForm({ ...form, room_type: e.target.value })}
              >
                {ROOM_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Tariff / Night (₹) *</label>
              <div className="relative mt-1">
                <CreditCard size={14} className="absolute left-3 top-3 text-gray-400" />
                <input
                  type="number" required
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                  value={form.tariff_per_night}
                  onChange={e => setForm({ ...form, tariff_per_night: parseFloat(e.target.value) || 0 })}
                />
              </div>
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Adults</label>
              <input
                type="number" min={1}
                className="w-full mt-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                value={form.adults}
                onChange={e => setForm({ ...form, adults: parseInt(e.target.value) || 1 })}
              />
            </div>

            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Children</label>
              <input
                type="number" min={0}
                className="w-full mt-1 px-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none"
                value={form.children}
                onChange={e => setForm({ ...form, children: parseInt(e.target.value) || 0 })}
              />
            </div>

            <div className="col-span-2">
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Special Requests</label>
              <div className="relative mt-1">
                <Clipboard size={14} className="absolute left-3 top-3 text-gray-400" />
                <textarea
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm focus:border-navy outline-none h-20 resize-none"
                  placeholder="Any preferences or notes..."
                  value={form.special_requests}
                  onChange={e => setForm({ ...form, special_requests: e.target.value })}
                />
              </div>
            </div>
          </div>

          <div className="flex gap-3 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-3 border border-gray-200 rounded-xl text-gray-600 font-bold hover:bg-gray-50 transition-all"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="flex-1 py-3 bg-navy text-white rounded-xl font-bold hover:bg-navy-dark transition-all disabled:opacity-50 shadow-lg shadow-navy/10"
            >
              {loading ? "Creating..." : "Confirm Booking"}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
