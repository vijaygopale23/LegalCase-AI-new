# LegalCase-AI

LegalCase-AI is an academic case management and legal technology project for citizens and advocates in India. Phase 1 provides separate private workspaces, case management, and an administrator queue for manual advocate verification.

## Run on Windows

Install Python 3.11 or later and Node.js 20.19 or later with npm. From the project directory, run the following in PowerShell or Command Prompt.

```powershell
.\setup.cmd
.\.venv\Scripts\python.exe -m scripts.seed_demo
.\start.cmd
```

Setup installs packages and generates a random secret in the root `.env` if the file is missing. The seed step is optional, repeats safely for the same demo accounts, and is limited to development mode. Startup runs Vite on http://127.0.0.1:5173 and FastAPI on http://127.0.0.1:8000. Open the Vite address in a browser. The startup terminal handles Ctrl+C. If the API fails to start, check `data/logs/backend-error.log` and confirm ports 8000 and 5173 are free.

To run each service in its own terminal after setup, use these commands from the project directory.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

```powershell
Set-Location frontend
npm.cmd run dev
```

Vite proxies `/api` to FastAPI, so the browser uses a single origin. During development, API health and reference docs are available at http://127.0.0.1:8000/api/health and http://127.0.0.1:8000/api/docs. Non-read API requests require the `X-LegalCase-Request: 1` header. Authenticated requests use the session cookie set by login.

## Fictional demo accounts

| Portal | Email | Password |
| --- | --- | --- |
| Citizen at `/citizen/login` | `citizen.demo@example.com` | `LCAI-Demo-2026!` |
| Verified advocate at `/advocate/login` | `advocate.demo@example.com` | `LCAI-Demo-2026!` |
| Pending advocate at `/advocate/login` | `advocate.pending@example.com` | `LCAI-Demo-2026!` |
| Administrator at `/admin/login` | `admin.demo@example.com` | `LCAI-Admin-Demo-2026!` |

The sample cases, names and enrolment details are fictional. Use the pending demo account to try the verification workflow with the demo administrator.

## Provision a separate administrator

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin --name "Local Administrator" --email admin@example.com
```

The script prompts for a password and creates a dedicated administrator account. Sign in at http://127.0.0.1:5173/admin/login. Review submitted enrolment details against the relevant Bar Council record before approving an account. The application records who approved the profile and when. Pending advocates can already work on their own cases.

## Configuration and data

Root `.env` values follow [.env.example](.env.example). Environment variables set by the process take precedence.

| Variable | Use |
| --- | --- |
| `APP_ENV` | Defaults to `development`. Production mode disables development API docs and requires secure cookies. |
| `JWT_SECRET` | Random signing secret of at least 32 bytes. Keep the same value across restarts to retain existing sessions. |
| `SESSION_MINUTES` | Session lifetime between 5 and 480 minutes, default 120. |
| `COOKIE_SECURE` | Use `false` for local HTTP and `true` with HTTPS. |
| `DATABASE_PATH` | SQLite file, default `data/legalcase.sqlite3`. |
| `PRIVATE_STORAGE_PATH` | Reserved directory for later private document storage, default `data/private`. |

Relative paths resolve from the project root. The API creates the schema and private directory when it starts. Preserve the SQLite file to retain account and case data. The frontend serves its own files only. Document upload and storage handling are planned for Phase 2.

JWTs live in HttpOnly, SameSite=Strict cookies. Logout revokes the corresponding database-backed session. The API checks current database permissions for every protected resource. Owners can read and change their own cases. Verified advocates with a case membership have read-only access. The administrator role can review advocate accounts and has no case access. Invitation creation and acceptance are planned for a later phase.

## Checks and production assets

From the project directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -q backend/tests
Set-Location frontend
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

The build writes static files to `frontend/dist/`. For a local production-build preview, run `npm.cmd run preview` in `frontend` with the API running. The preview address is http://127.0.0.1:4173. Any deployment needs a separate HTTPS server or reverse proxy with SPA fallback and same-origin routing for `/api`. The Windows launcher is for local development. Rollup uses its published WebAssembly build for compatibility with Windows Application Control. [Rollup architecture](https://github.com/rollup/rollup/blob/master/ARCHITECTURE.md)

## Scope

Future tools are labelled in the interface. `TASKS.md` tracks document intake, the guided interview, retrieval, graphs, evidence review, drafting, invitations and messaging. This academic prototype is for educational use. Use fictional information in development and consult a qualified advocate for legal advice.

The built-in image generation tool created the cover photograph in `frontend/public/courthouse.webp` from this prompt.

> Photorealistic editorial website hero photograph for a restrained, modern Indian legal technology platform. Landscape 4:3 crop. Close view of a historic Indian civic courthouse facade in warm pale sandstone, with three monumental fluted or Ashokan-inspired stone columns, deep recessed shadow behind the columns on the right, subtle ornamental horizontal stone frieze, bright natural daylight from upper left. Angle from below across the colonnade, architectural detail fills the frame, slight atmospheric warmth, desaturated natural ivory, taupe and olive-brown palette. Fine texture and beautiful craftsmanship, crisp but subtle editorial color grading. No people, no signs, no lettering, no logos, no text, no graphic overlays. This is a generic fictional civic building photographed realistically.
