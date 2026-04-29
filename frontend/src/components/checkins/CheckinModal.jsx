import React, { useState, useEffect, useRef } from 'react'
import { checkinsAPI, customersAPI, roomsAPI } from '../../services/api'
import { toast } from 'react-toastify'
import { X, Upload, Search, Star, AlertTriangle } from 'lucide-react'

const ID_TYPES = [
  { value: 'aadhar', label: 'Aadhar Card', placeholder: '12-digit number', pattern: /^\d{12}$/ },
  { value: 'driving_license', label: 'Driving License', placeholder: 'KA0120XXXXXXXXXXX', pattern: /^[A-Z]{2}\d{2}[A-Z0-9]{11}$/i },
  { value: 'voter_id', label: 'Voter ID', placeholder: 'ABC1234567', pattern: /^[A-Z]{3}\d{7}$/i },
  { value: 'passport', label: 'Passport', placeholder: 'A1234567', pattern: /^[A-Z]\d{7}$/i },
  { value: 'pan', label: 'PAN Card', placeholder: 'ABCDE1234F', pattern: /^[A-Z]{5}\d{4}[A-Z]$/i },
]

export default function CheckinModal({ room, onClose, onSuccess }) {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  const tomorrowStr = `${tomorrow.getFullYear()}-${String(tomorrow.getMonth() + 1).padStart(2, '0')}-${String(tomorrow.getDate()).padStart(2, '0')}`;

  const [form, setForm] = useState({
    first_name: '', last_name: '', phone: '', email: '', address: '',
    id_type: 'aadhar', id_number: '',
    members_count: 1, deposit_amount: 500,
    expected_checkout: tomorrowStr, special_notes: '',
    nationality: 'Indian', gender: '',
    sms_alert_preference: 'yes',
    payment_mode: 'cash',
    room_id: room?.room_id || '',
  })
  const [step, setStep] = useState('form')
  const [idFile, setIdFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [searching, setSearching] = useState(false)
  const [suggestions, setSuggestions] = useState([])
  const [returningGuest, setReturningGuest] = useState(null)
  const [availableRooms, setAvailableRooms] = useState([])
  const [errors, setErrors] = useState({})
  const phoneRef = useRef()

  useEffect(() => {
    roomsAPI.available().then(res => setAvailableRooms(res.data)).catch(() => {})
  }, [])

  useEffect(() => {
    if (room) {
      setForm(f => ({ 
        ...f, 
        room_id: String(room.room_id), 
        deposit_amount: room.base_tariff || 500 
      }))
    }
  }, [room])

  // Phone autocomplete
  useEffect(() => {
    if (form.phone.length >= 4) {
      setSearching(true)
      const timer = setTimeout(() => {
        customersAPI.autocomplete(form.phone)
          .then(res => setSuggestions(res.data))
          .catch(() => setSuggestions([]))
          .finally(() => setSearching(false))
      }, 300)
      return () => clearTimeout(timer)
    } else {
      setSuggestions([])
    }
  }, [form.phone])

  const selectCustomer = async (cust) => {
    setSuggestions([])
    const fullData = await customersAPI.get(cust.customer_id)
    const c = fullData.data
    setReturningGuest(c)
    setForm(f => ({
      ...f,
      first_name: c.first_name,
      last_name: c.last_name,
      phone: c.phone,
      email: c.email || '',
      address: c.address || '',
      id_type: c.id_type || 'aadhar',
      id_number: c.id_number || '',
      nationality: c.nationality || 'Indian',
      gender: c.gender || '',
    }))
  }

  const validate = () => {
    const errs = {}
    if (!form.first_name || form.first_name.length < 2) errs.first_name = 'Min 2 characters'
    if (!form.last_name || form.last_name.length < 2) errs.last_name = 'Min 2 characters'
    if (!/^\d{10}$/.test(form.phone)) errs.phone = 'Must be 10 digits'
    if (!form.room_id) errs.room_id = 'Select a room'
    if (!form.id_type) errs.id_type = 'Select ID type'
    if (!form.id_number) errs.id_number = 'ID number required'
    else {
      const idDef = ID_TYPES.find(t => t.value === form.id_type)
      if (idDef && !idDef.pattern.test(form.id_number.toUpperCase()))
        errs.id_number = `Invalid ${idDef.label} format`
    }
    if (form.deposit_amount < 0) errs.deposit_amount = 'Cannot be negative'
    if (form.members_count < 1) errs.members_count = 'At least 1 member'
    setErrors(errs)
    return Object.keys(errs).length === 0
  }

  const handleReview = (e) => {
    e.preventDefault()
    if (!validate()) return
    setStep('preview')
  }

  const processCheckin = async () => {
    setLoading(true)
    try {
      const fd = new FormData()
      Object.entries(form).forEach(([k, v]) => {
        if (v !== '' && v !== null && v !== undefined) fd.append(k, v)
      })
      if (idFile) fd.append('id_proof', idFile)

      await checkinsAPI.create(fd)
      toast.success(`Check-in successful! Room ${room?.room_number || form.room_id} assigned.`)
      onSuccess()
    } catch (err) {
      const msg = err.response?.data?.detail || 'Check-in failed'
      toast.error(msg)
    } finally {
      setLoading(false)
    }
  }

  const selectedRoom = room || availableRooms.find(r => r.room_id === parseInt(form.room_id))

  return (
    <div className="modal-backdrop" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal-box">
        {/* Header */}
        <div className="bg-navy p-6 flex items-center justify-between rounded-t-2xl">
          <div>
            <h2 className="font-display text-xl text-gold font-bold">
              {step === 'form' ? 'New Check-in' : 'Review Check-in'}
            </h2>
            {selectedRoom && (
              <p className="text-white/70 text-sm mt-0.5">
                Room {selectedRoom.room_number} · {selectedRoom.room_type?.replace('_',' ').toUpperCase()} · ₹{selectedRoom.base_tariff}/night
              </p>
            )}
          </div>
          <button onClick={onClose} className="text-white/60 hover:text-white transition-colors">
            <X size={20} />
          </button>
        </div>

        {step === 'form' ? (
        <form onSubmit={handleReview} className="p-6 space-y-5">
          {/* Returning guest banner */}
          {returningGuest && (
            <div className="bg-amber-50 border-2 border-gold rounded-xl p-4 flex items-center gap-3">
              <Star size={20} className="text-gold flex-shrink-0" />
              <div>
                <p className="font-semibold text-navy text-sm">Returning Guest 🎉</p>
                <p className="text-gray-600 text-xs">
                  {returningGuest.total_visits} previous visit{returningGuest.total_visits !== 1 ? 's' : ''}
                  {returningGuest.is_vip && ' · ⭐ VIP Guest'}
                </p>
              </div>
            </div>
          )}

          {/* Room selection (if no room pre-selected) */}
          <div>
            <label className="label">Room *</label>
            <select 
              disabled={!!room}
              className={`input-field ${errors.room_id ? 'border-red-400' : ''} ${!!room ? 'bg-gray-100' : ''}`}
              value={form.room_id} 
              onChange={e => setForm({ ...form, room_id: e.target.value })}
            >
              <option value="">Select a room...</option>
              {/* Ensure pre-selected room is in the list even if availableRooms hasn't loaded */}
              {room && !availableRooms.find(r => r.room_id === room.room_id) && (
                <option key={room.room_id} value={room.room_id}>
                  Room {room.room_number} - {room.room_type?.replace('_',' ')}
                </option>
              )}
              {availableRooms.map(r => (
                <option key={r.room_id} value={r.room_id}>
                  Room {r.room_number} - {r.room_type?.replace('_',' ')} - ₹{r.base_tariff}/night
                </option>
              ))}
            </select>
            {errors.room_id && <p className="text-red-500 text-xs mt-1">{errors.room_id}</p>}
          </div>

          {/* Phone search */}
          <div className="relative">
            <label className="label">Phone Number * (search for returning guest)</label>
            <div className="relative">
              <input
                ref={phoneRef} autoFocus
                type="tel" maxLength={10} className={`input-field pr-8 ${errors.phone ? 'border-red-400' : ''}`}
                placeholder="10-digit mobile number"
                value={form.phone}
                onChange={e => setForm({ ...form, phone: e.target.value.replace(/\D/g, '') })}
              />
              {searching && <div className="absolute right-3 top-3 w-4 h-4 border-2 border-navy border-t-transparent rounded-full animate-spin" />}
            </div>
            {errors.phone && <p className="text-red-500 text-xs mt-1">{errors.phone}</p>}
            {suggestions.length > 0 && (
              <div className="absolute z-10 w-full bg-white border border-gray-200 rounded-lg shadow-xl mt-1 overflow-hidden">
                {suggestions.map(s => (
                  <button key={s.customer_id} type="button"
                    className="w-full text-left px-4 py-3 hover:bg-amber-50 transition-colors border-b border-gray-50 last:border-0"
                    onClick={() => selectCustomer(s)}>
                    <p className="font-semibold text-navy text-sm">{s.full_name}</p>
                    <p className="text-gray-500 text-xs">{s.phone} · {s.total_visits} visits</p>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Name row */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">First Name *</label>
              <input type="text" className={`input-field ${errors.first_name ? 'border-red-400' : ''}`}
                value={form.first_name} onChange={e => setForm({ ...form, first_name: e.target.value })}
                placeholder="First name" />
              {errors.first_name && <p className="text-red-500 text-xs mt-1">{errors.first_name}</p>}
            </div>
            <div>
              <label className="label">Last Name *</label>
              <input type="text" className={`input-field ${errors.last_name ? 'border-red-400' : ''}`}
                value={form.last_name} onChange={e => setForm({ ...form, last_name: e.target.value })}
                placeholder="Last name" />
              {errors.last_name && <p className="text-red-500 text-xs mt-1">{errors.last_name}</p>}
            </div>
          </div>

          {/* Email & Members */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Email</label>
              <input type="email" className="input-field" value={form.email}
                onChange={e => setForm({ ...form, email: e.target.value })} placeholder="guest@email.com" />
            </div>
            <div>
              <label className="label">No. of Guests *</label>
              <input type="number" min={1} max={10} className="input-field" value={form.members_count}
                onChange={e => setForm({ ...form, members_count: parseInt(e.target.value) })} />
            </div>
          </div>

          {/* ID Proof */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">ID Type *</label>
              <select className={`input-field ${errors.id_type ? 'border-red-400' : ''}`}
                value={form.id_type} onChange={e => setForm({ ...form, id_type: e.target.value, id_number: '' })}>
                {ID_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label className="label">ID Number *</label>
              <input type="text" className={`input-field uppercase ${errors.id_number ? 'border-red-400' : ''}`}
                value={form.id_number} onChange={e => setForm({ ...form, id_number: e.target.value.toUpperCase() })}
                placeholder={ID_TYPES.find(t => t.value === form.id_type)?.placeholder} />
              {errors.id_number && <p className="text-red-500 text-xs mt-1">{errors.id_number}</p>}
            </div>
          </div>

          {/* ID Proof upload */}
          <div>
            <label className="label">ID Proof Image (JPG/PNG/PDF, max 5MB)</label>
            <label className="flex items-center gap-3 border-2 border-dashed border-gray-300 rounded-lg p-4 cursor-pointer hover:border-navy transition-colors">
              <Upload size={18} className="text-gray-400" />
              <span className="text-sm text-gray-500">{idFile ? idFile.name : 'Click to upload ID proof'}</span>
              <input type="file" className="hidden" accept=".jpg,.jpeg,.png,.pdf"
                onChange={e => setIdFile(e.target.files[0])} />
            </label>
            {returningGuest?.id_proof_path && !idFile && (
              <p className="text-xs text-green-600 mt-1">✓ Previous ID on file — upload new to update</p>
            )}
          </div>

          {/* Dates & Deposit */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Expected Checkout</label>
              <input type="date" className="input-field"
                min={new Date().toISOString().split('T')[0]}
                value={form.expected_checkout}
                onChange={e => setForm({ ...form, expected_checkout: e.target.value })} />
              {form.expected_checkout && (
                <p className="text-[10px] text-navy font-bold mt-1 uppercase">
                  Duration: {Math.max(1, Math.ceil((new Date(form.expected_checkout) - new Date()) / 86400000))} nights
                </p>
              )}
            </div>
            <div>
              <label className="label">Deposit Amount (₹) *</label>
              <input type="number" min={0} className="input-field" value={form.deposit_amount}
                onChange={e => setForm({ ...form, deposit_amount: parseFloat(e.target.value) })} />
            </div>
            <div>
              <label className="label">Payment Method *</label>
              <select className="input-field" value={form.payment_mode}
                onChange={e => setForm({ ...form, payment_mode: e.target.value })}>
                <option value="cash">Cash</option>
                <option value="card">Card</option>
                <option value="upi">UPI / PhonePe</option>
                <option value="online">Online Transfer</option>
              </select>
            </div>
          </div>

          {/* Address */}
          <div>
            <label className="label">Address</label>
            <textarea rows={2} className="input-field resize-none" value={form.address}
              onChange={e => setForm({ ...form, address: e.target.value })} placeholder="Full postal address" />
          </div>

          {/* Gender & Nationality */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Gender</label>
              <select className="input-field" value={form.gender} onChange={e => setForm({ ...form, gender: e.target.value })}>
                <option value="">Select</option>
                <option value="M">Male</option>
                <option value="F">Female</option>
                <option value="Other">Other</option>
              </select>
            </div>
            <div>
              <label className="label">Nationality</label>
              <input type="text" className="input-field" value={form.nationality}
                onChange={e => setForm({ ...form, nationality: e.target.value })} />
            </div>
          </div>

          {/* Alert preference - PARAMETER BASED */}
          <div className="bg-blue-50 rounded-xl p-4">
            <h4 className="font-semibold text-navy text-sm mb-3">📱 Alert Preferences</h4>
            <div className="grid grid-cols-1 gap-2">
              <div className="flex items-center justify-between">
                <label className="text-sm text-gray-700">SMS Notification</label>
                <select className="input-field w-32" value={form.sms_alert_preference}
                  onChange={e => setForm({ ...form, sms_alert_preference: e.target.value })}>
                  <option value="yes">Yes - Send SMS</option>
                  <option value="no">No - Skip SMS</option>
                </select>
              </div>
              <p className="text-xs text-gray-400">Email alerts depend on guest email and system settings</p>
            </div>
          </div>

          {/* Notes */}
          <div>
            <label className="label">Special Notes</label>
            <textarea rows={2} className="input-field resize-none" value={form.special_notes}
              onChange={e => setForm({ ...form, special_notes: e.target.value })}
              placeholder="Any special requests or notes..." />
          </div>

          <div className="flex gap-3 pt-2">
            <button type="button" onClick={onClose} className="btn-outline flex-1">Cancel</button>
            <button type="submit" className="btn-primary flex-1 flex items-center justify-center gap-2">
              Review Details ➔
            </button>
          </div>
        </form>
        ) : (
        <div className="p-6 space-y-6">
          <div className="bg-gray-50 rounded-xl p-5 border border-gray-100 space-y-4">
            <div>
              <p className="text-xs text-gray-500 font-semibold uppercase tracking-wider mb-1">Guest Details</p>
              <p className="font-bold text-navy text-lg">{form.first_name} {form.last_name}</p>
              <p className="text-sm text-gray-600">{form.phone} {form.email ? `· ${form.email}` : ''}</p>
            </div>
            
            <div className="grid grid-cols-2 gap-4 pt-3 border-t border-gray-200">
              <div>
                <p className="text-xs text-gray-500">ID Proof</p>
                <p className="text-sm font-semibold">{form.id_type.toUpperCase()} - {form.id_number}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Guests</p>
                <p className="text-sm font-semibold">{form.members_count} Person(s)</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 pt-3 border-t border-gray-200">
              <div>
                <p className="text-xs text-gray-500">Room</p>
                <p className="text-sm font-semibold">{selectedRoom?.room_number}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Expected Checkout</p>
                <p className="text-sm font-semibold">{form.expected_checkout || 'Not specified'}</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4 pt-3 border-t border-gray-200">
              <div>
                <p className="text-xs text-gray-500">Advance Deposit</p>
                <p className="text-sm font-semibold text-green-700">₹{form.deposit_amount} ({form.payment_mode})</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">SMS Alerts</p>
                <p className="text-sm font-semibold">{form.sms_alert_preference === 'yes' ? 'Enabled' : 'Disabled'}</p>
              </div>
            </div>
          </div>

          <div className="flex gap-3">
            <button type="button" onClick={() => setStep('form')} disabled={loading} className="btn-outline flex-1">
              ← Back to Edit
            </button>
            <button type="button" onClick={processCheckin} disabled={loading} className="btn-primary flex-1 flex items-center justify-center gap-2">
              {loading ? (
                <>
                  <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  Processing...
                </>
              ) : '✅ Confirm & Check-in'}
            </button>
          </div>
        </div>
        )}
      </div>
    </div>
  )
}
