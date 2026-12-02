# ResearchNest frontend

React 18 + TypeScript + Vite + Tailwind CSS. All data comes from the Django API under `/api`.

## Run locally

Start the Django backend first (port 8000), then in a second terminal:

```
cd implementation\code\frontend
npm install
npm run dev
```

Open http://localhost:5173. Vite forwards every `/api` request to Django, so sessions and CSRF work
exactly as in production.

`npm run build` creates `dist/`, which Django serves in production (see the root `Dockerfile`).
