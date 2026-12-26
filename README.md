<a href="https://lab.qwxrk.com/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/reverse.svg">
    <img src="brand/foundation.svg" width="420" alt="Qwxrk Lab - Research and Development Foundation">
  </picture>
</a>

# Qwxrk Lab 0.5

[Qwxrk Lab](https://lab.qwxrk.com/) is a research and development (R&D) foundation. We build open-source tools so researchers can share experiments and check each other's results.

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

Each batch attempts 32 candidates and archives up to three score leaders plus one diversity candidate with parameters and preview data. The dashboard keeps up to 12 distinct shortlisted records per field. Higher scores rank first within each field. Five searches sample 4,608 batches each (147,456 attempts per field, including 512 follow-up batches beyond the original 4,096), then run 16 hill-climbing jobs of 4,096 attempts. Emergence enumerates 8,192 batches (262,144 rules). A completed search stays complete on restart. Use a separate data directory for a fresh run. Adaptive searches depend on completion order. SQLite stores the exact proposed batches for replay.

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

## Shape gallery

Open /#gallery. It lists every Shape Field geometry pass whose descriptor is more than 0.22 from a higher-ranked one. Pick a shape, set the longest side, read the print checks, then download an STL in mm or add it to Model Bench. Wall thickness is the second percentile of inward distances from 3,000 surface points. The file is turned to the best of 26 directions for steep overhang and plate contact. These are estimates, so check the slicer preview. Favorites are saved in the database.

Add to Model Bench writes print files to data/prints, registers a new numbered revision, exports it and takes a picture. It never changes an earlier build. Publish runs the Model Bench publish script, which puts every unpublished build online. Set MODEL_BENCH if the viewer is not in Documents/Codex/model-viewer.

## Design goals

Open /#goals. Both tools use physical sizes and produce closed, printable solids. They are separate from the Thermal and Acoustic searches, whose scores use simplified units.

- **Sound tile.** Four resonators in a 100 mm tile, chosen for average absorption over your pitch range within your depth. Hole losses follow Maa (1975) with end corrections, in place of the fixed resistance of 0.5 used by Acoustic Field. Holes range from 2 to 20 mm wide and 2 to 20 mm long. The model assumes sound arriving straight on, rigid walls and airtight seams. The Measure step stores real resonance readings beside the predictions.
- **Heat sink.** Tests every fin count, thickness and height in the grid for upright plate fins in still air, using Bar-Cohen and Rohsenow (1984) channel convection and fin efficiency. Radiation, contact resistance and the outer faces of the end fins' channels are not modeled separately.

## Adaptive search

**Hill climbing.** After the 4,608 broad batches, each of the five design searches runs 16 climbing jobs. A climb changes one or two parameters at a time, keeps anything at least as good and restarts when stuck. Even jobs start from random designs, so their results compare fairly with the broad search. Odd jobs start from saved leaders. The Learning panel on each lab shows the best score and number of tries for each method.


Run `python -m unittest -v` and `python verify.py` to check the learning system and original evaluators. Update all workers together. Back up the stopped coordinator database before upgrading. Existing jobs, counters and leaders remain in place. New tables store observations and models. Old shortlists lack the discarded candidates. To seed models on an existing stopped installation, run `python replay_learning.py data`. It recomputes 16 evenly spaced completed jobs per eligible untrained lab, using saved proposals for adaptive labs. It leaves counts and leaders unchanged. It skips labs with any samples or insufficient replayable jobs. A completed color grid stays complete. Use a fresh --data folder for a new experiment.

After 12 batches containing observations, each of the eight simulation modules fits 16 bootstrapped ridge regressions using NumPy on CPU. The coordinator refreshes the model every four observed batches using at most the most recent 128. A final color batch also triggers a refresh after warmup. Workers receive numerical weights only. SQLite stores training observations and model state in the same transaction as the accepted job. Archive export includes features, observations, coefficients and weights.

- **Shape Field.** The plain rule advances the four strongest coarse gaps. After warmup every fourth job also applies the learned rule to the same candidates, checks both sets of picks and records geometry passes for each. The learned rule is used for other jobs only after 100 paired jobs show it ahead by more than two standard errors. The Shape tab reports the comparison. In the learned rule one slot keeps the largest gap, one maximizes predicted gap plus ensemble disagreement, one maximizes the prediction alone and one favors disagreement (uniform exploration every fourth job). Features are nearest coarse descriptor gap and four entries in the resolution-26 descriptor. Axis, radius, fold and area refer respectively to the scaled first principal spread, median normalized radius, median radial-normal alignment and log scaled surface area. The target is the catalog gap at resolution 68, zero for a missing or invalid mesh. Only candidates sent for fine checks receive labels. A large gap alone does not imply a geometry pass.
- **Color Field.** Each label is the strongest nonnegative eligible score for one adapting RGB triplet scaled to [0,1]. Initial batches are spread across the grid. Later, in each five assignments, three prioritize the largest predicted peak plus disagreement, one prioritizes disagreement and one follows the spread schedule. All unclaimed ranges remain eligible. The scanner still checks every pair once in the completed count. This changes time to a possible leader, not the cost of finishing the grid.
- **Five design searches.** After warmup, each set of four slots keeps one original draw, one high-disagreement pick and two high predicted score plus disagreement picks. Each model-directed slot compares four proposed designs before the exact simulation. Duplicate retries fall back to normal draws. Unstable trusses receive zero. Inputs summarize fin heights and steps, channel routing, bracing, resonator geometry or chord coverage. Only evaluated designs train the next model.
- **Emergence.** Birth and survival counts plus three rule bits predict the final score. The queue prioritizes up to 48 available batches ahead, favoring uncertainty every fifth assignment and taking the oldest remaining range every fifth assignment. Each of the 262,144 rules remains eligible exactly once.
- **Symbolic regression.** A forward search fits a constant plus up to four terms chosen from variables, pairwise products, squares and square roots of absolute values. It admits a term only when it improves the Bayesian information criterion. The resulting equation is an empirical approximation within the sampled domain.

The dashboard reports mean absolute error on the newest roughly 20% of complete batches in the window. Both evaluation models and the constant training-mean baseline use only the older batches. After evaluation the production surrogate refits on the whole window. The displayed formula stays fitted to the older subset. Disagreement is a heuristic. Adaptive selection biases the sample, so these diagnostics cannot establish discovery, generalization to all inputs or speedup. Color scores describe a computational model, not observer reports.

## Research methods and limits

Shape Field uses geometry.py, context3d.py, comparisons.json and forms.json from your Shape Field repository at revision 1bd03b961ed760936fb133145d4cb08e88ab25c8. Each job uses seed 20700000000000 + job ID. It screens the first 48 procedural candidates at resolution 26, selects up to four with the policy below, checks solid meshes at 68, then applies the original assess routine for promising candidates including checks at 48 and 84. Reference bank size is 202 plus two gallery forms. Gap follows geometry.distances and can differ from nearest distance. The live list prioritizes passes and suppresses close descriptors within 0.22. Screen-only entries failed at least one filter. This is a faster subset of the original workflow. It does not run the full evolution, audit, literature review or publication stages.

Color Field ports the ColorField-Auto.html heuristic to NumPy and checks 64 adapting colors per batch against the full 33-level-per-channel field grid. Checks include weak chroma pairs skipped by scoring. The score is a projected change in approximate cone contrast weighted by chroma. Model assumptions and gains are experimental. The 17-level regression test checks against all twelve original winners in seed.json. See https://www.nature.com/articles/s44271-025-00331-5 for background on cone adaptation. Trial viewing is optional. Neither module establishes novelty.

To add a module, register a deterministic job function and optional job limit in modules.MODULES. Return the number checked and JSON candidate records. Add count validation and ranking in field.py and a panel in index.html. No downloaded code is executed by workers. This version uses CPU processes, SQLite and a small Python scheduler. No GPU runtime or external AI model is used.

## Citizen science and the Zooniverse review desk

Open the dashboard at /#citizen. Four local searches read public observations and published classifications. The project buttons open the official volunteer sites. No accounts, classifications, notes or candidate submissions are sent to those sites. Source and SIMBAD links open external services. Notes and decisions are saved in data/research.sqlite, so they are the same on every port and browser. Reviews from an older version move out of a browser the first time it opens the dashboard and never replace a saved review. The server archive includes the completed search reports and reviews. It does not include original FITS and Parquet files.

For a new installation on Windows run the following in the project folder before starting Field Lab. On Unix use .venv/sky/bin/python for the last two commands.

    python -m venv .venv/sky
    .venv/sky/Scripts/python -m pip install -r requirements-sky.txt
    .venv/sky/Scripts/python roman.py

When this environment and the Roman report are present, the coordinator starts one additional CPU process for a bounded queue. Each of four rounds scans one NEOWISE field, a group of TESS light curves, 1,000 Galaxy Zoo records and one Roman band paired with another. There is a 20-minute break between rounds. Pause searches lets the current round finish and persists across restarts. Completed reports are reused. The original eight simulations have separate pause controls. After all 16 reports exist, planet screening continues as described below. Optional downloads use public archive endpoints and are cached in data/sky. If a report is missing, check data/sky/citizen.log. To replay a round in a separate folder, copy its input catalogs and cached files, omit the corresponding output JSON files, then run the sky interpreter with citizen.py FOLDER ROUND where ROUND is 0 to 3.

- Backyard Worlds uses IRSA NEOWISE-R W2 single exposures in 85 arcsecond cones. Require signal-to-noise of at least six and zero contamination flags. Group observations by gaps over 45 days and cluster at least three detections within 1.5 arcseconds. Link first and last visit positions with consistent magnitudes and require support on at least six visits and 55% of all visits. Fit a line and reject median residuals above 0.85 arcsecond. This favors bright objects visible at both endpoints. It ignores parallax. The first two fields were selected around known movers and serve as controls. Inspect the full images before interpreting a track.
- Planet Hunters TESS reads quality-zero SPOC data from MAST. Each round includes an anchor TIC and up to two other TICs selected by archive directory order. Fit a box to median-detrended corrected flux at periods from 0.8 to 9 days. Check individual event depths in raw and corrected flux and compare periods against NASA Exoplanet Archive pscomppars by TIC within 1%. Both flux estimates use the same exposures. Every star gets a strongest period even for noise. This survey applies no false-alarm threshold. Planet screening does.
- Galaxy Zoo uses the first 4,000 rows of the [Galaxy Zoo 2 Hart et al. 2016 release](https://data.galaxyzoo.org/), based on Willett et al. 2013. Review the four closest smooth versus features vote splits per block with at least 30 classifications and combined fraction at least 95%. Images come from SDSS DR18. These are historical votes, not live Zooniverse subjects.
- Roman Galaxy Zoo uses the same program 1059 skycell as the red source study. It screens for isolated extended sources with clean image and warning flags, Kron signal-to-noise above 20, centers within two pixels in adjacent search bands and semimajor axes within a factor of two. Inspect the largest five per batch on the MAST preview. This is a downsampled context image, unsuitable for fine morphology. A source may recur in different bands. The project button opens the official Roman Commissioning Images workflow.
- The Zooniverse review desk collects pending and follow-up items from all four screens. Evidence links retain source URLs, measurements and review decisions. Do not treat a detection, a split vote or the absence of a direct period match as evidence of novelty.


## Planet screening

After the first survey, `transits.py` rechecks its 11 stars and then examines up to 112 more, eight per batch with five-minute breaks. Results are kept in data/sky/transits-N.json and each two-megabyte light curve is deleted after use. The first survey's files stay. A star whose strongest signal comes mostly from one dip is searched again with that dip masked, twice at most. Each dip then has to pass these checks.

| Check | Rule |
| --- | --- |
| Stronger than noise | Mean depth over the scatter of dip-length averages, times the root of the dip count, is at least 7 and 1.25 times the best upward blip |
| Seen at least three times | Three covered dips, or a repeat in every other sector checked |
| Not the star itself varying | No smooth variation with Lomb-Scargle power above 0.1 within 5% of half, one or two times the dip period |
| Alternate dips match | Odd and even depths agree within three sigma or 20% |
| No second eclipse | No four-sigma dip half an orbit later that is over a tenth as deep |
| Every dip contributes | At least three quarters of dips are over 30% of the median depth |
| Planet-sized | Implied width below twice Jupiter's, using the star size in the file |
| Repeats in another sector | Up to two more sectors show the dip near the same period at strength 7 and half to twice the depth. Only run for dips that fail nothing else |

The four confirmed planets in the first survey (WASP-73 b, Pi Mensae c, L 98-59 c and TOI-270 c) pass every check the data can decide, and the thresholds were adjusted with them in view, so they are not an independent test. At random periods in five stars without known planets, the repeat check gave a false match in 1 of 200 trials. Survivors are leads. Centroid shifts, nearby stars and stars below the search period range are not checked.

## Learning from the sky archives

The sky interpreter runs `sky_learning.py data/sky` after each new round. It can also run separately on cached data. The first run requests up to 48 small SDSS reference cutouts selected at fixed intervals from Galaxy Zoo 2. Review subjects are excluded from that reference set. The model file data/sky/sky-models.json persists the coefficients, diagnostics and estimates. The server archive includes it as skyModels. Predictions describe measurements, never the probability of a discovery.

| Workflow | Estimated quantity | Evaluation groups |
| --- | --- | --- |
| Backyard Worlds | Error of a two-visit linear forecast from magnitude, previous step and visit gap | 90-day time bins |
| Planet Hunters TESS | Raw dip depth from corrected depth, duration and period | Stars |
| Galaxy Zoo | Feature or disk vote fraction from image brightness, contrast and asymmetry | Pairs of SDSS references |
| Roman Galaxy Zoo | Semimajor axis in a second filter from first-filter shape, brightness and filter | Spatial strips |
| Roman red sources | Long-wavelength color from the shorter-wavelength color | Catalog blocks of 24 |

Each fit needs at least 12 measurements in four groups. The last roughly 20% of groups test the equation and ensemble against a training-mean baseline. The displayed estimates are from the full fit and may include training subjects. For tracks and light curves, the card summarizes multiple estimates by their median. Repeated measurements and same-field targets are correlated. Reported errors only describe the selected archive sample.

The review queue preserves explicit follow-ups. Among pending subjects, models beating their constant baseline prioritize large absolute residuals plus ensemble spread, scaled by baseline error. Similar local decisions in the same project increase priority for follow-ups and decrease it for likely artifacts or known objects. The red source panel has a separate model-priority button. These policies reorder human inspection without removing archive rows or changing physical measurements.
## Research desk

Open /#research for the latest comparison or /report.html for a printable copy. /package.zip contains the report, study inputs, results, literature records, software and replay instructions. Run analysis refreshes the local snapshot. A separate single-threaded CPU process also checks every 15 minutes for updated sky models or a snapshot older than six hours. The latest bundle replaces the previous one. Save a download to retain a version. The main queue and counters are untouched. For an offline rebuild use `python studies.py data` while no other report build is running.

- **Literature.** The optional --literature argument used by the background process requests up to 12 works per topic from Crossref using fixed public search phrases. The cache lasts 30 days. No candidate records or user notes are sent. Up to three DOI records per topic are compared with the feature vocabulary using titles and extracted metadata terms. The references are leads for further reading. No full-text review or novelty determination is performed. Missing references are marked and old caches retain their retrieval dates.
- **Hypotheses.** Within the latest 96 simulation batches or the sky model's observation groups, the first two thirds supply the feature, cutoff and direction. The remaining groups measure whether the association repeats. The bootstrap resamples whole blocks, retaining their internal dependence. Groups can still share ancestry, input data or model selection. Treat the intervals as exploratory. The desk draws 192 additional designs per engineering field, separately seeded and outside the queue. Rebuilding uses the same draws for comparison. The archive's groups list feature values followed by the target.
- **Transfer.** The first cross-field study learns the direction of the endpoint coverage effect in the network simulator. It tests that direction on a different domain using pairs of trusses. Every pair compares the lowest and highest coverage among eight random draws, discarding ties. Cable length, brace length and link counts are fixed within each field. Geometry still varies. Read signs within fields instead of comparing score magnitudes across fields.
- **Replication.** Recheck up to three leaders per simulation and all available sky review rows. Methods include independent mesh edge counting, cone projections, iterative heat balance, matrix routing, force equilibrium, power balance, graph traversal and convolution. Sky checks cover motion fits, raw and corrected event depths, Galaxy Zoo vote totals, source matching and flux ratios. These are numerical checks of specified quantities on shared data. The aperture comparisons, vote checks and raw event windows cannot replace new observations.
- **Replay.** Extract the ZIP and run `python replicate.py` with NumPy and SciPy installed. Compare replayed.json against results.json. Inputs include the captured case geometry, grouped observations, fresh design vectors, paired graphs and source identifiers. The solver replay works without the original database or archive access. It does not re-download observations or reproduce the initial image processing. Tests run through `python -m unittest -v`, `python verify.py` and the sky interpreter's `verify_sky.py`.
