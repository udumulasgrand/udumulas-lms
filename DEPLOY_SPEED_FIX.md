# Deployment Speed Fix

## The problem
Deploys were taking ~10+ minutes and sometimes failing. The deploy logs showed
the **frontend `npm run build` taking 6m9s** and the backend `pip install`
taking 100s+.

Root cause: the entire Docker build (Vite frontend bundle + Python dependency
install) was running **on the EC2 instance itself**. On a small instance
(t3.micro-class, ~1 GB RAM) the Vite/Rollup minification of the single 958 kB
bundle thrashed against the memory limit and spilled into swap — turning a
~10-second build into 6+ minutes. The GitHub Actions runner, meanwhile, only
SSH'd in and did no real work.

The workflow also ran `docker builder prune -f` on every deploy, throwing away
the layer cache so nothing was ever reused.

## The fix

### 1. Build on the GitHub runner, not on EC2  *(the big one)*
`.github/workflows/deploy.yml` now builds both images on the GitHub-hosted
runner (4 vCPU / 16 GB) using `docker/build-push-action`, then ships the
finished images to EC2 (`docker save → gzip → scp → docker load`). **The EC2
box no longer compiles anything** — it just loads images and runs
`docker compose up -d`.

- Frontend build: **~6 min on EC2 → ~10-90 s on the runner.**
- Backend deps: all pin to prebuilt wheels, so the runner installs them in
  seconds instead of contending for CPU/IO on the small box.

### 2. Docker layer caching across runs
The build steps use `cache-from`/`cache-to: type=gha` (GitHub Actions cache).
Unchanged dependencies (npm + pip layers) are reused, so repeat deploys where
only app code changed are near-instant. *The first deploy after this change is
still a cold build with no cache; subsequent ones are fast.*

### 3. Smaller, split frontend bundle
`frontend/vite.config.js` now:
- uses the **esbuild** minifier (faster + far lighter on RAM than the default),
- disables sourcemaps in production,
- splits heavy vendor libs (`react`, `recharts`, and misc UI libs) into separate
  chunks via `manualChunks`.

The old single 958 kB chunk is gone; the largest chunk is now ~411 kB
(`recharts`, gzip 111 kB), and the rest are cacheable vendor chunks. This both
lowers peak build memory and improves browser caching. (`xlsx` is already
lazy-loaded by the app, so it stays out of the initial bundle entirely.)

### 4. Compose uses the pre-built images
`docker-compose.prod.yml` now tags the backend/frontend services with
`image: udumulas-lms-backend:latest` / `-frontend:latest` (matching what the
workflow loads). The `build:` blocks are kept for local/manual builds, but
because the workflow runs `up -d` **without** `--build`, compose uses the loaded
images and never rebuilds on EC2.

## What you need to do
Nothing new — the same GitHub secrets (`EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`)
and the same `.env.production` on the EC2 box. Just push to `main`.

The only behavioural note: the **first** deploy after adopting this will be a
normal cold build on the runner (no GHA cache yet). Every deploy after that
reuses the cache and is much faster.

## If you ever need to build manually on the box
The compose `build:` blocks still work, but you'd need the `backend/` and
`frontend/` source on the instance (the workflow no longer rsyncs them, since
the images already contain the code). To build locally:

```bash
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```
