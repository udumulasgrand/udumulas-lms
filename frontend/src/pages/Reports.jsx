import { useState, useEffect } from "react";
import { BarChart, Bar, LineChart, Line, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from "recharts";
import { Download, TrendingUp, TrendingDown, Users, BedDouble, IndianRupee, Calendar, RefreshCw, ShieldCheck, AlertTriangle, CreditCard } from "lucide-react";
import { api } from "../services/api";
import { toast } from "react-toastify";

const COLORS = ["#1B2A4A", "#C9A84C", "#2E7D32", "#C62828", "#E65100", "#7B1FA2"];

export default function Reports() {
  const [period, setPeriod] = useState("month"); // daily, week, month, quarter, year, custom
  const [dateRange, setDateRange] = useState({
    from: new Date(new Date().setDate(1)).toISOString().slice(0, 10),
    to: new Date().toISOString().slice(0, 10),
  });
  const [summary, setSummary] = useState(null);
  const [occupancyData, setOccupancyData] = useState([]);
  const [revenueData, setRevenueData] = useState([]);
  const [roomTypeData, setRoomTypeData] = useState([]);
  const [operations, setOperations] = useState(null);
  const [paymentAnalytics, setPaymentAnalytics] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);

  const periodRanges = {
    // Today = current India business-day report for day-wise lodge tracking.
    today: () => {
      const today = new Date().toISOString().slice(0, 10);
      return { from: today, to: today };
    },
    week: () => {
      const to = new Date();
      const from = new Date();
      from.setDate(from.getDate() - 7);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
    month: () => {
      const to = new Date();
      const from = new Date(to.getFullYear(), to.getMonth(), 1);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
    quarter: () => {
      const to = new Date();
      const from = new Date();
      from.setMonth(from.getMonth() - 3);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
    year: () => {
      const to = new Date();
      const from = new Date(to.getFullYear(), 0, 1);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
    last_year: () => {
      const now = new Date();
      const from = new Date(now.getFullYear() - 1, 0, 1);
      const to = new Date(now.getFullYear() - 1, 11, 31);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
    last_years: () => {
      const to = new Date();
      const from = new Date(to.getFullYear() - 4, 0, 1);
      return { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10) };
    },
  };

  const handlePeriodChange = (p) => {
    setPeriod(p);
    if (p !== "custom" && periodRanges[p]) {
      setDateRange(periodRanges[p]());
    }
  };

  const fetchReports = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams(dateRange);
      const paymentParams = new URLSearchParams({ ...dateRange, period: period === "daily" ? "today" : period });
      const [summaryData, occupancy, revenue, roomTypes, ops, payments] = await Promise.all([
        api.get(`/reports/summary?${params}`),
        api.get(`/reports/occupancy?${params}`),
        api.get(`/reports/revenue?${params}`),
        api.get(`/reports/room-types?${params}`),
        api.get(`/reports/operations?${params}`),
        api.get(`/reports/payment-methods?${paymentParams}`),
      ]);
      setSummary(summaryData);
      setOccupancyData(occupancy);
      setRevenueData(revenue);
      setRoomTypeData(roomTypes);
      setOperations(ops);
      setPaymentAnalytics(payments);
    } catch {
      toast.error("Failed to load reports");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchReports(); }, [dateRange, period]);

  const handleExport = async (type, reportType = "revenue") => {
    setExporting(true);
    try {
      const params = new URLSearchParams({
        ...dateRange,
        format: type === "excel" ? "xlsx" : "pdf",
        report: reportType
      });
      const blob = await api.getBlob(`/reports/export?${params}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      // R8e: friendlier filename for daily reports.
      // Daily (from==to)  → "daily_report_07-May-2026.xlsx"
      // Range            → "udumulas-revenue-2026-05-01-to-2026-05-07.xlsx"
      const ext = type === "excel" ? "xlsx" : "pdf";
      let fname;
      if (dateRange.from === dateRange.to && dateRange.from) {
        const d = new Date(dateRange.from + "T00:00:00");
        if (!isNaN(d.getTime())) {
          const months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
          const pretty = `${String(d.getDate()).padStart(2,"0")}-${months[d.getMonth()]}-${d.getFullYear()}`;
          fname = `daily_${reportType}_${pretty}.${ext}`;
        } else {
          fname = `udumulas-${reportType}-${dateRange.from}.${ext}`;
        }
      } else {
        fname = `udumulas-${reportType}-${dateRange.from}-to-${dateRange.to}.${ext}`;
      }
      a.download = fname;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`${reportType.charAt(0).toUpperCase() + reportType.slice(1)} report downloaded!`);
    } catch (err) {
      console.error("Export error:", err);
      toast.error("Export failed");
    } finally {
      setExporting(false);
    }
  };

  const formatCurrency = (v) =>
    v >= 100000 ? `₹${(v / 100000).toFixed(1)}L` : v >= 1000 ? `₹${(v / 1000).toFixed(1)}K` : `₹${v}`;

  const moneyTooltip = (v, name) => [`₹${Number(v || 0).toLocaleString("en-IN")}`, String(name || "").replace("_", " ").toUpperCase()];
  const paymentMethods = paymentAnalytics?.by_method || operations?.payment_mix || [];
  const paymentTrend = paymentAnalytics?.trend || [];
  const paymentBars = ["cash", "phonepe", "gpay", "paytm", "upi", "card", "bank_transfer", "online"];
  const paymentColors = {
    cash: "#1B2A4A", phonepe: "#2E7D32", gpay: "#43A047", paytm: "#0288D1",
    upi: "#7B1FA2", card: "#C9A84C", bank_transfer: "#E65100", online: "#607D8B",
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-playfair text-xl sm:text-2xl font-bold text-navy">Reports & Analytics</h1>
          <p className="text-xs sm:text-sm text-gray-500 mt-0.5">
            {new Date(dateRange.from).toLocaleDateString("en-IN")} — {new Date(dateRange.to).toLocaleDateString("en-IN")}
          </p>
        </div>
        <div className="flex items-center gap-2 w-full sm:w-auto">
          <button
            onClick={fetchReports}
            className="p-2 border border-gray-200 rounded-xl text-gray-500 hover:bg-gray-50 transition-colors"
          >
            <RefreshCw size={16} />
          </button>
          <button
            onClick={() => handleExport("excel")}
            disabled={exporting}
            className="flex-1 sm:flex-none flex items-center justify-center gap-2 px-3 sm:px-4 py-2 border border-gray-200 rounded-xl text-xs sm:text-sm text-gray-700 hover:bg-gray-50 transition-colors disabled:opacity-60"
          >
            <Download size={14} /> Excel
          </button>
          <button
            onClick={() => handleExport("pdf")}
            disabled={exporting}
            className="flex-1 sm:flex-none btn-gold flex items-center justify-center gap-2 text-xs sm:text-sm"
          >
            <Download size={14} /> PDF Report
          </button>
          <button
            onClick={() => handleExport("excel", "payments")}
            disabled={exporting}
            className="flex-1 sm:flex-none flex items-center justify-center gap-2 px-3 sm:px-4 py-2 border border-green-200 rounded-xl text-xs sm:text-sm text-green-700 hover:bg-green-50 transition-colors disabled:opacity-60"
          >
            <Download size={14} /> Payment Excel
          </button>
        </div>
      </div>

      {/* Period Selector */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-4">
        <div className="flex flex-wrap gap-3 items-center">
          <div className="flex gap-1 bg-gray-100 rounded-xl p-1 overflow-x-auto no-scrollbar max-w-full">
            {[["today", "Today"], ["week", "Week"], ["month", "Month"], ["year", "Year"], ["last_year", "Last Year"], ["last_years", "Last 5 Years"], ["custom", "Custom"]].map(([val, label]) => (
              <button
                key={val}
                onClick={() => handlePeriodChange(val)}
                className={`px-3 sm:px-4 py-1.5 rounded-lg text-xs sm:text-sm font-medium whitespace-nowrap transition-all ${
                  period === val ? "bg-white text-navy shadow-sm" : "text-gray-600 hover:text-gray-800"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {period === "custom" && (
            <div className="flex items-center gap-2 w-full sm:w-auto">
              <input
                type="date"
                value={dateRange.from}
                onChange={e => setDateRange(d => ({ ...d, from: e.target.value }))}
                className="flex-1 sm:flex-none px-3 py-1.5 text-xs sm:text-sm border border-gray-200 rounded-xl focus:outline-none focus:border-gold"
              />
              <span className="text-gray-400 text-xs">to</span>
              <input
                type="date"
                value={dateRange.to}
                onChange={e => setDateRange(d => ({ ...d, to: e.target.value }))}
                className="flex-1 sm:flex-none px-3 py-1.5 text-xs sm:text-sm border border-gray-200 rounded-xl focus:outline-none focus:border-gold"
              />
            </div>
          )}
        </div>
      </div>



      {/* Advanced Payment Analytics */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4">
            <div>
              <h3 className="font-semibold text-navy flex items-center gap-2"><CreditCard size={16} /> Payment Collection Analytics</h3>
              <p className="text-xs text-gray-500 mt-0.5">Detailed collection split by Cash, PhonePe, GPay, Paytm, UPI, Card, and Bank Transfer</p>
            </div>
            <div className="grid grid-cols-1 xs:grid-cols-2 xl:grid-cols-4 gap-2 text-xs">
              <MiniMetric label="Collected" value={formatCurrency(paymentAnalytics?.summary?.total_collected || 0)} />
              <MiniMetric label="Bills" value={paymentAnalytics?.summary?.total_bills || 0} />
              <MiniMetric label="Digital" value={formatCurrency(paymentAnalytics?.summary?.digital_total || 0)} />
              <MiniMetric label="Avg Ticket" value={formatCurrency(paymentAnalytics?.summary?.avg_ticket || 0)} />
            </div>
          </div>
          {loading ? (
            <div className="h-64 bg-gray-50 rounded-xl animate-pulse" />
          ) : paymentTrend.length === 0 ? (
            <div className="h-64 rounded-xl border border-dashed border-gray-200 flex items-center justify-center text-sm text-gray-400">
              No payment collections in this period.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={paymentTrend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={v => formatCurrency(v)} />
                <Tooltip formatter={moneyTooltip} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                {paymentBars.map(key => (
                  <Bar key={key} dataKey={key} stackId="pay" name={key.replace('_', ' ').toUpperCase()} fill={paymentColors[key]} radius={[3, 3, 0, 0]} />
                ))}
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
          <h3 className="font-semibold text-navy mb-4">Method-wise Money Received</h3>
          <div className="space-y-2 max-h-[320px] overflow-y-auto pr-1">
            {paymentMethods.length === 0 ? (
              <p className="text-sm text-gray-400">No payment collections in selected period.</p>
            ) : paymentMethods.map(pm => (
              <div key={pm.payment_mode} className="rounded-xl border border-gray-100 bg-gray-50 p-3">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <p className="font-bold text-gray-800">{pm.label || pm.payment_mode?.replace('_', ' ')}</p>
                    <p className="text-xs text-gray-400">{pm.count} bill{pm.count !== 1 ? 's' : ''} · {pm.share_pct || 0}% share</p>
                  </div>
                  <p className="font-bold text-green-700 whitespace-nowrap">{formatCurrency(pm.amount || 0)}</p>
                </div>
                <div className="mt-2 h-1.5 rounded-full bg-white overflow-hidden border border-gray-100">
                  <div className="h-full bg-green-500" style={{ width: `${Math.min(100, pm.share_pct || 0)}%` }} />
                </div>
                <p className="text-[10px] text-gray-400 mt-1">Avg ticket: {formatCurrency(pm.avg_ticket || 0)}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Signature Capture Audit */}
      <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="font-semibold text-navy flex items-center gap-2"><ShieldCheck size={16} /> Signature Capture Audit</h3>
            <p className="text-xs text-gray-500 mt-0.5">Tracks which logged-in staff captured customer signatures during check-in.</p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[420px]">
            <thead>
              <tr className="text-xs text-gray-500 uppercase tracking-wider border-b border-gray-100">
                <th className="text-left py-2">Staff</th>
                <th className="text-left py-2">Username</th>
                <th className="text-right py-2">Signatures Captured</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {(paymentAnalytics?.signature_capture_by_staff || operations?.signature_capture_by_staff || []).length === 0 ? (
                <tr><td colSpan="3" className="py-4 text-center text-gray-400">No signatures captured in this period.</td></tr>
              ) : (paymentAnalytics?.signature_capture_by_staff || operations?.signature_capture_by_staff || []).map(row => (
                <tr key={`${row.username}-${row.staff_name}`} className="hover:bg-gray-50">
                  <td className="py-2.5 font-medium text-gray-800">{row.staff_name || '—'}</td>
                  <td className="py-2.5 text-gray-600">{row.username || '—'}</td>
                  <td className="py-2.5 text-right font-bold text-navy">{row.signatures}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Owner Operations Monitor */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="font-semibold text-navy flex items-center gap-2"><ShieldCheck size={16} /> Owner Operations Monitor</h3>
              <p className="text-xs text-gray-500 mt-0.5">Security, compliance, and day-to-day operational health</p>
            </div>
            <span className={`text-xs font-bold px-3 py-1 rounded-full ${(operations?.operational_kpis?.compliance_score || 0) >= 85 ? 'bg-green-100 text-green-700' : 'bg-amber-100 text-amber-700'}`}>
              Score {operations?.operational_kpis?.compliance_score ?? '—'}%
            </span>
          </div>
          <div className="grid grid-cols-1 xs:grid-cols-2 xl:grid-cols-4 gap-3">
            {[
              ['Due Today', operations?.operational_kpis?.due_today, 'Checkout attention'],
              ['Overdue', operations?.operational_kpis?.overdue, 'Call guest/staff'],
              ['No Signature', operations?.operational_kpis?.missing_signatures, 'Fix guest register'],
              ['No ID File', operations?.operational_kpis?.missing_id_files, 'Upload ID proof'],
              ['Form C Pending', operations?.operational_kpis?.form_c_pending, 'Foreign guest follow-up'],
              ['Maintenance', operations?.operational_kpis?.maintenance_rooms, 'Repair rooms'],
              ['Blocked', operations?.operational_kpis?.blocked_rooms, 'Admin hold'],
              ['Dirty Rooms', operations?.operational_kpis?.dirty_rooms, 'Housekeeping'],
            ].map(([label, value, sub]) => (
              <div key={label} className="rounded-xl border border-gray-100 bg-gray-50 p-3">
                <p className="text-[10px] uppercase font-bold text-gray-500">{label}</p>
                <p className={`text-xl font-bold mt-1 ${value > 0 ? 'text-red-600' : 'text-navy'}`}>{loading ? '—' : (value ?? 0)}</p>
                <p className="text-[10px] text-gray-400 mt-0.5">{sub}</p>
              </div>
            ))}
          </div>
          {(operations?.attention_items || []).length > 0 && (
            <div className="mt-4 rounded-xl bg-red-50 border border-red-100 p-3">
              <p className="text-xs font-bold text-red-700 flex items-center gap-2"><AlertTriangle size={14} /> Attention required</p>
              <div className="flex flex-wrap gap-2 mt-2">
                {operations.attention_items.map(item => (
                  <span key={item.label} className="text-[11px] font-semibold bg-white border border-red-100 text-red-700 px-2 py-1 rounded-full">
                    {item.label}: {item.count}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
          <h3 className="font-semibold text-navy flex items-center gap-2 mb-4"><CreditCard size={16} /> Payment Mix</h3>
          <div className="space-y-2">
            {(operations?.payment_mix || []).length === 0 ? (
              <p className="text-sm text-gray-400">No payments in selected period.</p>
            ) : operations.payment_mix.map(pm => (
              <div key={pm.payment_mode} className="flex items-center justify-between text-sm border-b border-gray-50 pb-2 last:border-0">
                <div>
                  <p className="font-semibold text-gray-800 uppercase">{pm.label || pm.payment_mode.replace('_', ' ')}</p>
                  <p className="text-xs text-gray-400">{pm.count} bill{pm.count !== 1 ? 's' : ''} · {pm.share_pct || 0}%</p>
                </div>
                <p className="font-bold text-green-700">{formatCurrency(pm.amount || 0)}</p>
              </div>
            ))}
          </div>
          <div className="grid grid-cols-1 xs:grid-cols-2 gap-2 mt-4 pt-4 border-t border-gray-100">
            <div className="bg-amber-50 rounded-xl p-3">
              <p className="text-[10px] uppercase font-bold text-amber-700">ADR</p>
              <p className="font-bold text-amber-900">{formatCurrency(operations?.financial_kpis?.adr || 0)}</p>
            </div>
            <div className="bg-blue-50 rounded-xl p-3">
              <p className="text-[10px] uppercase font-bold text-blue-700">RevPAR</p>
              <p className="font-bold text-blue-900">{formatCurrency(operations?.financial_kpis?.revpar || 0)}</p>
            </div>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 xs:grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4">
        <KPICard
          label="Total Revenue"
          value={summary ? formatCurrency(summary.total_revenue || 0) : "—"}
          sub={summary ? `${summary.checkins_count || 0} check-ins` : "Loading..."}
          icon={<IndianRupee size={20} />}
          trend={summary?.revenue_trend}
          color="gold"
          loading={loading}
        />
        <KPICard
          label="Occupancy Rate"
          value={summary ? `${summary.avg_occupancy?.toFixed(1) || 0}%` : "—"}
          sub={`${summary?.occupied_room_nights || 0} room nights`}
          icon={<BedDouble size={20} />}
          trend={summary?.occupancy_trend}
          color="blue"
          loading={loading}
        />
        <KPICard
          label="Total Guests"
          value={summary?.total_guests ?? "—"}
          sub={`${summary?.new_customers || 0} new customers`}
          icon={<Users size={20} />}
          color="green"
          loading={loading}
        />
        <KPICard
          label="Avg Revenue/Night"
          value={summary ? formatCurrency(summary.avg_revenue_per_night || 0) : "—"}
          sub={`Best: ${summary?.best_room_type || "—"}`}
          icon={<Calendar size={20} />}
          color="purple"
          loading={loading}
        />
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Revenue Chart */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h3 className="font-semibold text-navy mb-4">Revenue Trend</h3>
          {loading ? (
            <div className="h-48 bg-gray-50 rounded-xl animate-pulse" />
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={revenueData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={v => formatCurrency(v)} />
                <Tooltip formatter={(v) => [`₹${v.toLocaleString("en-IN")}`, "Revenue"]} />
                <Line type="monotone" dataKey="revenue" stroke="#C9A84C" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Occupancy Chart */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h3 className="font-semibold text-navy mb-4">Occupancy Rate (%)</h3>
          {loading ? (
            <div className="h-48 bg-gray-50 rounded-xl animate-pulse" />
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={occupancyData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} tickFormatter={v => `${v}%`} />
                <Tooltip formatter={(v) => [`${v.toFixed(1)}%`, "Occupancy"]} />
                <Bar dataKey="occupancy_pct" fill="#1B2A4A" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Room Type Breakdown */}
        <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h3 className="font-semibold text-navy mb-4">Revenue by Room Type</h3>
          {loading ? (
            <div className="h-48 bg-gray-50 rounded-xl animate-pulse" />
          ) : (
            <>
              <ResponsiveContainer width="100%" height={180}>
                <PieChart>
                  <Pie data={roomTypeData} dataKey="revenue" nameKey="room_type" cx="50%" cy="50%" outerRadius={70} label={({ room_type, pct }) => `${pct}%`} labelLine={false}>
                    {roomTypeData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(v) => `₹${v.toLocaleString("en-IN")}`} />
                </PieChart>
              </ResponsiveContainer>
              <div className="space-y-1.5 mt-2">
                {roomTypeData.map((rt, i) => (
                  <div key={rt.room_type} className="flex items-center justify-between text-sm">
                    <div className="flex items-center gap-2">
                      <div className="w-2.5 h-2.5 rounded-full" style={{ background: COLORS[i % COLORS.length] }} />
                      <span className="text-gray-700">{rt.room_type}</span>
                    </div>
                    <span className="font-medium text-gray-800">{formatCurrency(rt.revenue)}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>

        {/* Summary Table */}
        <div className="lg:col-span-2 bg-white rounded-2xl shadow-sm border border-gray-100 p-6">
          <h3 className="font-semibold text-navy mb-4">Room-wise Performance</h3>
          {loading ? (
            <div className="space-y-2">
              {Array(5).fill(0).map((_, i) => <div key={i} className="h-10 bg-gray-100 rounded-xl animate-pulse" />)}
            </div>
          ) : (
            <div className="overflow-x-auto -mx-6 px-6">
              <table className="w-full text-sm min-w-[500px]">
                <thead>
                  <tr className="text-xs text-gray-500 uppercase tracking-wider border-b border-gray-100">
                    <th className="text-left py-2">Room Type</th>
                    <th className="text-right py-2">Stays</th>
                    <th className="text-right py-2">Nights</th>
                    <th className="text-right py-2">Revenue</th>
                    <th className="text-right py-2">Avg/Night</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50">
                  {roomTypeData.map(rt => (
                    <tr key={rt.room_type} className="hover:bg-gray-50">
                      <td className="py-2.5 font-medium text-gray-800">{rt.room_type}</td>
                      <td className="py-2.5 text-right text-gray-600">{rt.stays}</td>
                      <td className="py-2.5 text-right text-gray-600">{rt.nights}</td>
                      <td className="py-2.5 text-right font-semibold text-green-600">{formatCurrency(rt.revenue)}</td>
                      <td className="py-2.5 text-right text-gray-600">{formatCurrency(rt.avg_per_night || 0)}</td>
                    </tr>
                  ))}
                  {roomTypeData.length > 0 && (
                    <tr className="border-t-2 border-gray-200 font-semibold">
                      <td className="py-2.5 text-navy">Total</td>
                      <td className="py-2.5 text-right">{roomTypeData.reduce((a, r) => a + r.stays, 0)}</td>
                      <td className="py-2.5 text-right">{roomTypeData.reduce((a, r) => a + r.nights, 0)}</td>
                      <td className="py-2.5 text-right text-green-700">{formatCurrency(roomTypeData.reduce((a, r) => a + r.revenue, 0))}</td>
                      <td className="py-2.5 text-right">—</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function MiniMetric({ label, value }) {
  return (
    <div className="rounded-xl bg-gray-50 border border-gray-100 px-3 py-2">
      <p className="text-[10px] uppercase font-bold text-gray-400">{label}</p>
      <p className="font-bold text-navy">{value}</p>
    </div>
  );
}

function KPICard({ label, value, sub, icon, trend, color, loading }) {
  const colors = {
    gold: { bg: "bg-amber-50", text: "text-amber-600" },
    blue: { bg: "bg-blue-50", text: "text-blue-600" },
    green: { bg: "bg-green-50", text: "text-green-600" },
    purple: { bg: "bg-purple-50", text: "text-purple-600" },
  };
  const c = colors[color] || colors.blue;

  return (
    <div className="bg-white rounded-2xl shadow-sm border border-gray-100 p-5">
      <div className="flex items-center justify-between mb-3">
        <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${c.bg} ${c.text}`}>
          {icon}
        </div>
        {trend !== undefined && (
          <div className={`flex items-center gap-1 text-xs font-medium ${trend >= 0 ? "text-green-600" : "text-red-600"}`}>
            {trend >= 0 ? <TrendingUp size={12} /> : <TrendingDown size={12} />}
            {Math.abs(trend).toFixed(1)}%
          </div>
        )}
      </div>
      {loading ? (
        <div className="space-y-1.5">
          <div className="h-7 bg-gray-100 rounded animate-pulse w-3/4" />
          <div className="h-3 bg-gray-50 rounded animate-pulse w-1/2" />
        </div>
      ) : (
        <>
          <p className="text-2xl font-playfair font-bold text-gray-900">{value}</p>
          <p className="text-xs text-gray-500 mt-0.5">{sub}</p>
          <p className="text-xs text-gray-400 mt-1">{label}</p>
        </>
      )}
    </div>
  );
}
