BIOASTRA communications and supplies backend patch

Files in this patch:
- app/routes/comms.py: GET /api/comms/link and GET /api/comms/queue
- app/routes/supplies.py: inventory, usage, manual usage logging, astronaut tasks and task completion
- app/main.py: updated router registration

Installation:
1. Stop the backend with Ctrl+C.
2. Extract this ZIP into the BIOASTRA project root and allow app/main.py to be replaced.
3. Keep your existing app/routes/crew.py, app/routes/auth.py, app/routes/admin.py, app/routes/status.py and all existing app files.
4. Restart: python -m uvicorn app.main:app --reload --port 8000

Notes:
- Existing SQLite schema already defines inventory, usage_log, tasks, task_supplies and packets.
- Communications currently reports the baseline delayed Mars link (22 minutes one-way). The frontend adds live DSN/NOAA context.
- The queue endpoint returns packets already stored in the packets table. It does not fabricate packets.
- Seeded inventory is loaded by the existing database seeding code.
