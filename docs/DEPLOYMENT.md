# TRACORA deployment

TRACORA does not auto-deploy. The Render Blueprint and Vercel configuration only prepare the services.

## Render backend

1. Create the PostgreSQL database in the Render dashboard or from `backend/render.yaml`.
2. Create a Render environment group named `tracora-secrets`.
3. Generate keys locally:

```bash
cd backend
python scripts/generate_keys.py
```

4. Add each generated secret to `tracora-secrets`. Never commit output.
5. Set `CORS_ORIGINS` to the exact Vercel HTTPS origin, for example
   `https://tracora.vercel.app`.
6. Set `FRONTEND_URL` to the same Vercel origin.
7. Set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_BUCKET=evidence-vault`,
   `STORAGE_BACKEND=supabase`, and `RATELIMIT_STORAGE_URI` to a persistent Redis URL.
8. Create the private Supabase bucket before starting evidence acquisition.
9. Create the Render services from `backend/render.yaml`. Render will provide
   `DATABASE_URL` from `tracora-db`.
10. Pre-deploy runs migrations and RBAC seeding. Do not run destructive database commands.

## Vercel frontend

1. Import the repository in Vercel.
2. Set the project root directory to `frontend`.
3. Set framework preset to Vite.
4. Add `VITE_API_BASE_URL=https://<render-service>.onrender.com/api/v1`.
5. Leave `VITE_API_WITH_CREDENTIALS=false` because authentication uses bearer JWT headers.
6. Do not add backend secrets or the Supabase service-role key to Vercel.
7. Build command: `npm run build`.
8. Output directory: `dist`.

## Required backend environment variables

| Variable | Required | Purpose |
|---|---:|---|
| `TRACORA_ENV=production` | Yes | Enables strict production validation |
| `DATABASE_URL` | Yes | Render PostgreSQL connection string |
| `SECRET_KEY` | Yes | Flask session/signing secret |
| `JWT_SECRET_KEY` | Yes | JWT signing secret |
| `RECOVERY_CODE_PEPPER` | Yes | Recovery-code hashing pepper |
| `MFA_ENCRYPTION_KEYS` | Yes | Fernet MFA key ring |
| `AUDIT_SIGNING_KEYS` | Yes | Ed25519 audit signing key ring |
| `STORAGE_BACKEND=supabase` | Yes | Forces persistent evidence storage |
| `SUPABASE_URL` | Yes | Supabase project HTTPS URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Yes | Backend-only Supabase storage credential |
| `SUPABASE_BUCKET=evidence-vault` | Yes | Private evidence bucket |
| `CORS_ORIGINS` | Yes | Exact Vercel origin |
| `FRONTEND_URL` | Yes | Exact Vercel origin |
| `TRUSTED_PROXY_COUNT=1` | Yes | Render reverse proxy count |
| `HSTS_ENABLED=true` | Yes | HTTP Strict Transport Security |
| `RATELIMIT_STORAGE_URI` | Recommended | Persistent Redis URL |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | As needed | Account email delivery |
| `MALWARE_SCAN_MODE=clamav` | Recommended | ClamAV scanning for uploads |

## Database migration

Render pre-deploy command:

```bash
cd backend
flask --app wsgi db upgrade
flask --app wsgi seed-rbac
```

Manual migration command from the Render Shell:

```bash
flask --app wsgi db upgrade
flask --app wsgi db current
```

Do not run test database recreation commands in production.

## Supabase storage

1. Create a private bucket named `evidence-vault`.
2. Do not expose the bucket publicly.
3. Keep `SUPABASE_SERVICE_ROLE_KEY` only in Render environment variables.
4. Backend download URLs are short-lived signed URLs.
5. Vercel must never contain the Supabase URL as a secret or the service-role key.

## Production validation

Before deploy:

```bash
cd backend
TRACORA_ENV=production \
DATABASE_URL=postgresql://<render-user>:<password>@<host>:5432/<database> \
SECRET_KEY=<strong-secret> \
JWT_SECRET_KEY=<different-strong-secret> \
MFA_ENCRYPTION_KEYS=<key-ring> \
AUDIT_SIGNING_KEYS=<key-ring> \
STORAGE_BACKEND=supabase \
SUPABASE_URL=https://<project>.supabase.co \
SUPABASE_SERVICE_ROLE_KEY=<service-role-key> \
SUPABASE_BUCKET=evidence-vault \
CORS_ORIGINS=https://<vercel-domain> \
FRONTEND_URL=https://<vercel-domain> \
flask --app wsgi check-security
```

After deploy:

```bash
curl https://<render-service>.onrender.com/api/health
flask --app wsgi audit-verify
```
