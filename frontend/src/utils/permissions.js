/**
 * Permission catalogue — kept in sync with backend app/auth.py ALL_PERMISSIONS.
 * Grouped by module for the Staff permissions editor.
 */

export const PERMISSION_GROUPS = [
  {
    module: "Check-ins",
    key: "checkins",
    perms: [
      { id: "checkins.read", label: "View check-ins" },
      { id: "checkins.write", label: "Create check-ins" },
      { id: "checkins.checkout", label: "Process checkout" },
    ],
  },
  {
    module: "Bookings",
    key: "bookings",
    perms: [
      { id: "bookings.read", label: "View bookings" },
      { id: "bookings.write", label: "Create / edit bookings" },
    ],
  },
  {
    module: "Customers",
    key: "customers",
    perms: [
      { id: "customers.read", label: "View customers" },
      { id: "customers.write", label: "Create / edit customers" },
    ],
  },
  {
    module: "Rooms",
    key: "rooms",
    perms: [
      { id: "rooms.read", label: "View rooms" },
      { id: "rooms.write", label: "Edit rooms / status / tariff" },
    ],
  },
  {
    module: "Housekeeping",
    key: "housekeeping",
    perms: [
      { id: "housekeeping.read", label: "View housekeeping" },
      { id: "housekeeping.write", label: "Manage housekeeping" },
    ],
  },
  {
    module: "Maintenance",
    key: "maintenance",
    perms: [
      { id: "maintenance.read", label: "View maintenance" },
      { id: "maintenance.write", label: "Manage maintenance" },
    ],
  },
  {
    module: "Billing",
    key: "billing",
    perms: [
      { id: "billing.read", label: "View billing / invoices" },
      { id: "billing.write", label: "Edit billing" },
    ],
  },
  {
    module: "Reports",
    key: "reports",
    perms: [{ id: "reports.view", label: "View reports & analytics" }],
  },
  {
    module: "Shifts",
    key: "shifts",
    perms: [
      { id: "shifts.read", label: "View shifts" },
      { id: "shifts.write", label: "Open / close shifts" },
    ],
  },
  {
    module: "Alerts",
    key: "alerts",
    perms: [{ id: "alerts.read", label: "View alerts log" }],
  },
];

export const ALL_PERMISSIONS = PERMISSION_GROUPS.flatMap((g) =>
  g.perms.map((p) => p.id)
);

// A sensible default front-desk set (mirrors backend DEFAULT_STAFF_PERMISSIONS).
export const DEFAULT_STAFF_PERMISSIONS = [
  "checkins.read", "checkins.write", "checkins.checkout",
  "bookings.read", "bookings.write",
  "customers.read", "customers.write",
  "rooms.read",
  "housekeeping.read", "housekeeping.write",
  "maintenance.read", "maintenance.write",
  "billing.read",
  "reports.view",
  "shifts.read", "shifts.write",
  "alerts.read",
];

/**
 * Which permission gates each nav route. Admins bypass all of these.
 * Routes not listed here are visible to every authenticated user
 * (e.g. dashboard).
 */
export const ROUTE_PERMISSION = {
  "/rooms": "rooms.read",
  "/customers": "customers.read",
  "/checkins": "checkins.read",
  "/bookings": "bookings.read",
  "/alerts": "alerts.read",
  "/reports": "reports.view",
};

export function hasPermission(user, permission) {
  if (!user) return false;
  if (user.role === "admin") return true;
  if (!permission) return true;
  return Array.isArray(user.permissions) && user.permissions.includes(permission);
}
