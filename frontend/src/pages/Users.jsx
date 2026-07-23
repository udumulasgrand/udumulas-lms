import { useState, useEffect } from "react";
import {
  Shield, Phone, Mail, RefreshCw, UserPlus, Ban, CheckCircle, X,
  KeyRound, RotateCcw, SlidersHorizontal, Smartphone, Hash, Lock, Network, AlertTriangle
} from "lucide-react";
import { authAPI } from "../services/api";
import { toast } from "react-toastify";
import { useAuth } from "../context/AuthContext";
import { PERMISSION_GROUPS, DEFAULT_STAFF_PERMISSIONS } from "../utils/permissions";

const OTP_LABEL = { none: "Password only", sms: "SMS OTP", pin: "Static PIN" };

export default function Users() {
  const { user: currentUser } = useAuth();
  const isAdmin = currentUser?.role === "admin";

  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showAddModal, setShowAddModal] = useState(false);
  const [permUser, setPermUser] = useState(null);
  const [pinUser, setPinUser] = useState(null);
  const [resetUser, setResetUser] = useState(null);
  const [securityStatus, setSecurityStatus] = useState(null);

  useEffect(() => { fetchUsers(); fetchSecurityStatus(); }, []);

  const fetchUsers = async () => {
    setLoading(true);
    try {
      const response = await authAPI.listUsers();
      setUsers(response.data || []);
    } catch {
      toast.error("Failed to load users");
    } finally {
      setLoading(false);
    }
  };

  const fetchSecurityStatus = async () => {
    try {
      const response = await authAPI.securityStatus();
      setSecurityStatus(response.data || null);
    } catch {
      setSecurityStatus(null);
    }
  };

  const handleToggleStatus = async (user) => {
    if (user.user_id === currentUser.user_id) {
      toast.warning("You cannot deactivate yourself");
      return;
    }
    try {
      await authAPI.toggleUser(user.user_id);
      toast.success(`User ${user.username} ${user.is_active ? "deactivated" : "activated"}`);
      fetchUsers();
    } catch {
      toast.error("Action failed");
    }
  };

  if (!isAdmin) {
    return (
      <div className="h-full flex items-center justify-center p-6">
        <div className="text-center max-w-sm">
          <Shield size={48} className="mx-auto text-red-400 mb-4" />
          <h2 className="text-xl font-bold text-navy">Access Restricted</h2>
          <p className="text-gray-500 mt-2">Only administrators can manage staff accounts.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-playfair text-xl sm:text-2xl font-bold text-navy">Staff Management</h1>
          <p className="text-xs sm:text-sm text-gray-500 mt-0.5">Manage users, module access (RBAC) & two-factor login</p>
        </div>
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <button onClick={() => { fetchUsers(); fetchSecurityStatus(); }} className="p-2.5 border border-gray-200 rounded-xl text-gray-600 hover:bg-gray-50 transition-colors">
            <RefreshCw size={16} />
          </button>
          <button onClick={() => setShowAddModal(true)} className="flex-1 sm:flex-none btn-gold flex items-center justify-center gap-2 text-sm py-2.5 sm:py-2">
            <UserPlus size={16} /> Add Staff
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="premium-card lux-hover p-5 lg:col-span-2">
          <div className="flex items-start gap-3">
            <div className="w-10 h-10 rounded-2xl bg-navy text-white flex items-center justify-center"><Network size={18} /></div>
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400">Remote Staff Protection</p>
              <h2 className="text-lg font-bold text-navy">{securityStatus?.staff_remote_access_mode === 'block' ? 'Outside staff access blocked' : securityStatus?.staff_remote_access_mode === 'allow' ? 'Network restriction relaxed' : 'Outside staff must verify'}</h2>
              <p className="text-sm text-gray-500 mt-1">Trusted lodge networks: {(securityStatus?.lodge_network_cidrs || []).length || 0}. Current IP: <span className="font-mono text-navy">{securityStatus?.client_ip || 'unknown'}</span>.</p>
            </div>
          </div>
        </div>
        <div className="premium-card lux-hover p-5 border-l-4 border-l-amber-400">
          <div className="flex items-start gap-3">
            <AlertTriangle size={18} className="text-amber-600 mt-0.5" />
            <div>
              <p className="font-bold text-navy text-sm">Owner recommendation</p>
              <p className="text-xs text-gray-500 mt-1">Give every staff user a PIN/OTP and keep admin account separate for owner-only settings.</p>
            </div>
          </div>
        </div>
      </div>

      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 overflow-hidden">
        <div className="xl:hidden divide-y divide-gray-100">
          {loading ? (
            Array(4).fill(0).map((_, i) => (
              <div key={i} className="p-4 animate-pulse space-y-3">
                <div className="h-4 w-1/2 bg-gray-100 rounded" />
                <div className="h-3 w-3/4 bg-gray-50 rounded" />
              </div>
            ))
          ) : users.length === 0 ? (
            <div className="p-10 text-center text-gray-400 text-sm">No users found</div>
          ) : users.map(u => (
            <article key={u.user_id} className="p-4 space-y-3">
              <div className="flex items-start gap-3">
                <div className={`w-10 h-10 rounded-full flex items-center justify-center text-white text-sm font-bold flex-shrink-0 ${u.role === 'admin' ? 'bg-gold' : 'bg-navy'}`}>
                  {u.full_name?.[0] || u.username[0].toUpperCase()}
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="text-sm font-semibold text-gray-900 safe-wrap">{u.full_name || u.username}</p>
                    <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${u.role === 'admin' ? 'bg-amber-100 text-amber-700' : 'bg-blue-100 text-blue-700'}`}>{u.role}</span>
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${u.is_active ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>
                      {u.is_active ? <CheckCircle size={10} /> : <Ban size={10} />}{u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </div>
                  <p className="text-xs text-gray-400">@{u.username}</p>
                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-gray-500">
                    {u.phone && <span className="inline-flex items-center gap-1"><Phone size={10} />{u.phone}</span>}
                    {u.email && <span className="inline-flex items-center gap-1 safe-wrap"><Mail size={10} />{u.email}</span>}
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-1 xs:grid-cols-2 gap-2 text-xs">
                <div className="rounded-lg bg-gray-50 px-3 py-2">
                  <p className="text-gray-400">Two-factor</p>
                  <p className="font-semibold text-gray-700">{OTP_LABEL[u.otp_mode || 'none']}</p>
                </div>
                <div className="rounded-lg bg-gray-50 px-3 py-2">
                  <p className="text-gray-400">Access</p>
                  <p className="font-semibold text-gray-700">{u.role === 'admin' ? 'All modules' : `${u.permissions?.length || 0} permissions`}</p>
                </div>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {u.role !== 'admin' && (
                  <button onClick={() => setPermUser(u)} className="px-3 py-2 rounded-lg text-xs font-semibold bg-navy/5 text-navy">Permissions</button>
                )}
                <button onClick={() => setPinUser(u)} className="px-3 py-2 rounded-lg text-xs font-semibold bg-violet-50 text-violet-700">2FA / PIN</button>
                <button onClick={() => setResetUser(u)} className="px-3 py-2 rounded-lg text-xs font-semibold bg-amber-50 text-amber-700">Password</button>
                <button onClick={() => handleToggleStatus(u)} disabled={u.user_id === currentUser.user_id}
                  className={`px-3 py-2 rounded-lg text-xs font-semibold disabled:opacity-30 ${u.is_active ? 'bg-red-50 text-red-600' : 'bg-green-50 text-green-600'}`}>
                  {u.is_active ? 'Deactivate' : 'Activate'}
                </button>
              </div>
            </article>
          ))}
        </div>

        <div className="hidden xl:block overflow-x-auto">
          <table className="w-full min-w-[820px]">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-100">
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">User</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Role</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">2FA</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Access</th>
                <th className="text-left text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Status</th>
                <th className="text-right text-xs font-semibold text-gray-500 uppercase tracking-wider px-6 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {loading ? (
                Array(4).fill(0).map((_, i) => (
                  <tr key={i} className="animate-pulse">
                    {Array(6).fill(0).map((_, j) => (
                      <td key={j} className="px-6 py-4"><div className="h-4 bg-gray-100 rounded w-full" /></td>
                    ))}
                  </tr>
                ))
              ) : users.length === 0 ? (
                <tr><td colSpan={6} className="px-6 py-12 text-center text-gray-400 text-sm">No users found</td></tr>
              ) : (
                users.map(u => (
                  <tr key={u.user_id} className="hover:bg-gray-50 transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <div className={`w-8 h-8 rounded-full flex items-center justify-center text-white text-xs font-bold ${u.role === 'admin' ? 'bg-gold' : 'bg-navy'}`}>
                          {u.full_name?.[0] || u.username[0].toUpperCase()}
                        </div>
                        <div>
                          <p className="text-sm font-medium text-gray-900">{u.full_name || u.username}</p>
                          <p className="text-xs text-gray-400">@{u.username}</p>
                          {(u.email || u.phone) && (
                            <p className="text-[11px] text-gray-400 flex items-center gap-2 mt-0.5">
                              {u.phone && <span className="flex items-center gap-1"><Phone size={9} />{u.phone}</span>}
                              {u.email && <span className="flex items-center gap-1"><Mail size={9} />{u.email}</span>}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4">
                      <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${u.role === 'admin' ? 'bg-amber-100 text-amber-700' : 'bg-blue-100 text-blue-700'}`}>
                        {u.role === 'admin' ? 'admin' : 'staff'}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <span className="inline-flex items-center gap-1 text-[11px] font-medium text-gray-600">
                        {u.otp_mode === 'sms' && <Smartphone size={11} className="text-emerald-500" />}
                        {u.otp_mode === 'pin' && <Hash size={11} className="text-violet-500" />}
                        {(!u.otp_mode || u.otp_mode === 'none') && <Lock size={11} className="text-gray-400" />}
                        {OTP_LABEL[u.otp_mode || 'none']}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      {u.role === 'admin'
                        ? <span className="text-[11px] text-amber-600 font-medium">All modules</span>
                        : <span className="text-[11px] text-gray-500">{u.permissions?.length || 0} permissions</span>}
                    </td>
                    <td className="px-6 py-4">
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${u.is_active ? "bg-green-100 text-green-700" : "bg-red-100 text-red-700"}`}>
                        {u.is_active ? <CheckCircle size={10} /> : <Ban size={10} />}
                        {u.is_active ? "Active" : "Inactive"}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex items-center justify-end gap-1">
                        {u.role !== 'admin' && (
                          <button onClick={() => setPermUser(u)} title="Edit permissions"
                            className="p-2 rounded-lg text-gray-500 hover:bg-navy/5 hover:text-navy transition-colors">
                            <SlidersHorizontal size={15} />
                          </button>
                        )}
                        <button onClick={() => setPinUser(u)} title="Two-factor / PIN"
                          className="p-2 rounded-lg text-gray-500 hover:bg-violet-50 hover:text-violet-600 transition-colors">
                          <KeyRound size={15} />
                        </button>
                        <button onClick={() => setResetUser(u)} title="Reset password"
                          className="p-2 rounded-lg text-gray-500 hover:bg-amber-50 hover:text-amber-600 transition-colors">
                          <RotateCcw size={15} />
                        </button>
                        <button
                          onClick={() => handleToggleStatus(u)}
                          disabled={u.user_id === currentUser.user_id}
                          className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${u.is_active ? "text-red-600 hover:bg-red-50 disabled:opacity-30" : "text-green-600 hover:bg-green-50"}`}>
                          {u.is_active ? "Deactivate" : "Activate"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {showAddModal && <AddUserModal onClose={() => setShowAddModal(false)} onSuccess={() => { setShowAddModal(false); fetchUsers(); }} />}
      {permUser && <PermissionsModal user={permUser} onClose={() => setPermUser(null)} onSuccess={() => { setPermUser(null); fetchUsers(); }} />}
      {pinUser && <TwoFactorModal user={pinUser} onClose={() => setPinUser(null)} onSuccess={() => { setPinUser(null); fetchUsers(); }} />}
      {resetUser && <ResetPasswordModal user={resetUser} onClose={() => setResetUser(null)} onSuccess={() => setResetUser(null)} />}
    </div>
  );
}

/* ─────────────── Permission picker (shared) ─────────────── */
function PermissionPicker({ selected, setSelected }) {
  const toggle = (id) =>
    setSelected(prev => prev.includes(id) ? prev.filter(p => p !== id) : [...prev, id]);
  const toggleGroup = (perms, allOn) => {
    const ids = perms.map(p => p.id);
    setSelected(prev => allOn ? prev.filter(p => !ids.includes(p)) : [...new Set([...prev, ...ids])]);
  };
  return (
    <div className="space-y-3 max-h-[46vh] overflow-y-auto pr-1">
      {PERMISSION_GROUPS.map(group => {
        const ids = group.perms.map(p => p.id);
        const allOn = ids.every(id => selected.includes(id));
        const someOn = ids.some(id => selected.includes(id));
        return (
          <div key={group.key} className="border border-gray-100 rounded-xl p-3">
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm font-semibold text-navy">{group.module}</p>
              <button type="button" onClick={() => toggleGroup(group.perms, allOn)}
                className={`text-[11px] font-medium px-2 py-0.5 rounded-full ${allOn ? 'bg-navy text-white' : someOn ? 'bg-amber-100 text-amber-700' : 'bg-gray-100 text-gray-500'}`}>
                {allOn ? 'All on' : 'Select all'}
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
              {group.perms.map(p => (
                <label key={p.id} className="flex items-center gap-2 text-xs text-gray-600 cursor-pointer select-none py-1">
                  <input type="checkbox" checked={selected.includes(p.id)} onChange={() => toggle(p.id)}
                    className="rounded border-gray-300 text-navy focus:ring-navy/30" />
                  {p.label}
                </label>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/* ─────────────── Add staff ─────────────── */
function AddUserModal({ onClose, onSuccess }) {
  const [form, setForm] = useState({ username: "", password: "", full_name: "", role: "staff", email: "", phone: "" });
  const [perms, setPerms] = useState(DEFAULT_STAFF_PERMISSIONS);
  const [otpMode, setOtpMode] = useState("pin");
  const [pin, setPin] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async () => {
    if (!form.username || !form.password || !form.full_name) { toast.warning("Username, password and full name are required"); return; }
    if (otpMode === "pin" && !/^\d{4,8}$/.test(pin)) { toast.warning("PIN must be 4-8 digits"); return; }
    setLoading(true);
    try {
      const payload = { ...form };
      if (form.role === "staff") payload.permissions = perms;
      payload.otp_mode = otpMode;
      if (otpMode === "pin") payload.static_pin = pin;
      await authAPI.createUser(payload);
      toast.success("Staff member created!");
      onSuccess();
    } catch (err) {
      toast.error(err.response?.data?.detail || err.message || "Failed to create user");
    } finally { setLoading(false); }
  };

  return (
    <Modal title="Add New Staff Member" onClose={onClose} wide>
      <div className="p-4 sm:p-6 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Username"><input required className="inp" value={form.username} onChange={e => setForm({ ...form, username: e.target.value.toLowerCase() })} /></Field>
          <Field label="Password"><input required type="password" className="inp" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /></Field>
        </div>
        <Field label="Full Name"><input required className="inp" value={form.full_name} onChange={e => setForm({ ...form, full_name: e.target.value })} /></Field>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Role">
            <select className="inp" value={form.role} onChange={e => setForm({ ...form, role: e.target.value })}>
              <option value="staff">Staff</option>
              <option value="admin">Administrator</option>
            </select>
          </Field>
          <Field label="Phone"><input className="inp" value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} /></Field>
        </div>
        <Field label="Email"><input type="email" className="inp" value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} /></Field>

        {/* 2FA */}
        <Field label="Two-Factor Login">
          <select className="inp" value={otpMode} onChange={e => setOtpMode(e.target.value)}>
            <option value="none">Password only</option>
            <option value="sms">SMS OTP (code sent to admin phone)</option>
            <option value="pin">Static PIN</option>
          </select>
        </Field>
        <div className="bg-navy/5 border border-navy/10 rounded-xl p-3 text-xs text-navy">
          For India lodge operations, staff should normally use a PIN or SMS OTP. If they open the app outside the lodge network, this protects room/payment data.
        </div>
        {otpMode === "pin" && (
          <Field label="Static PIN (4-8 digits)">
            <input className="inp tracking-widest" inputMode="numeric" maxLength={8} value={pin}
              onChange={e => setPin(e.target.value.replace(/\D/g, ""))} placeholder="e.g. 4321" />
          </Field>
        )}

        {form.role === "staff" && (
          <div>
            <label className="text-xs font-bold text-gray-500 uppercase">Module Permissions (RBAC)</label>
            <div className="mt-2"><PermissionPicker selected={perms} setSelected={setPerms} /></div>
          </div>
        )}
        {form.role === "admin" && (
          <div className="bg-amber-50 border border-amber-100 rounded-xl p-3 text-xs text-amber-700">
            Administrators automatically have access to all modules.
          </div>
        )}

        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          <button type="button" onClick={onClose} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50">Cancel</button>
          <button type="button" onClick={submit} disabled={loading} className="flex-1 py-2.5 bg-green-600 text-white rounded-xl text-sm font-bold hover:bg-green-700 disabled:opacity-50">
            {loading ? "Creating..." : "Create Staff"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/* ─────────────── Edit permissions ─────────────── */
function PermissionsModal({ user, onClose, onSuccess }) {
  const [perms, setPerms] = useState(user.permissions || []);
  const [loading, setLoading] = useState(false);
  const save = async () => {
    setLoading(true);
    try {
      await authAPI.updatePermissions(user.user_id, perms);
      toast.success(`Permissions updated for ${user.username}`);
      onSuccess();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to update permissions");
    } finally { setLoading(false); }
  };
  return (
    <Modal title={`Permissions — ${user.full_name || user.username}`} onClose={onClose} wide>
      <div className="p-4 sm:p-6 space-y-4">
        <div className="flex items-center justify-between">
          <p className="text-xs text-gray-500">{perms.length} permission{perms.length === 1 ? '' : 's'} selected</p>
          <div className="responsive-actions">
            <button type="button" onClick={() => setPerms(DEFAULT_STAFF_PERMISSIONS)} className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-gray-100 text-gray-600 hover:bg-gray-200">Reset to default</button>
            <button type="button" onClick={() => setPerms([])} className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-red-50 text-red-600 hover:bg-red-100">Clear all</button>
          </div>
        </div>
        <PermissionPicker selected={perms} setSelected={setPerms} />
        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          <button type="button" onClick={onClose} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50">Cancel</button>
          <button type="button" onClick={save} disabled={loading} className="flex-1 py-2.5 bg-navy text-white rounded-xl text-sm font-bold hover:bg-navy/90 disabled:opacity-50">
            {loading ? "Saving..." : "Save Permissions"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/* ─────────────── Two-factor / PIN ─────────────── */
function TwoFactorModal({ user, onClose, onSuccess }) {
  const [mode, setMode] = useState(user.otp_mode || "none");
  const [pin, setPin] = useState("");
  const [loading, setLoading] = useState(false);
  const save = async () => {
    if (mode === "pin" && !/^\d{4,8}$/.test(pin)) { toast.warning("PIN must be 4-8 digits"); return; }
    setLoading(true);
    try {
      const payload = { otp_mode: mode };
      if (mode === "pin") payload.static_pin = pin;
      await authAPI.setOtpMode(user.user_id, payload);
      toast.success(`Two-factor set to ${OTP_LABEL[mode]} for ${user.username}`);
      onSuccess();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to update two-factor");
    } finally { setLoading(false); }
  };
  return (
    <Modal title={`Two-Factor — ${user.full_name || user.username}`} onClose={onClose}>
      <div className="p-4 sm:p-6 space-y-4">
        <div className="space-y-2">
          {[
            { v: "none", t: "Password only", d: "No second factor.", icon: Lock },
            { v: "sms", t: "SMS OTP", d: "A 6-digit code is texted to the admin phone at each login.", icon: Smartphone },
            { v: "pin", t: "Static PIN", d: "Staff enters a fixed 4-8 digit PIN as a second factor.", icon: Hash },
          ].map(opt => (
            <label key={opt.v} className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition-colors ${mode === opt.v ? 'border-navy bg-navy/5' : 'border-gray-150 hover:bg-gray-50'}`}>
              <input type="radio" name="otp" checked={mode === opt.v} onChange={() => setMode(opt.v)} className="mt-1 text-navy focus:ring-navy/30" />
              <div>
                <p className="text-sm font-semibold text-gray-800 flex items-center gap-1.5"><opt.icon size={14} />{opt.t}</p>
                <p className="text-xs text-gray-500">{opt.d}</p>
              </div>
            </label>
          ))}
        </div>
        {mode === "pin" && (
          <Field label="Set PIN (4-8 digits)">
            <input className="inp tracking-widest" inputMode="numeric" maxLength={8} value={pin}
              onChange={e => setPin(e.target.value.replace(/\D/g, ""))} placeholder="Enter new PIN" />
          </Field>
        )}
        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          <button type="button" onClick={onClose} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50">Cancel</button>
          <button type="button" onClick={save} disabled={loading} className="flex-1 py-2.5 bg-violet-600 text-white rounded-xl text-sm font-bold hover:bg-violet-700 disabled:opacity-50">
            {loading ? "Saving..." : "Save"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/* ─────────────── Reset password ─────────────── */
function ResetPasswordModal({ user, onClose, onSuccess }) {
  const [pw, setPw] = useState("");
  const [loading, setLoading] = useState(false);
  const save = async () => {
    if (pw.length < 8) { toast.warning("Password must be at least 8 characters"); return; }
    setLoading(true);
    try {
      await authAPI.resetPassword(user.user_id, pw);
      toast.success(`Password reset for ${user.username}`);
      onSuccess();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to reset password");
    } finally { setLoading(false); }
  };
  return (
    <Modal title={`Reset Password — ${user.full_name || user.username}`} onClose={onClose}>
      <div className="p-4 sm:p-6 space-y-4">
        <Field label="New Password">
          <input type="text" className="inp" value={pw} onChange={e => setPw(e.target.value)} placeholder="At least 8 characters" autoFocus />
        </Field>
        <p className="text-xs text-gray-400">The staff member should change this after their next login. Any account lock will be cleared.</p>
        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          <button type="button" onClick={onClose} className="flex-1 py-2.5 border border-gray-200 rounded-xl text-sm font-medium hover:bg-gray-50">Cancel</button>
          <button type="button" onClick={save} disabled={loading} className="flex-1 py-2.5 bg-amber-600 text-white rounded-xl text-sm font-bold hover:bg-amber-700 disabled:opacity-50">
            {loading ? "Resetting..." : "Reset Password"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

/* ─────────────── Small UI helpers ─────────────── */
function Modal({ title, children, onClose, wide }) {
  return (
    <div className="modal-backdrop">
      <div className={`modal-box ${wide ? 'modal-box-lg' : 'modal-box-md'}`}>
        <div className="modal-header bg-navy text-white">
          <h3 className="font-playfair text-lg font-bold">{title}</h3>
          <button onClick={onClose} className="modal-close-btn text-white/70 hover:text-white"><X size={18} /></button>
        </div>
        <div className="modal-body p-0">{children}</div>
      </div>
    </div>
  );
}
function Field({ label, children }) {
  return (
    <div>
      <label className="text-xs font-bold text-gray-500 uppercase">{label}</label>
      <div className="mt-1">{children}</div>
    </div>
  );
}
