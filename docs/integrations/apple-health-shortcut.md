# Apple Health → Nexo with an iOS Shortcut

Nexo stores daily Apple Health totals that the owner's iPhone sends once a day (ADR 0017). Nothing reads them yet: Baymax v2 (Block 12) will use them for baselines and readiness. Ingestion is **off until `HEALTH_INGEST_TOKEN` is set**.

## 1. Turn it on

1. Generate a long random token on your computer, for example with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Set it as `HEALTH_INGEST_TOKEN` in the backend's environment: Render in production, or your local `.env` for development. Restart the backend.
   The backend refuses to start if the token is shorter than 32 characters.
3. Keep the token only in the Shortcut.
   - It never expires, so change the value on the backend if the phone is lost, or after you **share the Shortcut** (an iCloud link or a screenshot includes the header). The old token then stops working at once, and nothing else is affected.
   - Only send it to the `https://` backend URL, never over plain `http://`.

## 2. The request

```http
POST https://<your-backend>/api/v1/health/ingest
X-Health-Token: <token>
Content-Type: application/json

{"samples": [
  {"metric": "steps", "day": "2026-12-22", "value": 8423},
  {"metric": "sleep_minutes", "day": "2026-12-22", "value": 431}
]}
```

| `metric` | What to send | Accepted range |
|---|---|---|
| `steps` | sum for the day | 0–150,000 |
| `active_energy_kcal` | sum for the day, kcal | 0–10,000 |
| `exercise_minutes` | sum for the day | 0–1,440 |
| `sleep_minutes` | time asleep, night ending that morning | 0–1,440 |
| `resting_heart_rate` | the day's value (average if several), bpm | 20–250 |
| `hrv_ms` | average HRV (SDNN), ms | 1–500 |

- `day` is your local date (`YYYY-MM-DD`).
- Sending a day again replaces its value, so it is safe to re-run.
- Each request takes at most 500 samples, and the backend accepts at most 5,000 in a rolling 24 hours.
- Dates more than one day ahead (the phone's local date can be ahead of UTC) and dates more than 400 days back are rejected.
- The response is `{"received": n, "stored": n, "updated": n}`.
- Errors: 403 means the token is wrong or not set. 422 means a value is out of range, a field is unknown or a date is outside the window. 429 means the daily limit is reached.

## 3. Build the Shortcut

The actions are from the Shortcuts app's **Health** and **Web** categories. Their names can differ a little between iOS versions, so check each step on your phone.

1. **Date:** add *Date* (Current Date). Then *Adjust Date* to subtract 1 day, so the Shortcut sends yesterday's complete totals. Then *Format Date* with the custom format `yyyy-MM-dd`.
2. For each metric:
   - Add *Find Health Samples*: Type = Steps (or Active Energy, Exercise Minutes, Sleep Analysis, Resting Heart Rate or Heart Rate Variability), with a start date on yesterday.
   - Add *Calculate Statistics* on the samples' values: **Sum** for steps, energy and exercise; **Average** for resting heart rate and HRV.
   - For sleep, keep only the *Asleep* samples, add up their durations and convert to minutes.
3. Build a *Dictionary* for each metric with `metric`, `day` and `value` (value as a Number). Add each one to a *List* and wrap the list in a Dictionary under the key `samples`.
4. Add *Get Contents of URL*:
   - URL: `.../api/v1/health/ingest`
   - Method: POST
   - Headers: `X-Health-Token` = your token
   - Request Body: JSON, the dictionary from step 3
5. Optionally add *Show Result* while testing, to see `stored` and `updated`.
6. **Automation:** in Automation, create a *Time of Day* automation (for example 09:00) and set it to **Run Immediately**, so it doesn't wait for a tap.

## 4. Check that it works

Run the Shortcut by hand. Then, signed in as the owner, open `GET /api/v1/health/samples?days=14` (for example from the API docs at `/docs`) and confirm yesterday's values are there.

The backend on Render sleeps when idle, so the first request of the day may take close to a minute and the Shortcut can time out. Run it again: re-sending a day is harmless. To backfill, change the *Adjust Date* step, run it once per missing day, then set it back.

## 5. Privacy

Health data is private. The endpoint stores only these daily numbers and logs no values. The token can only write. Reading needs the owner's account. Use only your own data, and never commit real values as test data or fixtures.
