# AI Suggestions Endpoint — Backend Integration Guide

## What was added (AI side)

A new **`GET /suggestions`** endpoint on the AI API (`http://<ai-host>:8000/suggestions`).

It fetches capacity data from the backend, feeds it to the LLM, and returns short actionable suggestions for the admin
(e.g. "increase capacity at Terminal A", "consider closing Terminal C", etc.).

### How it works

1. AI calls these **3 existing backend endpoints** (authenticated as admin):
   - `GET /api/analytics/overview` — system-wide stats
   - `GET /api/analytics/capacity/utilization?startDate=...&endDate=...` — per-terminal utilization for the week
   - `GET /api/analytics/terminals/all/day-summary?date=...` — slot-level breakdown **for each day of the week** (Mon–Sun)
2. Combines all 7 days of data into a weekly snapshot
3. Sends it to the LLM with a prompt asking for 3–6 structured suggestions
4. Returns the suggestions as a **JSON array of objects** (not plain text)

### AI Endpoint

```
GET http://<ai-host>:8000/suggestions
Header: X-API-Key: <AGENT_API_KEY>
```

**Response:**

```json
{
  "suggestions": [
    {
      "priority": "high",
      "icon": "🔴",
      "category": "Increase Capacity",
      "terminal": "Terminal A",
      "suggestion": "Terminal A exceeded 90% utilization Mon–Wed. Add 2 extra slots or extend hours on weekdays."
    },
    {
      "priority": "medium",
      "icon": "🟡",
      "category": "Day Pattern",
      "terminal": "All Terminals",
      "suggestion": "Weekend utilization drops below 15% across all terminals. Consider reducing Saturday/Sunday capacity."
    },
    {
      "priority": "low",
      "icon": "🟢",
      "category": "Close Terminal",
      "terminal": "Terminal C",
      "suggestion": "Terminal C averaged 8% utilization all week. Consider temporarily closing it."
    }
  ],
  "generated_at": "2026-02-07T14:30:00.000000"
}
```

**Each suggestion item has:**

| Field        | Type   | Description                                                            |
| ------------ | ------ | ---------------------------------------------------------------------- |
| `priority`   | string | `"high"`, `"medium"`, or `"low"`                                       |
| `icon`       | string | Emoji: 🔴 high, 🟡 medium, 🟢 low                                      |
| `category`   | string | Action label (e.g. "Increase Capacity", "Close Terminal", "Rebalance") |
| `terminal`   | string | Terminal name, or "All Terminals" / "System-wide" if general           |
| `suggestion` | string | 1–2 sentence actionable recommendation with specific numbers           |

Suggestions are **sorted by priority** (high first, then medium, then low).

---

## What the backend needs to do

### 1. Proxy route for the frontend

The frontend should NOT call the AI API directly. Add a proxy route in the backend:

```typescript
// src/routes/suggestion.routes.ts
import { Router } from "express";
import { authenticate, authorize } from "../middleware/auth";
import { Role } from "@prisma/client";
import { getSuggestions } from "../controllers/suggestion.controller";

const router = Router();

// ADMIN only
router.get("/", authenticate, authorize(Role.ADMIN), getSuggestions);

export default router;
```

### 2. Controller that calls the AI API

```typescript
// src/controllers/suggestion.controller.ts
import { Response } from "express";
import { AuthRequest } from "../middleware/auth";

const AI_API_URL = process.env.AI_API_URL || "http://localhost:8000";
const AI_API_KEY = process.env.AI_API_KEY || "";

export const getSuggestions = async (req: AuthRequest, res: Response) => {
  try {
    const response = await fetch(`${AI_API_URL}/suggestions`, {
      method: "GET",
      headers: {
        "X-API-Key": AI_API_KEY,
      },
    });

    if (!response.ok) {
      const error = await response.text();
      console.error("AI suggestions error:", error);
      return res
        .status(response.status)
        .json({ error: "Failed to fetch suggestions" });
    }

    const data = await response.json();

    // data.suggestions is an array of { priority, icon, category, terminal, suggestion }
    return res.json({
      suggestions: data.suggestions,
      generatedAt: data.generated_at,
    });
  } catch (error: any) {
    console.error("Get suggestions error:", error);
    return res.status(500).json({ error: "Failed to get suggestions" });
  }
};
```

### 3. Mount the route in `app.ts`

```typescript
import suggestionRoutes from "./routes/suggestion.routes";

// Add after other routes (inside the CSRF-protected block)
app.use("/api/suggestions", suggestionRoutes);
```

### 4. Add environment variables

In the backend `.env`:

```
AI_API_URL=http://<ai-host>:8000
AI_API_KEY=5ErsCfCzpyW7lF752XVCurLjNyqiBxvK
```

### 5. Endpoints the AI depends on (already exist, no changes needed)

| Endpoint                                   | Method | Access         | Used for                                                    |
| ------------------------------------------ | ------ | -------------- | ----------------------------------------------------------- |
| `/api/analytics/overview`                  | GET    | ADMIN          | System-wide counts                                          |
| `/api/analytics/capacity/utilization`      | GET    | ADMIN/OPERATOR | Weekly utilization rates                                    |
| `/api/analytics/terminals/all/day-summary` | GET    | ADMIN/OPERATOR | Daily slot-level data (called 7x, once per day of the week) |

These are all **read-only GET** endpoints that already exist. No backend changes needed for them.

---

## Summary

| Task                                     | Who          | Status |
| ---------------------------------------- | ------------ | ------ |
| `GET /suggestions` on AI API             | AI team      | Done   |
| Proxy route `GET /api/suggestions`       | Backend dev  | TODO   |
| Controller calling AI API                | Backend dev  | TODO   |
| Mount route in `app.ts`                  | Backend dev  | TODO   |
| Add `AI_API_URL` / `AI_API_KEY` env vars | Backend dev  | TODO   |
| Frontend integration                     | Frontend dev | TODO   |
