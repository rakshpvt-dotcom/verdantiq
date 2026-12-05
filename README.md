# VERDANTIQ (Flask + SQLite Web App)

    .\.venv\Scripts\python.exe app.py        # http://127.0.0.1:5000 (Web Dashboard + API)
    .\.venv\Scripts\python.exe test_api.py   # API & UI smoke test

Web UI: `GET /` serves the dashboard (`templates/index.html`, `static/styles.css`, `static/app.js`).
Endpoints: `GET /api/health`, `GET /api/summary`, `GET/POST /api/food`, `DELETE /api/food/<id>`,
`GET/POST /api/ewaste`, `PATCH/DELETE /api/ewaste/<id>`, `GET/POST /api/energy`, `DELETE /api/energy/<id>`,
`POST /api/analyse`, `GET /api/recommendations`, `PATCH /api/recommendations/<id>`, `GET /api/scores`,
`POST /api/sample` (simulated data), `POST /api/reset`.

Files: `app.py` (routes, validation, SQLite), `engine.py` (forecasts, scores, ranking), `sample.py` (simulated data).
Scoring: Food = 100 - 4 x waste%; E-waste = recovered share; Energy = 100 - 2 x weekly rise% - 5 x unusual days.
Overall = 0.35 Food + 0.30 E-waste + 0.35 Energy (provisional weights).
