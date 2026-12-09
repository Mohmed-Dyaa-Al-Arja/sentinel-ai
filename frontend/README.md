# Sentinel AI front end

Vite + React + TypeScript + Tailwind. Nine screens from the design, English and Arabic
(full RTL), wired to the FastAPI backend.

```bash
npm install
npm run dev      # http://127.0.0.1:5173, proxies /api to http://127.0.0.1:8000
npm run build    # production bundle in dist/
```

VITE_API_PROXY overrides the dev proxy target; VITE_API_BASE sets the API base path.

Screens: /login /register /dashboard /projects /projects/:id /scans /scans/:id
/scans/:id/findings /findings /findings/:id /reports /scans/:id/report /status /settings
