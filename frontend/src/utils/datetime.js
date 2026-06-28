/**
 * Date / time utilities for the lodge UI.
 *
 * Business timezone is India Standard Time (Asia/Kolkata). Do not rely on the
 * browser timezone because owners/staff may access the app from outside India.
 * Datetime-local inputs still use plain "YYYY-MM-DDTHH:mm" values; those values
 * represent IST wall-clock time throughout the app.
 */

export const APP_TIME_ZONE = 'Asia/Kolkata';

const MONTHS = [
  'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
  'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'
];

const DATE_TIME_RE = /^(\d{4})-(\d{2})-(\d{2})(?:[T\s](\d{2}):(\d{2})(?::(\d{2}))?)?/;

function pad(n) {
  return String(n).padStart(2, '0');
}

function partsFromPlain(value) {
  if (typeof value !== 'string') return null;
  const m = value.match(DATE_TIME_RE);
  if (!m) return null;
  return {
    year: Number(m[1]),
    month: Number(m[2]),
    day: Number(m[3]),
    hour: Number(m[4] || 0),
    minute: Number(m[5] || 0),
    second: Number(m[6] || 0),
  };
}

function intlParts(date = new Date()) {
  const formatter = new Intl.DateTimeFormat('en-GB', {
    timeZone: APP_TIME_ZONE,
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    hourCycle: 'h23',
  });
  const bag = {};
  formatter.formatToParts(date).forEach(part => { bag[part.type] = part.value; });
  return {
    year: Number(bag.year),
    month: Number(bag.month),
    day: Number(bag.day),
    hour: Number(bag.hour),
    minute: Number(bag.minute),
    second: Number(bag.second || 0),
  };
}

function plainPartsToMs(parts) {
  return Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour || 0, parts.minute || 0, parts.second || 0, 0);
}

function plainValueToMs(value) {
  const parts = partsFromPlain(value);
  if (parts) return plainPartsToMs(parts);
  const d = value instanceof Date ? value : new Date(value);
  return isNaN(d.getTime()) ? NaN : d.getTime();
}

function msToDateTimeLocal(ms) {
  const d = new Date(ms);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}`;
}

/** Current IST date string: YYYY-MM-DD. */
export function todayDateStringIST() {
  const p = intlParts(new Date());
  return `${p.year}-${pad(p.month)}-${pad(p.day)}`;
}

/** Format a Date / ISO string as "08-Jun-2026 10:30 AM" in IST. */
export function formatDateTime(value, fallback = '—') {
  if (!value) return fallback;

  let p = partsFromPlain(value);
  if (!p) {
    const d = value instanceof Date ? value : new Date(value);
    if (isNaN(d.getTime())) return fallback;
    p = intlParts(d);
  }

  const day = pad(p.day);
  const mon = MONTHS[p.month - 1];
  const year = p.year;
  let hours = p.hour;
  const minutes = pad(p.minute);
  const ampm = hours >= 12 ? 'PM' : 'AM';
  hours = hours % 12 || 12;
  const hh = pad(hours);

  return `${day}-${mon}-${year} ${hh}:${minutes} ${ampm}`;
}

/** Format a Date / ISO string as "08-Jun-2026" in IST. */
export function formatDate(value, fallback = '—') {
  if (!value) return fallback;

  let p = partsFromPlain(value);
  if (!p) {
    const d = value instanceof Date ? value : new Date(value);
    if (isNaN(d.getTime())) return fallback;
    p = intlParts(d);
  }

  return `${pad(p.day)}-${MONTHS[p.month - 1]}-${p.year}`;
}

/**
 * Build the value string for an `<input type="datetime-local">`.
 * Returns "YYYY-MM-DDTHH:MM" in IST wall-clock time.
 */
export function toDateTimeLocalInput(value) {
  if (typeof value === 'string') {
    const p = partsFromPlain(value);
    if (p) return `${p.year}-${pad(p.month)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}`;
  }
  const d = value instanceof Date ? value : new Date(value);
  if (isNaN(d.getTime())) return '';
  const p = intlParts(d);
  return `${p.year}-${pad(p.month)}-${pad(p.day)}T${pad(p.hour)}:${pad(p.minute)}`;
}

/** Add milliseconds to a datetime-local value, preserving IST/plain-time semantics. */
export function addMillisecondsToDateTimeLocal(value, msToAdd) {
  const base = plainValueToMs(value);
  if (Number.isNaN(base)) return '';
  return msToDateTimeLocal(base + msToAdd);
}

/** Round a plain datetime ms value up to the next 15-minute slot. */
function roundMsUpToQuarterHour(ms) {
  const quarter = 15 * 60 * 1000;
  return Math.ceil(ms / quarter) * quarter;
}

/** Default check-in datetime = current IST time, rounded up to next 15-min slot. */
export function defaultCheckinDatetime() {
  const p = intlParts(new Date());
  const ms = plainPartsToMs({ ...p, second: 0 });
  return msToDateTimeLocal(roundMsUpToQuarterHour(ms));
}

/** Default expected checkout = current IST check-in baseline + 24 hours. */
export function defaultExpectedCheckout() {
  return addMillisecondsToDateTimeLocal(defaultCheckinDatetime(), 24 * 60 * 60 * 1000);
}

/** Compute hours/nights between two plain IST datetime strings (or Date objects). */
export function hoursBetween(from, to) {
  const f = plainValueToMs(from);
  const t = plainValueToMs(to);
  if (Number.isNaN(f) || Number.isNaN(t)) return 0;
  return Math.max(0, (t - f) / 3600000);
}

/**
 * Lodge "nights" rule (24-hour day):
 *   nights = ceil(hours / 24), minimum 1.
 */
export function nightsBetween(from, to) {
  const hrs = hoursBetween(from, to);
  return Math.max(1, Math.ceil(hrs / 24));
}
