# NetPulse dashboard

Start the FastAPI backend on `127.0.0.1:8000` from the `fastapiCapstone-` directory as described in its README. Then run:

```powershell
cd frontend
npm install
npm run dev
```

Open the URL printed by Vite. Its development server proxies `/api/devices` to the backend's `GET /devices` endpoint. The dashboard reads live data and does not modify devices. `npm run build` type-checks and builds the frontend; the Vite development proxy is not a production proxy.
