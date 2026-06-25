import { useState, useEffect, useCallback } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { Search, LogOut, Calendar, Clock, User, RefreshCw, Filter, Eye, AlertCircle, X, Download } from "lucide-react";
import { api } from "../services/api";
import { toast } from "react-toastify";
import CheckinModal from "../components/checkins/CheckinModal";
import { formatDateTime } from "../utils/datetime";
import GuestSearchInput from "../components/GuestSearchInput";

export default function Checkins() {
  const navigate = useNavigate();
  const [checkins, setCheckins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("active"); // active, all, overdue
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [selectedCheckin, setSelectedCheckin] = useState(null);
  const [checkoutTarget, setCheckoutTarget] = useState(null);
  const [lateTarget, setLateTarget] = useState(null);
  const [lateData, setLateData] = useState({ new_checkout_time: "", late_fee: 0, notes: "" });
  const [savingLate, setSavingLate] = useState(false);
  const [checkingOut, setCheckingOut] = useState(false);
  const [showCheckinModal, setShowCheckinModal] = useState(false);
  const [invoiceData, setInvoiceData] = useState(null);
  const [showInvoiceModal, setShowInvoiceModal] = useState(false);
  const [checkoutData, setCheckoutData] = useState({
    additional_charges: 0,
    discount: 0,
    payment_mode: "cash",
    deposit_refunded: 0
  });
  const pageSize = 15;

  const fetchCheckins = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page, page_size: pageSize, search, status: tab });
      const data = await api.get(`/checkins?${params}`);
      setCheckins(data.data || []);
      setTotal(data.total || 0);
    } catch {
      toast.error("Failed to load check-ins");
    } finally {
      setLoading(false);
    }
  }, [page, search, tab]);

  useEffect(() => {
    fetchCheckins();
    const interval = setInterval(fetchCheckins, 60000);
    // Refetch when the AI agent creates a check-in / checks someone out.
    const onAgentChange = () => fetchCheckins();
    window.addEventListener('lms:agent:data_changed', onAgentChange);
    return () => {
      clearInterval(interval);
      window.removeEventListener('lms:agent:data_changed', onAgentChange);
    };
  }, [fetchCheckins]);

  const location = useLocation();
  const [initialRoom, setInitialRoom] = useState(null);
  const [initialCustomer, setInitialCustomer] = useState(null);
  const [initialBooking, setInitialBooking] = useState(null);

  // Honour ?status=... in the URL (used by the Dashboard "Overdue" tile).
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const urlStatus = params.get("status");
    if (urlStatus && ["active", "overdue", "all", "checked_out", "cancelled"].includes(urlStatus)) {
      setTab(urlStatus);
    }
  }, [location.search]);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const roomNum = params.get("room");
    if (roomNum && !showCheckinModal) {
      api.get("/rooms/available").then(res => {
        const roomsArray = Array.isArray(res) ? res : res?.data;
        const r = (roomsArray || []).find(x => String(x.room_number) === String(roomNum));
        if (r) {
          setInitialRoom(r);
          setShowCheckinModal(true);
          navigate(window.location.pathname, { replace: true });
        } else {
          toast.info(`Room ${roomNum} is not currently available for check-in.`);
        }
      }).catch(err => {
        console.error("Failed to fetch room for auto-checkin", err);
      });
    }
  }, [location.search, showCheckinModal]);

  // R8d: ?customer=ID loads the guest and opens CheckinModal pre-filled.
  // Used by the "Check In" button on the Customers page.
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const cid = params.get("customer");
    if (cid && !showCheckinModal) {
      api.get(`/customers/${cid}`).then(c => {
        if (c.blacklisted) {
          toast.error(`⛔ ${c.first_name} ${c.last_name} is blacklisted. Cannot check in.`);
          navigate(window.location.pathname, { replace: true });
          return;
        }
        setInitialCustomer(c);
        setShowCheckinModal(true);
        navigate(window.location.pathname, { replace: true });
      }).catch(err => {
        console.error("Failed to load customer for auto-checkin", err);
        toast.error("Customer not found");
      });
    }
  }, [location.search, showCheckinModal]);

  // ?booking=ID — "Check In Guest" from the Bookings page. Loads the booking
  // prefill payload (booking details + available rooms of the booked type)
  // and opens the CheckinModal pre-filled from the reservation.
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const bid = params.get("booking");
    if (bid && !showCheckinModal) {
      api.get(`/bookings/${bid}/checkin-prefill`).then(prefill => {
        setInitialBooking(prefill);
        setShowCheckinModal(true);
        navigate(window.location.pathname, { replace: true });
      }).catch(err => {
        const msg = err?.data?.detail || err?.message || "Could not load booking";
        toast.error(msg);
        navigate(window.location.pathname, { replace: true });
      });
    }
  }, [location.search, showCheckinModal]);

  const handleCheckout = async () => {
    if (!checkoutTarget) return;
    setCheckingOut(true);
    try {
      const invoice = await api.put(`/checkins/${checkoutTarget.checkin_id}/checkout`, checkoutData);
      setInvoiceData(invoice);
      toast.success(`Checkout successful! Invoice: ${invoice.invoice_number}`);
      setCheckoutTarget(null);
      fetchCheckins();
    } catch (err) {
      toast.error(err.message || "Checkout failed");
    } finally {
      setCheckingOut(false);
    }
  };

  // Open the Late Checkout modal, pre-filling the time input with the current
  // expected checkout (so staff just nudge it forward).
  const openLate = (c) => {
    let prefill = "";
    if (c.expected_checkout) {
      // datetime-local wants "YYYY-MM-DDTHH:mm" in local time.
      const d = new Date(c.expected_checkout);
      const pad = (n) => String(n).padStart(2, "0");
      prefill = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    }
    setLateData({ new_checkout_time: prefill, late_fee: 0, notes: "" });
    setLateTarget(c);
  };

  const handleLateCheckout = async () => {
    if (!lateTarget) return;
    setSavingLate(true);
    try {
      const payload = {
        late_fee: parseFloat(lateData.late_fee) || 0,
        notes: lateData.notes || undefined,
      };
      // datetime-local gives "YYYY-MM-DDTHH:mm"; backend parser accepts a
      // space or 'T' separator, so send as-is.
      if (lateData.new_checkout_time) {
        payload.new_checkout_time = lateData.new_checkout_time.replace("T", " ");
      }
      const res = await api.put(`/checkins/${lateTarget.checkin_id}/late-checkout`, payload);
      const feeMsg = payload.late_fee ? ` Fee added: ₹${payload.late_fee}.` : "";
      toast.success(`Late checkout updated.${feeMsg}`);
      setLateTarget(null);
      fetchCheckins();
    } catch (err) {
      toast.error(err.response?.data?.detail || err.message || "Late checkout failed");
    } finally {
      setSavingLate(false);
    }
  };

  const handleDownloadPDF = async (checkinId, invoiceNo) => {
    try {
      const blob = await api.get(`/checkins/${checkinId}/invoice/pdf`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `INV-${invoiceNo || checkinId}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      toast.error("Failed to download PDF");
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
        <div>
          <h1 className="font-playfair text-xl sm:text-2xl font-bold text-navy">Check-ins</h1>
          <p className="text-xs text-gray-500 mt-0.5">{total} records found</p>
        </div>
        <div className="flex gap-2 w-full sm:w-auto">
          <button onClick={fetchCheckins} className="flex-1 sm:flex-none flex items-center justify-center gap-2 px-3 py-2 text-sm border border-gray-200 rounded-xl text-gray-600 hover:bg-gray-50">
            <RefreshCw size={14} /> Refresh
          </button>
          <button onClick={() => setShowCheckinModal(true)} className="flex-1 sm:flex-none btn-gold flex items-center justify-center gap-2">
            + New Check-in
          </button>
        </div>
      </div>

      {/* Invoice Cards & Modals */}
      {invoiceData && <InvoiceCard invoice={invoiceData} onClose={() => setInvoiceData(null)} onViewDetails={() => setShowInvoiceModal(true)} onDownload={handleDownloadPDF} />}
      {showInvoiceModal && invoiceData && <InvoiceModal invoice={invoiceData} onClose={() => setShowInvoiceModal(false)} onDownload={handleDownloadPDF} />}

      {/* Tabs + Search */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-3 sm:p-4">
        <div className="flex flex-col sm:flex-row gap-4 items-stretch sm:items-center justify-between">
          <div className="flex gap-1 bg-gray-100 rounded-xl p-1 overflow-x-auto no-scrollbar">
            {[
              { key: "active", label: "Active" },
              { key: "overdue", label: "Overdue" },
              { key: "checked_out", label: "Checked Out" },
              { key: "cancelled", label: "Cancelled" },
              { key: "all", label: "All Records" }
            ].map(t => (
              <button key={t.key} onClick={() => { setTab(t.key); setPage(1); }}
                className={`px-4 py-2 rounded-lg text-sm font-medium whitespace-nowrap transition-all ${tab === t.key ? "bg-white text-navy shadow-sm" : "text-gray-600 hover:text-gray-800"}`}>
                {t.label} {t.key === "overdue" && <span className="ml-1.5 bg-red-500 text-white text-[10px] rounded-full px-1.5 py-0.5">!</span>}
              </button>
            ))}
          </div>
          <div className="w-full sm:w-72">
            <GuestSearchInput
              value={search}
              onChange={v => { setSearch(v); setPage(1); }}
              onSelect={(customer) => { setSearch(customer.phone); setPage(1); }}
              placeholder="Search guest, room..."
            />
          </div>
        </div>
      </div>

      {/* Table / Card View */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
        {/* Mobile View */}
        <div className="md:hidden divide-y divide-gray-100">
          {loading ? Array(3).fill(0).map((_, i) => <div key={i} className="p-4 animate-pulse space-y-3"><div className="h-4 bg-gray-100 w-1/3" /><div className="h-3 bg-gray-50 w-1/2" /></div>)
            : checkins.length === 0 ? <div className="p-8 text-center text-gray-400"><AlertCircle size={32} className="mx-auto mb-2 opacity-40" /><p className="text-sm">No check-ins found</p></div>
            : checkins.map(c => {
              const isOverdue = c.expected_checkout && new Date(c.expected_checkout) < new Date() && c.status === "active";
              return (
                <div key={c.checkin_id} className="p-4 space-y-3">
                  <div className="flex justify-between items-start">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-navy/10 rounded-full flex items-center justify-center text-navy text-xs font-bold">{c.customer?.first_name?.[0]}{c.customer?.last_name?.[0]}</div>
                      <div>
                        <p className="text-sm font-bold text-gray-900 line-clamp-1">{c.customer?.first_name} {c.customer?.last_name}</p>
                        <p className="text-xs text-gray-500">{c.customer?.phone}</p>
                      </div>
                    </div>
                    <span className="bg-navy/10 text-navy text-xs font-bold px-2 py-1 rounded-lg">Rm {c.room_number}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[11px]">
                    <div><p className="text-gray-400">In</p><p className="font-medium">{formatDateTime(c.checkin_datetime)}</p></div>
                    <div><p className="text-gray-400">Tariff</p><p className="font-medium">₹{c.tariff_per_night?.toLocaleString("en-IN")}</p></div>
                    {c.expected_checkout && (
                      <div className="col-span-2"><p className="text-gray-400">Expected Out</p><p className="font-medium">{formatDateTime(c.expected_checkout)}</p></div>
                    )}
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <StatusBadge status={c.status} isOverdue={isOverdue} />
                    <div className="flex gap-2">
                      <button onClick={() => setSelectedCheckin(c)} className="p-2 text-navy border border-gray-100 rounded-lg"><Eye size={14} /></button>
                      {c.status === "active" && <button onClick={() => openLate(c)} className="px-2.5 py-1.5 bg-amber-50 text-amber-700 rounded-lg text-xs font-bold flex items-center gap-1"><Clock size={12} /> Late</button>}
                      {c.status === "active" && <button onClick={() => setCheckoutTarget(c)} className="px-3 py-1.5 bg-red-600 text-white rounded-lg text-xs font-bold flex items-center gap-1"><LogOut size={12} /> Checkout</button>}
                    </div>
                  </div>
                </div>
              );
            })
          }
        </div>

        {/* Desktop View */}
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-100">
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Guest</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Room</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Dates</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Status</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {checkins.map(c => (
                <tr key={c.checkin_id} className="hover:bg-gray-50 transition-colors group">
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 bg-navy/10 rounded-full flex items-center justify-center text-navy text-xs font-bold">{c.customer?.first_name?.[0]}{c.customer?.last_name?.[0]}</div>
                      <div><p className="text-sm font-medium">{c.customer?.first_name} {c.customer?.last_name}</p><p className="text-xs text-gray-400">{c.customer?.phone}</p></div>
                    </div>
                  </td>
                  <td className="px-6 py-4"><span className="bg-navy/10 text-navy text-sm font-bold px-2.5 py-1 rounded-lg">{c.room_number}</span></td>
                  <td className="px-6 py-4 text-xs text-gray-600">
                    <div>In: {formatDateTime(c.checkin_datetime)}</div>
                    <div>Out: {c.expected_checkout ? formatDateTime(c.expected_checkout) : "—"}</div>
                  </td>
                  <td className="px-6 py-4"><StatusBadge status={c.status} isOverdue={c.expected_checkout && new Date(c.expected_checkout) < new Date() && c.status === "active"} /></td>
                  <td className="px-6 py-4">
                    <div className="flex gap-2">
                      <button onClick={() => setSelectedCheckin(c)} className="p-1.5 text-gray-400 hover:text-navy hover:bg-navy/10 rounded-lg"><Eye size={14} /></button>
                      {c.status === "active" && <button onClick={() => openLate(c)} className="flex items-center gap-1 px-3 py-1.5 bg-amber-50 text-amber-700 hover:bg-amber-100 rounded-lg text-xs font-medium"><Clock size={12} /> Late Checkout</button>}
                      {c.status === "active" && <button onClick={() => setCheckoutTarget(c)} className="flex items-center gap-1 px-3 py-1.5 bg-red-50 text-red-600 hover:bg-red-100 rounded-lg text-xs font-medium"><LogOut size={12} /> Checkout</button>}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="px-6 py-4 border-t border-gray-100 flex items-center justify-between">
            <p className="text-[10px] sm:text-xs text-gray-500">Page {page} of {totalPages}</p>
            <div className="flex gap-1 sm:gap-2">
              <button disabled={page === 1} onClick={() => setPage(p => p - 1)} className="px-2 sm:px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50">Prev</button>
              <button disabled={page === totalPages} onClick={() => setPage(p => p + 1)} className="px-2 sm:px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50">Next</button>
            </div>
          </div>
        )}
      </div>

      {/* Checkout Modal */}
      {checkoutTarget && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-2xl">
            <div className="text-center mb-5">
              <div className="w-14 h-14 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-3"><LogOut size={24} className="text-red-600" /></div>
              <h3 className="text-lg font-bold">Confirm Checkout</h3>
              <p className="text-sm text-gray-500 mt-1">Room {checkoutTarget.room_number}: {checkoutTarget.customer?.first_name} {checkoutTarget.customer?.last_name}</p>
            </div>
            <div className="space-y-4 mb-6">
              <div className="grid grid-cols-2 gap-3">
                <div><label className="text-[10px] font-bold text-gray-400 uppercase">Charges</label><input type="number" className="w-full mt-1 px-3 py-2 border rounded-lg text-sm" value={checkoutData.additional_charges} onChange={e => setCheckoutData({ ...checkoutData, additional_charges: parseFloat(e.target.value) || 0 })} /></div>
                <div><label className="text-[10px] font-bold text-gray-400 uppercase">Discount</label><input type="number" className="w-full mt-1 px-3 py-2 border rounded-lg text-sm" value={checkoutData.discount} onChange={e => setCheckoutData({ ...checkoutData, discount: parseFloat(e.target.value) || 0 })} /></div>
              </div>
              <select className="w-full mt-1 px-3 py-2 border rounded-lg text-sm" value={checkoutData.payment_mode} onChange={e => setCheckoutData({ ...checkoutData, payment_mode: e.target.value })}>
                <option value="cash">Cash</option><option value="card">Card</option><option value="upi">UPI / PhonePe</option>
              </select>
            </div>
            <div className="flex gap-3">
              <button onClick={() => setCheckoutTarget(null)} className="flex-1 py-2.5 border rounded-xl text-gray-700 text-sm">Cancel</button>
              <button onClick={handleCheckout} disabled={checkingOut} className="flex-1 py-2.5 bg-red-600 text-white rounded-xl text-sm font-semibold disabled:opacity-60">{checkingOut ? "..." : "Confirm"}</button>
            </div>
          </div>
        </div>
      )}

      {/* Late Checkout Modal */}
      {lateTarget && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-2xl">
            <div className="text-center mb-5">
              <div className="w-14 h-14 bg-amber-100 rounded-full flex items-center justify-center mx-auto mb-3"><Clock size={24} className="text-amber-600" /></div>
              <h3 className="text-lg font-bold">Late Checkout</h3>
              <p className="text-sm text-gray-500 mt-1">Room {lateTarget.room_number}: {lateTarget.customer?.first_name} {lateTarget.customer?.last_name}</p>
              {Number(lateTarget.late_checkout_fee) > 0 && (
                <p className="text-xs text-amber-600 mt-1">Existing late fee: ₹{Number(lateTarget.late_checkout_fee).toLocaleString("en-IN")}</p>
              )}
            </div>
            <div className="space-y-4 mb-6">
              <div>
                <label className="text-[10px] font-bold text-gray-400 uppercase">New Checkout Time</label>
                <input
                  type="datetime-local"
                  className="w-full mt-1 px-3 py-2 border rounded-lg text-sm"
                  value={lateData.new_checkout_time}
                  onChange={e => setLateData({ ...lateData, new_checkout_time: e.target.value })}
                />
                <p className="text-[10px] text-gray-400 mt-1">Leave unchanged to only add a fee/note.</p>
              </div>
              <div>
                <label className="text-[10px] font-bold text-gray-400 uppercase">Late Checkout Fee (₹)</label>
                <input
                  type="number" min="0"
                  className="w-full mt-1 px-3 py-2 border rounded-lg text-sm"
                  value={lateData.late_fee}
                  onChange={e => setLateData({ ...lateData, late_fee: parseFloat(e.target.value) || 0 })}
                  placeholder="e.g. 400"
                />
                <p className="text-[10px] text-gray-400 mt-1">Added to the final bill at checkout.</p>
              </div>
              <div>
                <label className="text-[10px] font-bold text-gray-400 uppercase">Notes (optional)</label>
                <input
                  type="text"
                  className="w-full mt-1 px-3 py-2 border rounded-lg text-sm"
                  value={lateData.notes}
                  onChange={e => setLateData({ ...lateData, notes: e.target.value })}
                  placeholder="Reason / remarks"
                />
              </div>
            </div>
            <div className="flex gap-3">
              <button onClick={() => setLateTarget(null)} className="flex-1 py-2.5 border rounded-xl text-gray-700 text-sm">Cancel</button>
              <button onClick={handleLateCheckout} disabled={savingLate} className="flex-1 py-2.5 bg-amber-600 text-white rounded-xl text-sm font-semibold disabled:opacity-60">{savingLate ? "Saving..." : "Save"}</button>
            </div>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {selectedCheckin && <CheckinDetailModal checkin={selectedCheckin} onClose={() => setSelectedCheckin(null)} />}
      
      {/* New Checkin Modal */}
      {showCheckinModal && <CheckinModal
        room={initialRoom}
        customer={initialCustomer}
        bookingPrefill={initialBooking}
        onClose={() => { setShowCheckinModal(false); setInitialRoom(null); setInitialCustomer(null); setInitialBooking(null); }}
        onSuccess={() => { setShowCheckinModal(false); setInitialRoom(null); setInitialCustomer(null); setInitialBooking(null); fetchCheckins(); }}
      />}
    </div>
  );
}

function StatusBadge({ status, isOverdue }) {
  const map = { active: "bg-green-100 text-green-700", checked_out: "bg-gray-100 text-gray-600", cancelled: "bg-red-100 text-red-600" };
  return (
    <span className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${isOverdue ? "bg-red-100 text-red-700" : map[status] || "bg-gray-100 text-gray-600"}`}>
      {isOverdue ? "Overdue" : status?.replace('_', ' ').toUpperCase()}
    </span>
  );
}

function CheckinDetailModal({ checkin, onClose }) {
  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl w-full max-w-md shadow-2xl overflow-hidden">
        <div className="bg-navy text-white px-6 py-4 flex items-center justify-between">
          <h3 className="text-lg font-bold">Check-in Details</h3>
          <button onClick={onClose} className="hover:text-white/70"><X size={18} /></button>
        </div>
        <div className="p-6 grid grid-cols-2 gap-4">
          <Info label="Guest" value={`${checkin.customer?.first_name} ${checkin.customer?.last_name}`} />
          <Info label="Phone" value={checkin.customer?.phone} />
          <Info label="Room" value={checkin.room_number} />
          <Info label="Tariff" value={`₹${checkin.tariff_per_night}`} />
          <Info label="Check-in" value={formatDateTime(checkin.checkin_datetime)} />
          <Info label="Expected Out" value={checkin.expected_checkout ? formatDateTime(checkin.expected_checkout) : "Open"} />
          {Number(checkin.late_checkout_fee) > 0 && (
            <Info label="Late Checkout Fee" value={`₹${Number(checkin.late_checkout_fee).toLocaleString("en-IN")}`} />
          )}
          {checkin.late_checkout_notes && (
            <div className="col-span-2">
              <p className="text-[10px] text-gray-400 uppercase font-bold">Late Checkout Notes</p>
              <p className="text-sm font-medium text-gray-800 whitespace-pre-line">{checkin.late_checkout_notes}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Info({ label, value }) {
  return (<div><p className="text-[10px] text-gray-400 uppercase font-bold">{label}</p><p className="text-sm font-medium text-gray-800">{value || "—"}</p></div>);
}

function InvoiceCard({ invoice, onClose, onViewDetails, onDownload }) {
  return (
    <div className="bg-green-50 border border-green-200 rounded-2xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3 animate-in slide-in-from-top duration-500">
      <div className="flex items-center gap-3">
        <div className="w-10 h-10 bg-green-500 rounded-xl flex items-center justify-center flex-shrink-0"><Download size={20} className="text-white" /></div>
        <div><p className="font-semibold text-green-800 text-sm">Checkout Complete</p><p className="text-xs text-green-600">Inv: {invoice.invoice_number} · Total: ₹{invoice.total_amount}</p></div>
      </div>
      <div className="flex gap-2 w-full sm:w-auto">
        <button onClick={onViewDetails} className="flex-1 sm:flex-none px-4 py-2 bg-white text-green-700 border border-green-200 text-xs rounded-xl">View</button>
        <button onClick={() => onDownload(invoice.checkin_id || invoice.invoice_id, invoice.invoice_number)} className="flex-1 sm:flex-none px-4 py-2 bg-green-600 text-white text-xs rounded-xl flex items-center justify-center gap-2"><Download size={12} /> PDF</button>
        <button onClick={onClose} className="text-green-600 p-2"><X size={18} /></button>
      </div>
    </div>
  );
}

function InvoiceModal({ invoice, onClose, onDownload }) {
  if (!invoice) return null;
  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[60] p-4 backdrop-blur-sm">
      <div className="bg-white rounded-3xl w-full max-w-lg shadow-2xl overflow-hidden animate-in zoom-in-95 duration-200">
        <div className="bg-navy p-6 text-white flex justify-between items-center">
          <div><h3 className="text-xl font-bold font-playfair text-gold">Invoice</h3><p className="text-xs opacity-60 mt-1">#{invoice.invoice_number}</p></div>
          <button onClick={onClose} className="hover:bg-white/10 p-2 rounded-full"><X size={20} /></button>
        </div>
        <div className="p-6 space-y-3">
          <div className="flex justify-between text-sm"><span>Room Charges</span><span className="font-semibold">₹{Number(invoice.room_charges || 0).toLocaleString('en-IN')}</span></div>
          {Number(invoice.additional_charges) > 0 && (
            <div className="flex justify-between text-sm"><span>Additional Charges</span><span className="font-semibold">₹{Number(invoice.additional_charges).toLocaleString('en-IN')}</span></div>
          )}
          {Number(invoice.gst_amount) > 0 && (
            <div className="flex justify-between text-sm"><span>GST</span><span className="font-semibold">₹{Number(invoice.gst_amount).toLocaleString('en-IN')}</span></div>
          )}
          {Number(invoice.discount) > 0 && (
            <div className="flex justify-between text-sm text-green-700"><span>Discount</span><span className="font-semibold">− ₹{Number(invoice.discount).toLocaleString('en-IN')}</span></div>
          )}
          {Number(invoice.advance_adjusted) > 0 && (
            <div className="flex justify-between text-sm text-green-700"><span>Advance Adjusted</span><span className="font-semibold">− ₹{Number(invoice.advance_adjusted).toLocaleString('en-IN')}</span></div>
          )}
          <div className="border-t pt-3 flex justify-between"><span className="text-navy font-bold text-lg">Total Payable</span><span className="text-navy font-bold text-2xl">₹{Number(invoice.total_amount || 0).toLocaleString('en-IN')}</span></div>
          <div className="flex gap-3 pt-3">
            <button onClick={onClose} className="flex-1 py-3 border rounded-2xl text-gray-600 font-bold">Done</button>
            <button onClick={() => onDownload(invoice.checkin_id || invoice.invoice_id, invoice.invoice_number)} className="flex-1 py-3 bg-navy text-white rounded-2xl font-bold flex items-center justify-center gap-2"><Download size={18} /> PDF</button>
          </div>
        </div>
      </div>
    </div>
  );
}

function InvoiceItem({ label, value, className = "" }) {
  return (<div><p className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-1">{label}</p><p className={`text-base font-semibold text-navy ${className}`}>{value}</p></div>);
}
