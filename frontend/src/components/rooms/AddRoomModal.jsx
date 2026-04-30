import React, { useState } from 'react';
import { X } from 'lucide-react';
import { roomsAPI } from '../../services/api';
import { toast } from 'react-toastify';

export default function AddRoomModal({ onClose, onSuccess }) {
  const [form, setForm] = useState({
    room_number: '',
    floor: 1,
    room_type: 'non_ac',
    base_tariff: 1000,
    max_occupancy: 2,
    has_ac: false,
    description: '',
  });
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      // we need to call roomsAPI.create which we must add if missing, but we'll use api directly
      const { api } = await import('../../services/api');
      await api.post('/rooms', form);
      toast.success('Room created successfully');
      onSuccess();
    } catch (err) {
      toast.error(err.message || 'Failed to create room');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[60] p-4">
      <div className="bg-white rounded-2xl w-full max-w-md shadow-2xl overflow-hidden">
        <div className="bg-navy text-white px-6 py-4 flex items-center justify-between">
          <h3 className="font-playfair text-lg font-bold">Add New Room</h3>
          <button onClick={onClose} className="text-white/70 hover:text-white"><X size={18} /></button>
        </div>
        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Room Number</label>
              <input type="text" required className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm" value={form.room_number} onChange={e => setForm({...form, room_number: e.target.value})} />
            </div>
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Floor</label>
              <input type="number" required className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm" value={form.floor} onChange={e => setForm({...form, floor: parseInt(e.target.value)})} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Room Type</label>
              <select className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm" value={form.room_type} onChange={e => setForm({...form, room_type: e.target.value})}>
                <option value="non_ac">Non-AC</option>
                <option value="ac">AC</option>
                <option value="deluxe_ac">Deluxe AC</option>
                <option value="house">House</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Base Tariff (₹)</label>
              <input type="number" required className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm" value={form.base_tariff} onChange={e => setForm({...form, base_tariff: parseFloat(e.target.value)})} />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Max Occupancy</label>
              <input type="number" required className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm" value={form.max_occupancy} onChange={e => setForm({...form, max_occupancy: parseInt(e.target.value)})} />
            </div>
            <div className="flex items-center mt-6">
              <input type="checkbox" id="has_ac" checked={form.has_ac} onChange={e => setForm({...form, has_ac: e.target.checked})} className="mr-2" />
              <label htmlFor="has_ac" className="text-sm text-gray-700">Has AC</label>
            </div>
          </div>
          <div className="flex gap-3 pt-2 border-t mt-4">
            <button type="button" onClick={onClose} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50 transition-colors">Cancel</button>
            <button type="submit" disabled={loading} className="flex-1 py-2.5 bg-navy text-white rounded-xl text-sm font-bold hover:bg-navy/90 transition-colors">
              {loading ? 'Saving...' : 'Save Room'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
