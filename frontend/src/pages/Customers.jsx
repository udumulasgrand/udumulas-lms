import { useState, useEffect, useCallback } from "react";
import { Search, User, Star, Ban, Phone, MapPin, Calendar, ChevronRight, X, Shield, AlertTriangle, Eye, RefreshCw, Edit2, LogOut } from "lucide-react";
import { api, customersAPI } from "../services/api";
import { toast } from "react-toastify";
import { useAuth } from "../context/AuthContext";
import { formatDateTime, formatDate } from "../utils/datetime";

import AddCustomerModal from "../components/customers/AddCustomerModal";

export default function Customers() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [customers, setCustomers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("all"); // all, staying, vip, blacklisted
  const [selected, setSelected] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [showEdit, setShowEdit] = useState(false);
  const [showAdd, setShowAdd] = useState(false);
  const [checkoutTarget, setCheckoutTarget] = useState(null);
  const [checkingOut, setCheckingOut] = useState(false);
  const [checkoutData, setCheckoutData] = useState({
    additional_charges: 0,
    discount: 0,
    payment_mode: "cash",
    deposit_refunded: 0
  });
  const pageSize = 20;
  const [isDesktop, setIsDesktop] = useState(window.innerWidth >= 1024);

  useEffect(() => {
    const handleResize = () => setIsDesktop(window.innerWidth >= 1024);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  const fetchCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page, page_size: pageSize, search });
      if (filter === "vip") params.set("is_vip", "true");
      if (filter === "blacklisted") params.set("blacklisted", "true");
      if (filter === "staying") params.set("staying", "true");
      const data = await api.get(`/customers?${params}`);
      setCustomers(data.data || []);
      setTotal(data.total || 0);
    } catch {
      toast.error("Failed to load customers");
    } finally {
      setLoading(false);
    }
  }, [page, search, filter]);

  useEffect(() => { fetchCustomers(); }, [fetchCustomers]);

  const fetchHistory = async (customerId) => {
    setHistoryLoading(true);
    try {
      const data = await api.get(`/customers/${customerId}/history`);
      setHistory(data);
    } catch {
      toast.error("Failed to load stay history");
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleSelect = (customer) => {
    setSelected(customer);
    fetchHistory(customer.customer_id);
  };

  const handleToggleVIP = async () => {
    if (!isAdmin) return;
    setActionLoading(true);
    try {
      const updated = await api.patch(`/customers/${selected.customer_id}/vip`, { is_vip: !selected.is_vip });
      setSelected(updated);
      setCustomers(prev => prev.map(c => c.customer_id === updated.customer_id ? updated : c));
      toast.success(`${updated.first_name} ${updated.is_vip ? "marked as VIP ⭐" : "removed from VIP"}`);
    } catch {
      toast.error("Action failed");
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleBlacklist = async (reason = "") => {
    if (!isAdmin) return;
    setActionLoading(true);
    try {
      const updated = await api.patch(`/customers/${selected.customer_id}/blacklist`, {
        is_blacklisted: !selected.blacklisted,
        blacklist_reason: reason,
      });
      setSelected(updated);
      setCustomers(prev => prev.map(c => c.customer_id === updated.customer_id ? updated : c));
      toast.success(`${updated.first_name} ${updated.blacklisted ? "blacklisted 🚫" : "removed from blacklist"}`);
    } catch {
      toast.error("Action failed");
    } finally {
      setActionLoading(false);
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="flex flex-col lg:flex-row h-full gap-4" style={{ height: "calc(100vh - 80px)" }}>
      {/* Left Panel */}
      <div className={`${selected && !isDesktop ? 'hidden' : 'flex'} w-full lg:w-96 flex-col bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden flex-shrink-0`}>
        {/* Search & Filter */}
        <div className="p-4 border-b border-gray-100 space-y-3">
          <div className="flex items-center justify-between mb-1">
            <h3 className="font-playfair font-bold text-navy">Guests</h3>
            <button 
              onClick={() => setShowAdd(true)}
              className="bg-gold text-navy text-[10px] font-bold px-2 py-1 rounded-lg hover:bg-gold/90 transition-colors flex items-center gap-1"
            >
              + NEW CUSTOMER
            </button>
          </div>
          <div className="relative">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              placeholder="Search by name, phone, city..."
              value={search}
              onChange={e => { setSearch(e.target.value); setPage(1); }}
              className="w-full pl-9 pr-4 py-2 text-sm border border-gray-200 rounded-lg focus:outline-none focus:border-gold"
            />
            {search && (
              <button onClick={() => { setSearch(""); setPage(1); }} className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600">
                <X size={14} />
              </button>
            )}
          </div>
          <div className="flex gap-1 overflow-x-auto no-scrollbar">
            {[["all", "All"], ["staying", "Staying"], ["vip", "VIP"], ["blacklisted", "Blacklisted"]].map(([val, label]) => (
              <button
                key={val}
                onClick={() => { setFilter(val); setPage(1); }}
                className={`flex-1 py-1.5 px-3 whitespace-nowrap text-xs font-medium rounded-lg transition-colors ${
                  filter === val ? "bg-navy text-white" : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="flex items-center justify-between text-xs text-gray-500">
            <span>{total} customers found</span>
            <button onClick={fetchCustomers} className="flex items-center gap-1 hover:text-navy">
              <RefreshCw size={12} /> Refresh
            </button>
          </div>
        </div>


        {/* Customer List */}
        <div className="flex-1 overflow-y-auto divide-y divide-gray-50">
          {loading ? (
            Array(6).fill(0).map((_, i) => (
              <div key={i} className="p-4 animate-pulse">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 bg-gray-200 rounded-full" />
                  <div className="flex-1 space-y-1.5">
                    <div className="h-3 bg-gray-200 rounded w-3/4" />
                    <div className="h-2.5 bg-gray-100 rounded w-1/2" />
                  </div>
                </div>
              </div>
            ))
          ) : customers.length === 0 ? (
            <div className="p-8 text-center text-gray-400">
              <User size={32} className="mx-auto mb-2 opacity-40" />
              <p className="text-sm">No customers found</p>
            </div>
          ) : (
            customers.map(c => (
              <button
                key={c.customer_id}
                onClick={() => handleSelect(c)}
                className={`w-full p-4 text-left flex items-center gap-3 hover:bg-gray-50 transition-colors ${
                  selected?.customer_id === c.customer_id ? "bg-blue-50 border-l-2 border-l-navy" : ""
                }`}
              >
                <div className={`w-10 h-10 rounded-full flex items-center justify-center text-white text-sm font-bold flex-shrink-0 ${
                  c.blacklisted ? "bg-red-500" : c.is_vip ? "bg-gold" : "bg-navy"
                }`}>
                  {c.first_name?.[0]}{c.last_name?.[0]}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-1 min-w-0">
                    <p className="text-sm font-semibold text-gray-900 truncate">{c.first_name} {c.last_name}</p>
                    {c.current_stay && <span className="w-2 h-2 bg-green-500 rounded-full flex-shrink-0 animate-pulse" title="Currently Staying" />}
                    {c.is_vip && <Star size={12} className="text-gold fill-gold flex-shrink-0" />}
                    {c.blacklisted && <Ban size={12} className="text-red-500 flex-shrink-0" />}
                  </div>
                  <p className="text-xs text-gray-500">{c.phone}</p>
                  <p className="text-xs text-gray-400">{c.total_visits || 0} stays · {c.city || "—"}</p>
                </div>
                <ChevronRight size={14} className="text-gray-300" />
              </button>
            ))
          )}
        </div>

        {/* Pagination */}
        {totalPages > 1 && (
          <div className="p-3 border-t border-gray-100 flex items-center justify-between">
            <button
              disabled={page === 1}
              onClick={() => setPage(p => p - 1)}
              className="text-xs px-3 py-1.5 border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
            >
              Prev
            </button>
            <span className="text-xs text-gray-500">Page {page} of {totalPages}</span>
            <button
              disabled={page === totalPages}
              onClick={() => setPage(p => p + 1)}
              className="text-xs px-3 py-1.5 border border-gray-200 rounded-lg disabled:opacity-40 hover:bg-gray-50"
            >
              Next
            </button>
          </div>
        )}
      </div>

      {/* Right Panel — Customer Detail */}
      <div className={`${!selected && !isDesktop ? 'hidden' : ''} flex-1 overflow-y-auto`}>
        {!selected ? (
          <div className="h-full flex items-center justify-center text-gray-400">
            <div className="text-center">
              <Eye size={48} className="mx-auto mb-3 opacity-30" />
              <p className="text-lg font-medium">Select a customer to view profile</p>
              <p className="text-sm mt-1">Search by name or phone number on the left</p>
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            {/* Mobile back button */}
            {!isDesktop && (
              <button
                onClick={() => setSelected(null)}
                className="flex items-center gap-2 text-sm text-navy font-medium hover:text-gold transition-colors mb-2"
              >
                ← Back to list
              </button>
            )}
            {/* Profile Card */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
              <div className="bg-gradient-to-r from-navy to-navy/80 p-6 text-white">
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-4">
                    <div className={`w-16 h-16 rounded-2xl flex items-center justify-center text-2xl font-bold text-white ${
                      selected.blacklisted ? "bg-red-500" : selected.is_vip ? "bg-gold" : "bg-white/20"
                    }`}>
                      {selected.first_name?.[0]}{selected.last_name?.[0]}
                    </div>
                    <div>
                      <h2 className="font-playfair text-2xl font-bold">
                        {selected.first_name} {selected.last_name}
                      </h2>
                      <div className="flex items-center gap-2 mt-1">
                        {selected.is_vip && (
                          <span className="flex items-center gap-1 bg-gold text-navy text-xs font-bold px-2 py-0.5 rounded-full">
                            <Star size={10} className="fill-navy" /> VIP Guest
                          </span>
                        )}
                        {selected.blacklisted && (
                          <span className="flex items-center gap-1 bg-red-500 text-white text-xs font-bold px-2 py-0.5 rounded-full">
                            <Ban size={10} /> Blacklisted
                          </span>
                        )}
                        {!selected.is_vip && !selected.is_blacklisted && (
                          <span className="text-white/60 text-xs">Regular Guest</span>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="text-right">
                    <p className="text-3xl font-playfair text-white font-bold">{selected.total_visits || 0}</p>
                    <p className="text-xs text-white/60">Total Stays</p>
                  </div>
                </div>
              </div>

              {/* Live Stay Card — Appears only if guest is currently in-house */}
              {selected.current_stay && (
                <div className="mx-6 mt-4 p-5 bg-green-50 border border-green-200 rounded-2xl flex items-center justify-between animate-in fade-in slide-in-from-top-2 duration-500">
                  <div className="flex items-center gap-5">
                    <div className="w-14 h-14 bg-green-600 rounded-2xl flex flex-col items-center justify-center text-white shadow-lg shadow-green-100">
                      <span className="text-[10px] font-bold uppercase opacity-80">Room</span>
                      <span className="text-xl font-bold">{selected.current_stay.room_number}</span>
                    </div>
                    <div>
                      <p className="text-xs font-bold text-green-700 uppercase tracking-wider">Currently Occupying</p>
                      <p className="text-sm text-green-800 font-medium">
                        Checked in on {formatDateTime(selected.current_stay.checkin_datetime)}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => setCheckoutTarget({ ...selected.current_stay, customer: selected })}
                    className="px-6 py-3 bg-red-600 text-white rounded-xl font-bold hover:bg-red-700 transition-all shadow-lg shadow-red-100 flex items-center gap-2 hover:scale-105 active:scale-95"
                  >
                    <LogOut size={18} /> Checkout Now
                  </button>
                </div>
              )}

              <div className="p-4 sm:p-6 grid grid-cols-2 sm:grid-cols-3 gap-4">
                <DetailItem icon={<Phone size={14} />} label="Phone" value={selected.phone} />
                <DetailItem icon={<User size={14} />} label="ID Type" value={selected.id_type || "—"} />
                <DetailItem icon={<Shield size={14} />} label="ID Number" value={selected.id_number || "—"} />
                <DetailItem icon={<MapPin size={14} />} label="City" value={selected.city || "—"} />
                <DetailItem icon={<MapPin size={14} />} label="State" value={selected.state || "—"} />
                <DetailItem icon={<Calendar size={14} />} label="First Visit" value={selected.created_at ? formatDate(selected.created_at) : "—"} />
              </div>

              {selected.blacklisted && selected.blacklist_reason && (
                <div className="mx-6 mb-4 p-3 bg-red-50 border border-red-200 rounded-xl flex items-start gap-2">
                  <AlertTriangle size={14} className="text-red-500 mt-0.5 flex-shrink-0" />
                  <div>
                    <p className="text-xs font-semibold text-red-700">Blacklist Reason</p>
                    <p className="text-xs text-red-600">{selected.blacklist_reason}</p>
                  </div>
                </div>
              )}

              {/* Admin Actions */}
              {isAdmin && (
                <div className="px-6 pb-6 flex gap-3 flex-wrap">
                  <button
                    onClick={() => setShowEdit(true)}
                    className="flex items-center gap-2 px-4 py-2 bg-white text-navy border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50 transition-colors"
                  >
                    <Edit2 size={14} /> Edit Guest
                  </button>
                  <button
                    onClick={handleToggleVIP}
                    disabled={actionLoading || selected.blacklisted}
                    className={`flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-colors disabled:opacity-50 ${
                      selected.is_vip
                        ? "bg-gold/20 text-gold hover:bg-gold/30"
                        : "bg-gray-100 text-gray-700 hover:bg-gray-200"
                    }`}
                  >
                    <Star size={14} className={selected.is_vip ? "fill-gold text-gold" : ""} />
                    {selected.is_vip ? "Remove VIP" : "Mark as VIP"}
                  </button>
                  <BlacklistButton
                    customer={selected}
                    onToggle={handleToggleBlacklist}
                    loading={actionLoading}
                  />
                </div>
              )}
            </div>

            {/* Stay History */}
            <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
              <h3 className="font-playfair text-lg font-semibold text-navy mb-4">Stay History</h3>
              {historyLoading ? (
                <div className="space-y-3">
                  {Array(3).fill(0).map((_, i) => (
                    <div key={i} className="h-16 bg-gray-100 rounded-xl animate-pulse" />
                  ))}
                </div>
              ) : history.length === 0 ? (
                <p className="text-gray-400 text-sm text-center py-4">No stay history found</p>
              ) : (
                <div className="space-y-3">
                  {history.map(stay => (
                    <div key={stay.checkin_id} className="flex items-center justify-between p-4 bg-gray-50 rounded-xl">
                      <div className="flex items-center gap-4">
                        <div className="text-center">
                          <p className="text-lg font-bold text-navy">{stay.room_number}</p>
                          <p className="text-xs text-gray-500">Room</p>
                        </div>
                        <div>
                          <p className="text-sm font-medium text-gray-800">
                            {formatDateTime(stay.checkin_datetime)} →{" "}
                            {stay.actual_checkout
                              ? formatDateTime(stay.actual_checkout)
                              : (stay.expected_checkout
                                  ? `${formatDateTime(stay.expected_checkout)} (expected)`
                                  : "Ongoing")}
                          </p>
                          <p className="text-xs text-gray-500">{stay.nights} night(s) · ₹{stay.tariff_per_night}/night</p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="text-sm font-bold text-green-600">
                          {stay.total_amount ? `₹${stay.total_amount.toLocaleString("en-IN")}` : "—"}
                        </p>
                        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
                          stay.status === "active"
                            ? "bg-green-100 text-green-700"
                            : "bg-gray-100 text-gray-600"
                        }`}>
                          {stay.status === "active" ? "Staying" : "Checked Out"}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {showEdit && selected && (
        <EditCustomerModal
          customer={selected}
          onClose={() => setShowEdit(false)}
          onSuccess={(updated) => {
            setSelected(updated);
            setCustomers(prev => prev.map(c => c.customer_id === updated.customer_id ? updated : c));
            setShowEdit(false);
          }}
        />
      )}

      {/* Checkout Modal */}
      {checkoutTarget && (
        <CheckoutModal
          target={checkoutTarget}
          data={checkoutData}
          setData={setCheckoutData}
          loading={checkingOut}
          onClose={() => setCheckoutTarget(null)}
          onConfirm={async () => {
            setCheckingOut(true);
            try {
              await api.put(`/checkins/${checkoutTarget.checkin_id}/checkout`, checkoutData);
              toast.success("Checkout successful!");
              setCheckoutTarget(null);
              fetchCustomers(); // Refresh list to update stay status
              if (selected) handleSelect(selected); // Refresh detail
            } catch (err) {
              toast.error(err.message || "Checkout failed");
            } finally {
              setCheckingOut(false);
            }
          }}
        />
      )}

      {showAdd && (
        <AddCustomerModal
          onClose={() => setShowAdd(false)}
          onSuccess={() => {
            setShowAdd(false);
            fetchCustomers();
          }}
        />
      )}
    </div>
  );
}

function DetailItem({ icon, label, value }) {
  return (
    <div className="flex items-start gap-2">
      <span className="text-gold mt-0.5">{icon}</span>
      <div>
        <p className="text-xs text-gray-400">{label}</p>
        <p className="text-sm font-medium text-gray-800">{value}</p>
      </div>
    </div>
  );
}

function BlacklistButton({ customer, onToggle, loading }) {
  const [showReason, setShowReason] = useState(false);
  const [reason, setReason] = useState("");

  if (customer.blacklisted) {
    return (
      <button
        onClick={() => onToggle("")}
        disabled={loading}
        className="flex items-center gap-2 px-4 py-2 bg-green-50 text-green-700 hover:bg-green-100 rounded-xl text-sm font-medium transition-colors disabled:opacity-50"
      >
        <Ban size={14} />
        Remove Blacklist
      </button>
    );
  }

  if (showReason) {
    return (
      <div className="flex items-center gap-2 flex-1">
        <input
          autoFocus
          type="text"
          placeholder="Enter reason for blacklisting..."
          value={reason}
          onChange={e => setReason(e.target.value)}
          className="flex-1 text-sm px-3 py-2 border border-red-300 rounded-xl focus:outline-none focus:border-red-500"
        />
        <button
          onClick={() => { onToggle(reason); setShowReason(false); setReason(""); }}
          disabled={loading}
          className="px-3 py-2 bg-red-600 text-white rounded-xl text-sm font-medium hover:bg-red-700 transition-colors disabled:opacity-50"
        >
          Confirm
        </button>
        <button
          onClick={() => setShowReason(false)}
          className="px-3 py-2 bg-gray-100 text-gray-600 rounded-xl text-sm hover:bg-gray-200 transition-colors"
        >
          Cancel
        </button>
      </div>
    );
  }

  return (
    <button
      onClick={() => setShowReason(true)}
      disabled={loading}
      className="flex items-center gap-2 px-4 py-2 bg-red-50 text-red-700 hover:bg-red-100 rounded-xl text-sm font-medium transition-colors disabled:opacity-50"
    >
      <Ban size={14} />
      Blacklist
    </button>
  );
}

function EditCustomerModal({ customer, onClose, onSuccess }) {
  // Critical / ID-document fields are LOCKED once the guest has any check-in
  // record on file. Reception staff can only update contact-info fields
  // (email, address). Admin overrides could unlock these via a dedicated
  // back-office screen — out of scope here.
  const hasCheckedInBefore =
    Boolean(customer.current_stay) || (customer.total_visits || 0) > 0;

  const [form, setForm] = useState({
    first_name: customer.first_name,
    last_name: customer.last_name,
    phone: customer.phone,
    email: customer.email || "",
    nationality: customer.nationality || "Indian",
    gender: customer.gender || "",
    address: customer.address || "",
  });
  const [step, setStep] = useState('form');
  const [loading, setLoading] = useState(false);
  const [showCloseConfirm, setShowCloseConfirm] = useState(false);

  // Track what actually changed compared to the original record so we can
  // (a) ask before discarding edits and (b) only PUT the edited fields.
  const dirty = (
    form.first_name !== customer.first_name ||
    form.last_name !== customer.last_name ||
    form.phone !== customer.phone ||
    form.email !== (customer.email || "") ||
    form.nationality !== (customer.nationality || "Indian") ||
    form.gender !== (customer.gender || "") ||
    form.address !== (customer.address || "")
  );

  const attemptClose = () => {
    if (loading) return;
    if (dirty || step === 'preview') {
      setShowCloseConfirm(true);
    } else {
      onClose();
    }
  };

  // ESC closes the modal (asks if there are unsaved edits).
  useEffect(() => {
    const handler = (e) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        attemptClose();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dirty, loading, step]);

  const handleReview = (e) => {
    e.preventDefault();
    setStep('preview');
  };

  const processSubmit = async () => {
    setLoading(true);
    try {
      // Only send fields that are actually editable for this guest.
      const payload = hasCheckedInBefore
        ? { email: form.email, address: form.address }
        : { ...form, gender: form.gender === "" ? null : form.gender };
      await customersAPI.update(customer.customer_id, payload);
      toast.success("Guest details updated");
      onSuccess({ ...customer, ...payload });
    } catch {
      toast.error("Update failed");
    } finally {
      setLoading(false);
    }
  };

  // Helper to render a locked / editable input row consistently.
  const lockedNote = (
    <span className="ml-2 inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">
      <Shield size={9} /> Locked
    </span>
  );

  return (
    <div
      className="fixed inset-0 bg-black/60 flex items-center justify-center z-[60] p-4"
      onClick={(e) => e.target === e.currentTarget && attemptClose()}
    >
      <div className="bg-white rounded-2xl w-full max-w-md shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        {/* Sticky header so the close button is always reachable. */}
        <div className="bg-navy text-white px-6 py-4 flex items-center justify-between flex-shrink-0">
          <h3 className="font-playfair text-lg font-bold">
            {step === 'form' ? 'Edit Guest Details' : 'Review Changes'}
          </h3>
          <button
            type="button"
            onClick={attemptClose}
            aria-label="Close"
            title="Close (Esc)"
            className="text-white/70 hover:text-white hover:bg-white/10 rounded-full p-1.5 transition-colors"
          >
            <X size={18} />
          </button>
        </div>

        <div className="overflow-y-auto flex-1">
        {step === 'form' ? (
        <form onSubmit={handleReview} className="p-6 space-y-4">
          {hasCheckedInBefore && (
            <div className="bg-amber-50 border border-amber-200 rounded-xl p-3 flex items-start gap-2">
              <AlertTriangle size={16} className="text-amber-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="text-xs font-bold text-amber-800">
                  Guest has check-in records on file
                </p>
                <p className="text-[11px] text-amber-700 mt-0.5">
                  Identity fields (name, phone, gender, nationality) are locked to keep
                  them in sync with past invoices. You may
                  still update contact details (email, address).
                </p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">
                First Name {hasCheckedInBefore && lockedNote}
              </label>
              <input
                type="text"
                required
                disabled={hasCheckedInBefore}
                className={`w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm ${
                  hasCheckedInBefore
                    ? 'bg-gray-100 text-gray-500 cursor-not-allowed'
                    : 'focus:outline-none focus:border-gold'
                }`}
                value={form.first_name}
                onChange={e => setForm({ ...form, first_name: e.target.value })}
              />
            </div>
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">
                Last Name {hasCheckedInBefore && lockedNote}
              </label>
              <input
                type="text"
                required
                disabled={hasCheckedInBefore}
                className={`w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm ${
                  hasCheckedInBefore
                    ? 'bg-gray-100 text-gray-500 cursor-not-allowed'
                    : 'focus:outline-none focus:border-gold'
                }`}
                value={form.last_name}
                onChange={e => setForm({ ...form, last_name: e.target.value })}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">
                Phone {hasCheckedInBefore && lockedNote}
              </label>
              <input
                type="tel"
                required
                disabled={hasCheckedInBefore}
                className={`w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm ${
                  hasCheckedInBefore
                    ? 'bg-gray-100 text-gray-500 cursor-not-allowed'
                    : 'focus:outline-none focus:border-gold'
                }`}
                value={form.phone}
                onChange={e => setForm({ ...form, phone: e.target.value.replace(/\D/g, '') })}
              />
            </div>
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">Email</label>
              <input
                type="email"
                className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm"
                value={form.email}
                onChange={e => setForm({ ...form, email: e.target.value })}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">
                Nationality {hasCheckedInBefore && lockedNote}
              </label>
              <input
                type="text"
                disabled={hasCheckedInBefore}
                className={`w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm ${
                  hasCheckedInBefore
                    ? 'bg-gray-100 text-gray-500 cursor-not-allowed'
                    : 'focus:outline-none focus:border-gold'
                }`}
                value={form.nationality}
                onChange={e => setForm({ ...form, nationality: e.target.value })}
              />
            </div>
            <div>
              <label className="text-xs font-bold text-gray-500 uppercase">
                Gender {hasCheckedInBefore && lockedNote}
              </label>
              <select
                disabled={hasCheckedInBefore}
                className={`w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm ${
                  hasCheckedInBefore
                    ? 'bg-gray-100 text-gray-500 cursor-not-allowed'
                    : 'focus:outline-none focus:border-gold'
                }`}
                value={form.gender}
                onChange={e => setForm({ ...form, gender: e.target.value })}
              >
                <option value="">Select</option>
                <option value="M">Male</option>
                <option value="F">Female</option>
                <option value="Other">Other</option>
              </select>
            </div>
          </div>
          <div>
            <label className="text-xs font-bold text-gray-500 uppercase">Address</label>
            <textarea
              rows={2}
              className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl focus:outline-none focus:border-gold text-sm resize-none"
              value={form.address}
              onChange={e => setForm({ ...form, address: e.target.value })}
            />
          </div>
          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={attemptClose}
              className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!dirty}
              className="flex-1 py-2.5 bg-navy text-white rounded-xl text-sm font-bold hover:bg-navy/90 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Review Changes ➔
            </button>
          </div>
          <p className="text-[10px] text-gray-400 text-center -mt-1">
            Tip: Press <kbd className="px-1 py-0.5 bg-gray-100 border rounded">Esc</kbd> or click outside to close.
          </p>
        </form>
        ) : (
        <div className="p-6 space-y-5">
          <div className="bg-gray-50 rounded-xl p-5 border border-gray-100 space-y-3">
            <p className="text-xs text-gray-500 font-bold uppercase tracking-wider">Changes to Save</p>
            <div className="grid grid-cols-2 gap-y-4">
              <div>
                <p className="text-xs text-gray-400">Name</p>
                <p className="text-sm font-semibold text-gray-800">{form.first_name} {form.last_name}</p>
              </div>
              <div>
                <p className="text-xs text-gray-400">Phone</p>
                <p className="text-sm font-semibold text-gray-800">{form.phone}</p>
              </div>
              <div>
                <p className="text-xs text-gray-400">Email</p>
                <p className="text-sm font-semibold text-gray-800">{form.email || '—'}</p>
              </div>
              <div>
                <p className="text-xs text-gray-400">Nationality</p>
                <p className="text-sm font-semibold text-gray-800">{form.nationality}</p>
              </div>
              <div>
                <p className="text-xs text-gray-400">Gender</p>
                <p className="text-sm font-semibold text-gray-800">{form.gender || 'Not specified'}</p>
              </div>
            </div>
            {form.address && (
              <div className="pt-2 border-t border-gray-200">
                <p className="text-xs text-gray-400">Address</p>
                <p className="text-sm font-semibold text-gray-800">{form.address}</p>
              </div>
            )}
            {hasCheckedInBefore && (
              <p className="text-[11px] text-amber-700 pt-2 border-t border-gray-200">
                Only contact info (email, address) will actually be updated.
                Identity fields are locked.
              </p>
            )}
          </div>
          <div className="flex gap-3">
            <button type="button" onClick={() => setStep('form')} disabled={loading} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50 transition-colors">
              ← Back to Edit
            </button>
            <button type="button" onClick={processSubmit} disabled={loading} className="flex-1 py-2.5 bg-green-600 text-white rounded-xl text-sm font-bold hover:bg-green-700 transition-colors disabled:opacity-50">
              {loading ? "Saving..." : "✅ Confirm & Save"}
            </button>
          </div>
        </div>
        )}
        </div>
      </div>

      {showCloseConfirm && (
        <div
          className="fixed inset-0 bg-black/60 z-[70] flex items-center justify-center p-4"
          onClick={(e) => e.target === e.currentTarget && setShowCloseConfirm(false)}
        >
          <div className="bg-white rounded-2xl shadow-2xl w-full max-w-sm p-6">
            <h3 className="font-playfair text-lg font-bold text-navy">Discard changes?</h3>
            <p className="text-sm text-gray-600 mt-2">
              Your edits to this guest profile will be lost. Close anyway?
            </p>
            <div className="flex gap-3 mt-5">
              <button
                type="button"
                onClick={() => setShowCloseConfirm(false)}
                className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50"
              >
                Keep Editing
              </button>
              <button
                type="button"
                onClick={() => { setShowCloseConfirm(false); onClose(); }}
                className="flex-1 py-2.5 bg-red-600 text-white rounded-xl text-sm font-bold hover:bg-red-700"
              >
                Discard &amp; Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
function CheckoutModal({ target, data, setData, loading, onClose, onConfirm }) {
  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-[70] p-4 backdrop-blur-sm">
      <div className="bg-white rounded-2xl w-full max-w-sm p-6 shadow-2xl animate-in zoom-in-95 duration-200">
        <div className="text-center mb-6">
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <LogOut size={28} className="text-red-600" />
          </div>
          <h3 className="font-playfair text-xl font-bold text-gray-900">Confirm Checkout</h3>
          <p className="text-sm text-gray-500 mt-2">
            Checkout <strong>{target.customer?.first_name}</strong> from Room <strong>{target.room_number}</strong>?
          </p>
        </div>

        <div className="space-y-4 mb-8">
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Addl. Charges (₹)</label>
              <input
                type="number"
                className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm focus:border-red-500 outline-none"
                value={data.additional_charges}
                onChange={e => setData({ ...data, additional_charges: parseFloat(e.target.value) || 0 })}
              />
            </div>
            <div>
              <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Discount (₹)</label>
              <input
                type="number"
                className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm focus:border-red-500 outline-none"
                value={data.discount}
                onChange={e => setData({ ...data, discount: parseFloat(e.target.value) || 0 })}
              />
            </div>
          </div>
          <div>
            <label className="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Payment Method</label>
            <select
              className="w-full mt-1 px-3 py-2 border border-gray-200 rounded-xl text-sm focus:border-red-500 outline-none"
              value={data.payment_mode}
              onChange={e => setData({ ...data, payment_mode: e.target.value })}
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
            onClick={onClose}
            className="flex-1 py-3 border border-gray-200 rounded-xl text-gray-600 font-bold hover:bg-gray-50 transition-all"
          >
            Cancel
          </button>
          <button
            onClick={onConfirm}
            disabled={loading}
            className="flex-1 py-3 bg-red-600 text-white rounded-xl font-bold hover:bg-red-700 transition-all disabled:opacity-50 shadow-lg shadow-red-100"
          >
            {loading ? "Processing..." : "Confirm"}
          </button>
        </div>
      </div>
    </div>
  );
}
