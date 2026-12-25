# Field Lab 0.3

Extract the entire ZIP to a writable local folder. On Windows with 64-bit Python 3.12 installed, double-click Start.cmd. First launch downloads Python wheels into .venv. Two CPU workers start and the dashboard opens at http://127.0.0.1:8731. No subscription, account or cloud service is required. Closing the browser leaves jobs running. Use Ctrl+C in the console to stop. Restart from the same folder to resume. Keep one coordinator per data folder. Do not sync a live database.

On Linux or macOS use Python 3.12 in a virtual environment, run `python -m pip install -r requirements.txt`, then `python field.py`. Run `python verify.py` to check the queue and all eight modules without touching your data. On Windows use .venv\Scripts\python.exe after setup.

## Operations

- Start.cmd --workers 4 changes local process count. Start with two. Color completes at 1,291,467,969 checks. Shape continues until paused. In-flight batches finish after pausing. A disconnected worker's unfinished batch becomes eligible for reassignment after 120 seconds. Restarting reclaims all unfinished jobs. Workers appear in the dashboard for 12 seconds after a claim or idle poll. If a worker exits, restart it or relaunch the coordinator.
- Data lives in data/research.sqlite. Back up this file while stopped. It grows throughout continuous searches. Export archive includes all batch shortlists as JSON and may become large. Use a separate --data folder for new experiments or algorithm versions. The sample.json and FieldLab-Run01.html snapshot are from a separate run. Live counters start at zero.
- Shape mesh downloads use model units. Inspect and scale in your slicer before printing. Recreate an archived candidate from the project directory with the following command, substituting its seed and index.

    python -c "import modules; modules.model(20700000000000, 0).export('candidate.stl')"

Use an actual archived pair. Arbitrary indices may produce invalid meshes.

## Six additional searches

All six start enabled on first use, including when opening an older database. Existing Shape and Color settings and results are preserved. Workers rotate between enabled fields. Pause individual fields in the overview and select a tab to inspect its leaders. For a smaller CPU footprint use `Start.cmd --workers 1`. Worker count limits concurrency. There is no wattage limit.

Each batch attempts 32 candidates and archives up to three score leaders plus one diversity candidate with parameters and preview data. The dashboard keeps up to 12 distinct shortlisted records per field. Higher scores rank first within each field. Five searches sample 4,096 batches each (131,072 attempts per field). Emergence enumerates 8,192 batches (262,144 rules). A completed search stays complete on restart. Use a separate data directory for a fresh run. Adaptive searches depend on completion order. SQLite stores the exact proposed batches for replay.

| Field | Model and interpretation |
| --- | --- |
| Thermal | Twelve columns of fins on a fixed-temperature base. A steady 2D conduction solve uses unit internal conductance and 0.08 per exposed face. Score is heat flow divided by occupied area including the base. Airflow and mutual shielding are omitted. |
| Water | A 10 by 13 slope receives one unit of rain per cell. Channels carry up to 35 units per step, retaining 99% straight or 97% diagonally. Edge paths stay in bounds. Score is the fraction reaching the three central outlets. This tests runoff routing only. |
| Lattice | A planar 4 by 4 pin-jointed truss has unit axial rigidity and a fixed bottom row. Unit horizontal and vertical forces are distributed across the top. Score is reciprocal worst compliance divided by bar length. Unstable frames count as attempts and are discarded. Crossed bars have no joint at the crossing. Buckling and failure are omitted. |
| Acoustic | Four equal-area cavities with one circular neck each and 50 mm square faces. A parallel impedance model assumes sound speed 343 m/s, normalized resistance 0.5 and end correction 1.7 radii. Score averages normal-incidence absorption at 61 frequencies from 200 to 800 Hz. Actual losses need measurement. |
| Network | A ring of 12 sites on a unit circle plus two to eight chords. Score averages reachable pair fraction over all 66 two-site outages and subtracts 0.01 per unit of total link length. No traffic or capacity model. |
| Emergence | Binary rules use eight neighbors on periodic 20 by 20 grids. Each runs from three fixed starts. Score averages a Gaussian preference for 18% changed cells and 28% unlike adjacent pairs over steps 33 to 48. These targets are exploratory preferences. |

These scores screen hypotheses. They do not establish novelty, safety or measured performance. For an adaptive result, use the saved design in the archive. To replay it, replace the field and row in the example with the matching batch record.

    python -c "import json,research as r; name='thermal'; row=json.load(open('FieldLab.json'))[name]['top'][0]; v=r.genome(name,row); print(r.evaluate(name,v)[0], r.evaluate(name,v,True)[0])"

## How the searches learn

Thermal, Water, Lattice, Acoustic and Network combine two shortlisted designs and mutate their parameters. Each 32-attempt batch starts with up to 26 guided slots. Each batch without a new highest score moves one slot toward fresh exploration down to eight guided slots and increases the mutation probability up to 35%. Repeated proposals trigger fresh sampling. Network designs keep two to eight chords. The three highest scores and one additional distant design per batch enter selection. Nine parent positions favor score and three favor distance from already selected designs. Distance is mean absolute parameter difference normalized by each parameter range. A novel design here only differs from the current parent pool.

The proposals and cohorts tables retain designs, parent snapshots and origins across restarts. Earlier batches can only contribute their saved shortlists. The scheduler rejects repeated encoded designs, including reordered acoustic cavities. Symmetrical layouts can still be equivalent. Leases reuse the original proposals. Upgrade all remote workers with the coordinator. For a full checkpoint, back up the stopped database. JSON exports contain shortlists and summary statistics.

Open the comparison on each card for the control score and changed condition. The coordinator recomputes a separate condition from each shortlisted design without using it in parent selection. These are sensitivity checks in the same model, not experimental confirmations. Thermal uses a flat plate, Water straight channels, Lattice a fully braced grid, Acoustic four identical cavities, Network an unmodified ring and Emergence Conway?s Life. Color and Emergence retain exhaustive coverage. Shape retains its independent resolution checks and reference bank.

## Roman observations

The optional Roman panel analyzes a fixed public archive snapshot. Run `python -m pip install astroquery==0.4.12 pyarrow astropy scipy` in a separate environment, then `python roman.py` from the project directory. This caches four source catalogs in data/sky and builds report.json. Reload the dashboard to see it. The scan works offline once cached. The dashboard serves the report from its active data directory. Keep the original Parquet files because commissioning products may be reprocessed.

[MAST Roman data access](https://roman-docs.stsci.edu/roman-news-hub/roman-data-access-faq) lists commissioning program 1059. The report records filenames, skycell 160m57x49y36 and band order. Source labels are local to each catalog. Mutual nearest matches must fall within 0.12 arcsecond of F062. Every detection must be point-like with neighbor distance above one arcsecond, zero image, warning and PSF flags, and signal-to-noise at least ten in both PSF and aper04 photometry.

For each method, subtract magnitudes in the F062/F087 and F106/F129 pairs. Rank by the smallest of the four deviations from the respective field medians divided by 1.4826 times median absolute deviation. Keep scores at least two. This is a heuristic red-tail screen with correlated measurements, no extinction correction and no formal significance or novelty claim. The matched population excludes sources undetected in any filter. Review the sky positions, images and other catalogs before interpretation.

## Optional additional computers

Only connect trusted machines you administer. Use the same package and dependency versions on every worker. The coordinator binds only to loopback. If SSH access to the coordinator is already configured, run the following from another machine and leave the tunnel open.

    ssh -N -L 127.0.0.1:8731:127.0.0.1:8731 user@coordinator

In another terminal on that machine, from the extracted folder, run `Start.cmd --worker Desk03` or `python field.py --worker Desk03`. Enter the coordinator's private data/worker.key when prompted. Use unique labels. Never share this key publicly. A tunnel provides dashboard access too. Results are trusted, not independently recomputed. Do not expose the HTTP port directly. To revoke keys stop the coordinator and remove worker.key before restarting. Remote workers exit on connection failure and need relaunching.

## Research methods and limits

Shape Field uses geometry.py, context3d.py, comparisons.json and forms.json from your Shape Field repository at revision 1bd03b961ed760936fb133145d4cb08e88ab25c8. Each job uses seed 20700000000000 + job ID. It screens the first 48 procedural candidates at resolution 26, selects up to four by descriptor distance, checks solid meshes at 68, then applies the original assess routine for promising candidates including checks at 48 and 84. Reference bank size is 202 plus two gallery forms. Gap follows geometry.distances and can differ from nearest distance. The live list prioritizes passes and suppresses close descriptors within 0.22. Screen-only entries failed at least one filter. This is a faster subset of the original workflow. It does not run the full evolution, audit, literature review or publication stages.

Color Field ports the ColorField-Auto.html heuristic to NumPy and checks 64 adapting colors per batch against the full 33-level-per-channel field grid. Checks include weak chroma pairs skipped by scoring. The score is a projected change in approximate cone contrast weighted by chroma. Model assumptions and gains are experimental. The 17-level regression test checks against all twelve original winners in seed.json. See https://www.nature.com/articles/s44271-025-00331-5 for background on cone adaptation. Trial viewing is optional. Neither module establishes novelty.

To add a module, register a deterministic job function and optional job limit in modules.MODULES. Return the number checked and JSON candidate records. Add count validation and ranking in field.py and a panel in index.html. No downloaded code is executed by workers. This version uses CPU processes, SQLite and a small Python scheduler. No GPU runtime or external AI model is used.

## Citizen science and the Zooniverse review desk

Open the dashboard at /#citizen. Four local searches read public observations and published classifications. The project buttons open the official volunteer sites. No accounts, classifications, notes or candidate submissions are sent to those sites. Source and SIMBAD links open external services. Local notes and decisions use browser storage for this dashboard origin. Export reviews before changing ports or browsers. The server archive includes the completed search reports. It does not include local reviews or original FITS and Parquet files.

For a new installation on Windows run the following in the project folder before starting Field Lab. On Unix use .venv/sky/bin/python for the last two commands.

    python -m venv .venv/sky
    .venv/sky/Scripts/python -m pip install -r requirements-sky.txt
    .venv/sky/Scripts/python roman.py

When this environment and the Roman report are present, the coordinator starts one additional CPU process for a bounded queue. Each of four rounds scans one NEOWISE field, a group of TESS light curves, 1,000 Galaxy Zoo records and one Roman band paired with another. There is a 20-minute break between rounds. Pause searches lets the current round finish and persists across restarts. Completed reports are reused. The original eight simulations have separate pause controls. No new rounds run after all 16 reports exist. Optional downloads use public archive endpoints and are cached in data/sky. If a report is missing, check data/sky/citizen.log. To replay a round in a separate folder, copy its input catalogs and cached files, omit the corresponding output JSON files, then run the sky interpreter with citizen.py FOLDER ROUND where ROUND is 0 to 3.

- Backyard Worlds uses IRSA NEOWISE-R W2 single exposures in 85 arcsecond cones. Require signal-to-noise of at least six and zero contamination flags. Group observations by gaps over 45 days and cluster at least three detections within 1.5 arcseconds. Link first and last visit positions with consistent magnitudes and require support on at least six visits and 55% of all visits. Fit a line and reject median residuals above 0.85 arcsecond. This favors bright objects visible at both endpoints. It ignores parallax. The first two fields were selected around known movers and serve as controls. Inspect the full images before interpreting a track.
- Planet Hunters TESS reads quality-zero SPOC data from MAST. Each round includes an anchor TIC and up to two other TICs selected by archive directory order. Fit a box to median-detrended corrected flux at periods from 0.8 to 9 days. Check individual event depths in raw and corrected flux and compare periods against NASA Exoplanet Archive pscomppars by TIC within 1%. Both flux estimates use the same exposures. Every star gets a strongest period even for noise. No false-alarm threshold, centroid vetting or eclipsing binary rejection is implied.
- Galaxy Zoo uses the first 4,000 rows of the [Galaxy Zoo 2 Hart et al. 2016 release](https://data.galaxyzoo.org/), based on Willett et al. 2013. Review the four closest smooth versus features vote splits per block with at least 30 classifications and combined fraction at least 95%. Images come from SDSS DR18. These are historical votes, not live Zooniverse subjects.
- Roman Galaxy Zoo uses the same program 1059 skycell as the red source study. It screens for isolated extended sources with clean image and warning flags, Kron signal-to-noise above 20, centers within two pixels in adjacent search bands and semimajor axes within a factor of two. Inspect the largest five per batch on the MAST preview. This is a downsampled context image, unsuitable for fine morphology. A source may recur in different bands. The project button opens the official Roman Commissioning Images workflow.
- The Zooniverse review desk collects pending and follow-up items from all four screens. Evidence links retain source URLs, measurements and review decisions. Do not treat a detection, a split vote or the absence of a direct period match as evidence of novelty.
