# API reference

Base path: `/api/v1`

| Method | Path | Role / purpose |
|---|---|---|
| POST | `/auth/login` | Authenticate; returns bearer token |
| GET | `/me` | Authenticated identity and tenant |
| POST | `/ai/chat` | Authenticated local AI chat (`language`: `en` or `bn`) |
| POST | `/documents` | Admin/compliance role; add tenant knowledge |
| POST | `/financial/transactions/analyze` | Risk/fraud analyst; demo heuristic |
| GET | `/financial/alerts` | Authenticated tenant alerts |
| PATCH | `/financial/alerts/{id}` | Analyst/admin updates review status |
| GET | `/admin/overview` | Institution/platform admin counts |

Interactive OpenAPI is available at `/docs` in development.
