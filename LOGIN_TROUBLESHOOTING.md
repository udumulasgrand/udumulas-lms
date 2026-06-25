# "Login failed. Please try again." — diagnosis & fixes

The login code itself was working (verified end-to-end: correct credentials
return a token, wrong credentials return a clear 401). The generic message was
masking the real cause and, in one case, actively contributing to it. Three
changes were made so login is robust and any failure is now self-explanatory.

## 1. The 401 redirect bug (most likely culprit)
The axios response interceptor redirected to `/login` on **any** 401 — including
the 401 returned for a wrong password during login itself. That triggered an
immediate full-page reload, wiping the error message before you could read it,
so every failed attempt just looked like a silent "Login failed".

**Fix:** the interceptor now ignores 401s from `/auth/login` and
`/auth/verify-otp` (those are expected "bad credentials" responses the Login
page should display), and only force-logs-out on 401s from other endpoints.

## 2. CORS hardening (silent block on a different origin)
With an explicit allow-list + `allow_credentials=True`, if `CORS_ORIGINS` didn't
exactly match the origin you load the app from (e.g. you set `http://localhost`
but browse to `http://<EC2-IP>` or a domain), the browser blocked the login
response and the frontend showed the generic error — with nothing in the backend
log, because the request actually succeeded server-side.

**Fix (`backend/app/main.py`):**
- If `CORS_ORIGINS` is unset or `*` → wildcard mode (`allow_origins=["*"]`,
  credentials off). Safe here because auth uses a header token, not a cookie.
- Otherwise → the explicit list **plus** a permissive `https?://.*` regex, so an
  origin that isn't listed verbatim still works instead of failing login.

You can now leave `CORS_ORIGINS` unset (or `*`) and login will work from any
origin. Set an explicit list only if you want to restrict it.

## 3. Diagnostic login errors
The Login page now distinguishes:
- **Server responded with an error** → shows the server's message, e.g.
  *"Invalid username or password"* or *"Account locked. Try again after HH:MM"*.
- **No response (network / CORS / server down)** → *"Cannot reach the server…"*.
- Other errors → the underlying message.

No more blanket "Login failed. Please try again." hiding the real reason.

## If you still can't log in, check in this order
1. **Password / lockout.** Default is `admin / Admin@1234`, but only on the
   *first* DB creation. After 5 wrong attempts an account locks for 15 minutes.
   The **admin account auto-unlocks on every backend restart**
   (`docker compose restart backend`), so a restart clears an admin lockout.
2. **Is the backend healthy?** `curl http://<host>/api/health` should return
   `{"status":"healthy"}`. If not, check `docker compose logs backend`.
3. **Is nginx proxying `/api`?** The frontend calls the relative path `/api/...`;
   nginx must forward `/api/` to the backend container (it does in
   `nginx/conf.d/default.conf`). A 502 here means the backend isn't up yet.
4. **Reset the admin password** if needed by setting `DEFAULT_ADMIN_PASSWORD`
   and recreating the user, or via the DB.
