# TRACORA Frontend

Digital Forensic Investigation & Evidence Management Platform — web console.

## Stack and the HTML/CSS/Bootstrap/JS-first split
| Layer | Used for |
|---|---|
| HTML5 + CSS3 (`src/styles/tracora.css`) | Design system: tokens, shell, panels, tables, forms, timeline, status, modals |
| Bootstrap 5.3 (+ Icons) | Grid, utilities, form/dropdown foundations (dark theme, heavily overridden) |
| Vanilla JS (`src/scripts/`) | Toasts, sidebar, copy-to-clipboard, live table filter, password meter/toggle, drag highlight, idle timer (event delegation, no React state) |
| React (+ react-router, axios) | Routing, auth state, API-bound pages, modals, upload / verification / custody components |
| Vite / npm / Node | Tooling |

## Commands
```
npm install
npm run dev        # dev server
npm run build      # production build -> dist/index.html (single file, hash routing)
```
Configure the API with `VITE_API_BASE_URL` (default `http://localhost:5000/api`) or at runtime via
"API connection" on the login screen (stored in localStorage; non-secret).
`VITE_API_WITH_CREDENTIALS=true` enables cookies if the backend uses HttpOnly-cookie auth.
The Flask backend must allow this origin via CORS.

## IMPORTANT — the backend contract is UNVERIFIED
The backend source was not available when this was built. Only the route module names were known
(acquisition, audit, auth, case, custody, dashboard, evidence, investigator, mfa, report, transfer, user).
All paths, methods and payload field names are assumptions concentrated in **`src/services/endpoints.js`**.
1. Start the backend, open `#/diagnostics` (no login required) and press "Probe routes".
2. Fix any path/method in `endpoints.js`; adjust payload keys in the page that sends them if needed.
Response parsing is tolerant (field aliases, raw-record viewers) but not guaranteed.

## Security notes
A JWT (if returned in JSON) is kept in `sessionStorage` only. No secrets are bundled. Server text is rendered via
React or `textContent`. A 401 clears the session. Route guards are UX only; the backend is the authority.
Verification verdicts are shown exactly as the backend reports them; unrecognised responses are displayed as "unknown",
never as success. Hashes shown are the server's; the browser's SHA-256 is a comparison aid only and is never sent or substituted.

## Known limitations
- Endpoint paths, role names (admin = role containing "admin"), the MFA login-challenge fields and metadata field names are assumed.
- No notification preferences or multi-session management (no matching backend route identified).
- Security monitoring is a client-side keyword filter over the audit log.
- Local pre-upload hashing is limited to 512 MB (browser memory).
- Report formats (pdf/csv/json) depend on backend support.
- No automated unit tests are included.
