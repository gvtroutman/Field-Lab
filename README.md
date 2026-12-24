# Field Lab 0.1

Extract the entire ZIP to a writable local folder. On Windows with 64-bit Python 3.12 installed, double-click Start.cmd. First launch downloads Python wheels into .venv. Two CPU workers start and the dashboard opens at http://127.0.0.1:8731. No subscription, account or cloud service is required. Closing the browser leaves jobs running. Use Ctrl+C in the console to stop. Restart from the same folder to resume. Keep one coordinator per data folder. Do not sync a live database.

On Linux or macOS use Python 3.12 in a virtual environment, run `python -m pip install -r requirements.txt`, then `python field.py`. Run `python verify.py` to check the queue and both modules without touching your data. On Windows use .venv\Scripts\python.exe after setup.

## Operations

- Start.cmd --workers 4 changes local process count. Start with two. Color completes at 1,291,467,969 checks. Shape continues until paused. In-flight batches finish after pausing. A disconnected worker's unfinished batch becomes eligible for reassignment after 120 seconds. Restarting reclaims all unfinished jobs. Workers appear in the dashboard for 12 seconds after a claim or idle poll. If a worker exits, restart it or relaunch the coordinator.
- Data lives in data/research.sqlite. Back up this file while stopped. It grows throughout continuous searches. Export archive includes all batch shortlists as JSON and may become large. Use a separate --data folder for new experiments or algorithm versions. The sample.json and FieldLab-Run01.html snapshot are from a separate run. Live counters start at zero.
- Shape mesh downloads use model units. Inspect and scale in your slicer before printing. Recreate an archived candidate from the project directory with the following command, substituting its seed and index.

    python -c "import modules; modules.model(20700000000000, 0).export('candidate.stl')"

Use an actual archived pair. Arbitrary indices may produce invalid meshes.

## Optional additional computers

Only connect trusted machines you administer. Use the same package and dependency versions on every worker. The coordinator binds only to loopback. If SSH access to the coordinator is already configured, run the following from another machine and leave the tunnel open.

    ssh -N -L 127.0.0.1:8731:127.0.0.1:8731 user@coordinator

In another terminal on that machine, from the extracted folder, run `Start.cmd --worker Desk03` or `python field.py --worker Desk03`. Enter the coordinator's private data/worker.key when prompted. Use unique labels. Never share this key publicly. A tunnel provides dashboard access too. Results are trusted, not independently recomputed. Do not expose the HTTP port directly. To revoke keys stop the coordinator and remove worker.key before restarting. Remote workers exit on connection failure and need relaunching.

## Research methods and limits

Shape Field uses geometry.py, context3d.py, comparisons.json and forms.json from your Shape Field repository at revision 1bd03b961ed760936fb133145d4cb08e88ab25c8. Each job uses seed 20700000000000 + job ID. It screens the first 48 procedural candidates at resolution 26, selects up to four by descriptor distance, checks solid meshes at 68, then applies the original assess routine for promising candidates including checks at 48 and 84. Reference bank size is 202 plus two gallery forms. Gap follows geometry.distances and can differ from nearest distance. The live list prioritizes passes and suppresses close descriptors within 0.22. Screen-only entries failed at least one filter. This is a faster subset of the original workflow. It does not run the full evolution, audit, literature review or publication stages.

Color Field ports the ColorField-Auto.html heuristic to NumPy and checks 64 adapting colors per batch against the full 33-level-per-channel field grid. Checks include weak chroma pairs skipped by scoring. The score is a projected change in approximate cone contrast weighted by chroma. Model assumptions and gains are experimental. The 17-level regression test checks against all twelve original winners in seed.json. See https://www.nature.com/articles/s44271-025-00331-5 for background on cone adaptation. Trial viewing is optional. Neither module establishes novelty.

To add a module, register a deterministic job function and optional job limit in modules.MODULES. Return the number checked and JSON candidate records. Add count validation and ranking in field.py and a panel in index.html. No downloaded code is executed by workers. This version uses CPU processes, SQLite and a small Python scheduler. No GPU runtime or external AI model is used.
