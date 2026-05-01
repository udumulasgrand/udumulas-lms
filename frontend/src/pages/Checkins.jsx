import { useState, useEffect, useCallback } from "react";
import { useLocation } from "react-router-dom";
import { Search, LogOut, Calendar, Clock, User, RefreshCw, Filter, Eye, AlertCircle, X, Download } from "lucide-react";
import { api } from "../services/api";
import { toast } from "react-toastify";
import CheckinModal from "../components/checkins/CheckinModal";

export default function Checkins() {
  const [checkins, setCheckins] = useState([]);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState("active"); // active, all, overdue
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [selectedCheckin, setSelectedCheckin] = useState(null);
  const [checkoutTarget, setCheckoutTarget] = useState(null);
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
    return () => clearInterval(interval);
  }, [fetchCheckins]);

  const location = useLocation();
  const [initialRoom, setInitialRoom] = useState(null);

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const roomNum = params.get("room");
    if (roomNum && !showCheckinModal) {
      console.log("Auto-opening check-in for room:", roomNum);
      api.get("/rooms/available").then(res => {
        console.log("Rooms API response:", res);
        const roomsArray = Array.isArray(res) ? res : res?.data;
        const r = (roomsArray || []).find(x => String(x.room_number) === String(roomNum));
        if (r) {
          setInitialRoom(r);
          setShowCheckinModal(true);
          // Clear the URL parameter so refreshing doesn't reopen the modal
          window.history.replaceState({}, document.title, window.location.pathname);
        } else {
          toast.info(`Room ${roomNum} is not currently available for check-in.`);
        }
      }).catch(err => {
        console.error("Failed to fetch room for auto-checkin", err);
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
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-playfair text-2xl font-bold text-navy">Check-ins</h1>
          <p className="text-sm text-gray-500 mt-0.5">{total} records found</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={fetchCheckins}
            className="flex items-center gap-2 px-3 py-2 text-sm border border-gray-200 rounded-xl text-gray-600 hover:bg-gray-50 transition-colors"
          >
            <RefreshCw size={14} /> Refresh
          </button>
          <button
            onClick={() => setShowCheckinModal(true)}
            className="btn-gold flex items-center gap-2"
          >
            + New Check-in
          </button>
        </div>
      </div>

      {/* Invoice Preview */}
      {invoiceData && (
        <InvoiceCard 
          invoice={invoiceData} 
          onClose={() => setInvoiceData(null)} 
          onViewDetails={() => setShowInvoiceModal(true)}
          onDownload={handleDownloadPDF}
        />
      )}

      {/* Invoice Modal */}
      {showInvoiceModal && invoiceData && (
        <InvoiceModal 
          invoice={invoiceData} 
          onClose={() => setShowInvoiceModal(false)}
          onDownload={handleDownloadPDF}
        />
      )}

      {/* Tabs + Search */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4">
        <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
          <div className="flex gap-1 bg-gray-100 rounded-xl p-1">
            {[
              { key: "active", label: "Active" },
              { key: "overdue", label: "Overdue" },
              { key: "all", label: "All Records" },
            ].map(t => (
              <button
                key={t.key}
                onClick={() => { setTab(t.key); setPage(1); }}
                className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
                  tab === t.key
                    ? "bg-white text-navy shadow-sm"
                    : "text-gray-600 hover:text-gray-800"
                }`}
              >
                {t.label}
                {t.key === "overdue" && (
                  <span className="ml-1.5 bg-red-500 text-white text-xs rounded-full px-1.5 py-0.5">!</span>
                )}
              </button>
            ))}
          </div>
          <div className="relative w-full sm:w-64">
            <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              placeholder="Search name, room, phone..."
              value={search}
              onChange={e => { setSearch(e.target.value); setPage(1); }}
              className="w-full pl-9 pr-4 py-2 text-sm border border-gray-200 rounded-xl focus:outline-none focus:border-gold"
            />
          </div>
        </div>
      </div>

      {/* Table */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-100">
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Guest</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Room</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Check-in</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Expected Out</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Nights</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Tariff</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Advance</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Status</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {loading ? (
                Array(6).fill(0).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    {Array(9).fill(0).map((_, j) => (
                      <td key={j} className="px-6 py-4"><div className="h-4 bg-gray-100 rounded" /></td>
                    ))}
                  </tr>
                ))
              ) : checkins.length === 0 ? (
                <tr>
                  <td colSpan={9} className="px-6 py-12 text-center text-gray-400">
                    <AlertCircle size={32} className="mx-auto mb-2 opacity-40" />
                    <p className="text-sm">No check-ins found</p>
                  </td>
                </tr>
              ) : (
                checkins.map(c => {
                  const nights = Math.max(1, Math.ceil(
                    (new Date() - new Date(c.checkin_datetime)) / 86400000
                  ));
                  const isOverdue = c.expected_checkout && new Date(c.expected_checkout) < new Date() && c.status === "active";

                  return (
                    <tr key={c.checkin_id} className="hover:bg-gray-50 transition-colors group">
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-3">
                          <div className="w-8 h-8 bg-navy/10 rounded-full flex items-center justify-center text-navy text-xs font-bold">
                            {c.customer?.first_name?.[0]}{c.customer?.last_name?.[0]}
                          </div>
                          <div>
                            <p className="text-sm font-medium text-gray-900">{c.customer?.first_name} {c.customer?.last_name}</p>
                            <p className="text-xs text-gray-400">{c.customer?.phone}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-6 py-4">
                        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 bg-navy/10 text-navy text-sm font-bold rounded-lg">
                          {c.room_number}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-600">
                        {new Date(c.checkin_datetime).toLocaleDateString("en-IN")}
                      </td>
                      <td className="px-6 py-4">
                        <span className={`text-sm ${isOverdue ? "text-red-600 font-semibold" : "text-gray-600"}`}>
                          {c.expected_checkout
                            ? new Date(c.expected_checkout).toLocaleDateString("en-IN")
                            : "—"}
                          {isOverdue && <span className="ml-1 text-xs bg-red-100 text-red-600 px-1.5 py-0.5 rounded-full">Overdue</span>}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-600">
                        {c.status === "active" ? nights : (c.nights || "—")}
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-600">
                        ₹{c.tariff_per_night?.toLocaleString("en-IN")}
                      </td>
                      <td className="px-6 py-4 text-sm font-medium text-green-600">
                        ₹{c.deposit_amount?.toLocaleString("en-IN")}
                      </td>
                      <td className="px-6 py-4">
                        <StatusBadge status={c.status} isOverdue={isOverdue} />
                      </td>
                      <td className="px-6 py-4">
                        <div className="flex items-center gap-2 opacity-0 group-hover:opacity-100 transition-opacity">
                          <button
                            onClick={() => setSelectedCheckin(c)}
                            className="p-1.5 text-gray-400 hover:text-navy hover:bg-navy/10 rounded-lg transition-colors"
                            title="View Details"
                          >
                            <Eye size={14} />
                          </button>
                          {c.status === "active" && (
                            <button
                              onClick={() => setCheckoutTarget(c)}
                              className="flex items-center gap-1 px-3 py-1.5 bg-red-50 text-red-600 hover:bg-red-100 rounded-lg text-xs font-medium transition-colors"
                            >
                              <LogOut size={12} /> Checkout
                            </button>
                          )}
                          {c.invoice_number && (
                            <button
                              onClick={() => window.open(`/api/checkins/${c.checkin_id}/invoice/pdf`, "_blank")}
                              className="p-1.5 text-gray-400 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors"
                              title="Download Invoice"
                            >
                              <Download size={14} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="px-6 py-4 border-t border-gray-100 flex items-center justify-between">
            <p className="text-xs text-gray-500">
              Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, total)} of {total}
            </p>
            <div className="flex gap-2">
              <button
                disabled={page === 1}
                onClick={() => setPage(p => p - 1)}
                className="px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
              >
                Previous
              </button>
              {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                const p = page <= 3 ? i + 1 : page - 2 + i;
                if (p > totalPages) return null;
                return (
                  <button
                    key={p}
                    onClick={() => setPage(p)}
                    className={`px-3 py-1.5 text-xs rounded-lg ${
                      p === page ? "bg-navy text-white" : "border border-gray-200 hover:bg-gray-50"
                    }`}
                  >
                    {p}
                  </button>
                );
              })}
              <button
                disabled={page === totalPages}
                onClick={() => setPage(p => p + 1)}
                className="px-3 py-1.5 text-xs border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Checkout Confirm Modal */}
      {checkoutTarget && (
        <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-2xl">
            <div className="text-center mb-5">
              <div className="w-14 h-14 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-3">
                <LogOut size={24} className="text-red-600" />
              </div>
              <h3 className="font-playfair text-lg font-bold text-gray-900">Confirm Checkout</h3>
              <p className="text-sm text-gray-500 mt-1">
                Checkout <strong>{checkoutTarget.customer?.first_name} {checkoutTarget.customer?.last_name}</strong> from Room <strong>{checkoutTarget.room_number}</strong>?
              </p>
            </div>
            <div className="space-y-4 mb-6">
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-[10px] font-bold text-gray-400 uppercase">Addl. Charges (₹)</label>
                  <input
                    type="number"
                    className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-lg text-sm"
                    value={checkoutData.additional_charges}
                    onChange={e => setCheckoutData({ ...checkoutData, additional_charges: parseFloat(e.target.value) || 0 })}
                  />
                </div>
                <div>
                  <label className="text-[10px] font-bold text-gray-400 uppercase">Discount (₹)</label>
                  <input
                    type="number"
                    className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-lg text-sm"
                    value={checkoutData.discount}
                    onChange={e => setCheckoutData({ ...checkoutData, discount: parseFloat(e.target.value) || 0 })}
                  />
                </div>
              </div>
              <div>
                <label className="text-[10px] font-bold text-gray-400 uppercase">Payment Method</label>
                <select
                  className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-lg text-sm"
                  value={checkoutData.payment_mode}
                  onChange={e => setCheckoutData({ ...checkoutData, payment_mode: e.target.value })}
                >
                  <option value="cash">Cash</option>
                  <option value="card">Card</option>
                  <option value="upi">UPI / PhonePe</option>
                  <option value="online">Online Transfer</option>
                </select>
              </div>
            </div>

            <div className="flex gap-3">
              <button
                onClick={() => setCheckoutTarget(null)}
                className="flex-1 py-2.5 border border-gray-200 rounded-xl text-gray-700 text-sm hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleCheckout}
                disabled={checkingOut}
                className="flex-1 py-2.5 bg-red-600 text-white rounded-xl text-sm font-semibold hover:bg-red-700 transition-colors disabled:opacity-60"
              >
                {checkingOut ? "Processing..." : "Confirm Checkout"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {selectedCheckin && (
        <CheckinDetailModal checkin={selectedCheckin} onClose={() => setSelectedCheckin(null)} />
      )}

      {/* New Checkin Modal */}
      {showCheckinModal && (
        <CheckinModal
          room={initialRoom}
          onClose={() => { setShowCheckinModal(false); setInitialRoom(null); }}
          onSuccess={() => { setShowCheckinModal(false); setInitialRoom(null); fetchCheckins(); }}
        />
      )}
    </div>
  );
}

function StatusBadge({ status, isOverdue }) {
  const map = {
    active: "bg-green-100 text-green-700",
    checked_out: "bg-gray-100 text-gray-600",
    cancelled: "bg-red-100 text-red-600",
  };
  return (
    <span className={`text-xs px-2.5 py-1 rounded-full font-medium ${
      isOverdue ? "bg-red-100 text-red-700" : map[status] || "bg-gray-100 text-gray-600"
    }`}>
      {isOverdue ? "Overdue" : status === "active" ? "Active" : status === "checked_out" ? "Checked Out" : "Cancelled"}
    </span>
  );
}

function CheckinDetailModal({ checkin, onClose }) {
  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl w-full max-w-md shadow-2xl overflow-hidden">
        <div className="bg-navy text-white px-6 py-4 flex items-center justify-between">
          <h3 className="font-playfair text-lg font-bold">Check-in Details</h3>
          <button onClick={onClose} className="text-white/70 hover:text-white"><X size={18} /></button>
        </div>
        <div className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <Info label="Guest" value={`${checkin.customer?.first_name} ${checkin.customer?.last_name}`} />
            <Info label="Phone" value={checkin.customer?.phone} />
            <Info label="Room" value={checkin.room_number} />
            <Info label="Room Type" value={checkin.room_type} />
            <Info label="Check-in" value={new Date(checkin.checkin_datetime).toLocaleString("en-IN")} />
            <Info label="Expected Out" value={checkin.expected_checkout ? new Date(checkin.expected_checkout).toLocaleDateString("en-IN") : "Open"} />
            <Info label="Tariff" value={`₹${checkin.tariff_per_night?.toLocaleString("en-IN")}/night`} />
            <Info label="Adults / Children" value={`${checkin.adults || 1} / ${checkin.children || 0}`} />
            <Info label="SMS Alert" value={checkin.sms_alert_preference === "yes" ? "Enabled" : "Disabled"} />
            <Info label="Invoice" value={checkin.invoice_number || "Pending"} />
          </div>
          {checkin.special_requests && (
            <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl">
              <p className="text-xs text-amber-700 font-medium">Special Requests</p>
              <p className="text-sm text-amber-800 mt-0.5">{checkin.special_requests}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Info({ label, value }) {
  return (
    <div>
      <p className="text-xs text-gray-400">{label}</p>
      <p className="text-sm font-medium text-gray-800">{value || "—"}</p>
    </div>
  );
}

function InvoiceCard({ invoice, onClose, onViewDetails, onDownload }) {
  return (
    <div className="bg-green-50 border border-green-200 rounded-2xl p-5 flex items-center justify-between animate-in slide-in-from-top duration-500">
      <div className="flex items-center gap-4">
        <div className="w-12 h-12 bg-green-500 rounded-xl flex items-center justify-center">
          <Download size={20} className="text-white" />
        </div>
        <div>
          <p className="font-semibold text-green-800">Checkout Complete — Invoice Generated</p>
          <p className="text-sm text-green-600">Invoice No: <strong>{invoice.invoice_number}</strong> · Total: <strong>₹{invoice.total_amount?.toLocaleString("en-IN")}</strong></p>
        </div>
      </div>
      <div className="flex items-center gap-2">
        <button 
          onClick={onViewDetails}
          className="px-4 py-2 bg-white text-green-700 border border-green-200 text-sm rounded-xl hover:bg-green-100 transition-colors"
        >
          View Details
        </button>
        <button
          onClick={() => onDownload(invoice.checkin_id || invoice.invoice_id, invoice.invoice_number)}
          className="px-4 py-2 bg-green-600 text-white text-sm rounded-xl hover:bg-green-700 transition-colors flex items-center gap-2"
        >
          <Download size={14} /> Download PDF
        </button>
        <button onClick={onClose} className="text-green-600 hover:text-green-800 ml-2"><X size={18} /></button>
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
          <div>
            <h3 className="text-xl font-bold font-playfair text-gold">Invoice Details</h3>
            <p className="text-xs opacity-60 mt-1">Invoice #{invoice.invoice_number}</p>
          </div>
          <button onClick={onClose} className="hover:bg-white/10 p-2 rounded-full transition-colors">
            <X size={20} />
          </button>
        </div>

        <div className="p-8 space-y-6">
          <div className="grid grid-cols-2 gap-8">
            <InvoiceItem label="Stay Duration" value={`${invoice.nights} Night(s)`} />
            <InvoiceItem label="Payment Mode" value={invoice.payment_mode} className="capitalize" />
          </div>

          <div className="border-t border-gray-100 pt-6 space-y-3">
            <div className="flex justify-between text-sm">
              <span className="text-gray-500">Room Charges</span>
              <span className="font-semibold">₹{invoice.room_charges?.toLocaleString("en-IN")}</span>
            </div>
            {invoice.additional_charges > 0 && (
              <div className="flex justify-between text-sm">
                <span className="text-gray-500">Additional Charges</span>
                <span className="font-semibold text-orange-600">+₹{invoice.additional_charges?.toLocaleString("en-IN")}</span>
              </div>
            )}
            {invoice.gst_amount > 0 && (
              <div className="flex justify-between text-sm">
                <span className="text-gray-500">GST ({((invoice.gst_amount / (invoice.room_charges + (invoice.additional_charges || 0))) * 100).toFixed(0)}%)</span>
                <span className="font-semibold">₹{invoice.gst_amount?.toLocaleString("en-IN")}</span>
              </div>
            )}
            {invoice.discount > 0 && (
              <div className="flex justify-between text-sm">
                <span className="text-gray-500">Discount</span>
                <span className="font-semibold text-green-600">-₹{invoice.discount?.toLocaleString("en-IN")}</span>
              </div>
            )}
            <div className="border-t border-gray-100 mt-4 pt-4 flex justify-between">
              <span className="text-navy font-bold text-lg">Total Amount</span>
              <span className="text-navy font-bold text-2xl">₹{invoice.total_amount?.toLocaleString("en-IN")}</span>
            </div>
            <div className="flex justify-between text-xs text-gray-400 mt-2 italic">
              <span>Includes deposit paid: ₹{invoice.deposit_paid?.toLocaleString("en-IN")}</span>
            </div>
          </div>

          <div className="flex gap-3 pt-4">
            <button
              onClick={onClose}
              className="flex-1 py-3 px-4 border border-gray-200 rounded-2xl text-gray-600 font-bold hover:bg-gray-50 transition-all"
            >
              Done
            </button>
            <button
              onClick={() => onDownload(invoice.checkin_id || invoice.invoice_id, invoice.invoice_number)}
              className="flex-1 py-3 px-4 bg-navy text-white text-center rounded-2xl font-bold flex items-center justify-center gap-2 hover:bg-navy-dark transition-all"
            >
              <Download size={18} /> Download PDF
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function InvoiceItem({ label, value, className = "" }) {
  return (
    <div>
      <p className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-1">{label}</p>
      <p className={`text-base font-semibold text-navy ${className}`}>{value}</p>
    </div>
  );
}
