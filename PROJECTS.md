# Portable research projects

## First result from Home

1. On desktop **Home**, choose a field and predict the outcome. For example, choose Geometry and decide whether two shapes can have the same exposed area but different volumes. Choosing an answer opens the study without running it.
2. In **Investigate**, inspect the inputs and recording setting. **Replay locally** uses the installed method. Recording stores the full inputs and result in the local notebook. You can turn it off before running.
3. In **Analyze**, compare your prediction with the chart. The cube example has 22 exposed faces on each shape and volumes of five and six cubes. Choose **Download .qwxrk** to keep the replayable project. Your tutorial answer stays in the tab and is separate from the recorded project. Use **Add a note** to keep your interpretation.

Use **Discover** for the full library. **Reproduce** opens saved .qwxrk files and compares the original with a local replay. If the results differ, check the listed fields and preserve both results. **Publish** prepares local downloads for review. Nothing is posted automatically. **Notebook** resumes recorded work. Browser preferences remember the starter field and library filter when storage is available. Download unsaved drafts before closing the tab.

Use Ctrl K (Cmd K on Mac) to find a stage or experiment. Existing Explore and Research bookmarks still open Discover and Investigate.

## Test a prediction on the bench

From desktop Home choose **Physical experiments**. Use a single target condition per plan. Inspect the frozen geometry arrays before making measurements. Thermal entries are column heights in equal grid units. Water entries are horizontal steps per row, repeated for ten rows. Specify the physical scale, material, fixture, target exposure, stabilization or collection interval and how readings are averaged. The comparison uses the discovery screen's predicted gain and 5% relative thermal or five percentage point water threshold. These are dimensionless model comparisons. No conversion from simulated rainfall or conductance to a physical setting has been established.

1. Enter each instrument ID, calibration date, reference and check result. Supply the signed additive correction and a residual absolute error bound in the channel units. Use calibrated net heating power after losses, tared water masses and comparable steady or time-integrated readings. Freeze and save the JSON before collecting data. Retain a separate copy for review.
2. Download the randomized six-pair template. Fill it from the sensor log, preserving the header and row order. Each row is a summary of one trial. Keep original time series separately. Record a failure reason on any unusable row. Preserve unsuccessful runs. For a stopped experiment, mark remaining rows as unattempted and explain why. A mismatch in exposure or environment excludes the pair and leaves the verdict incomplete.
3. Save evidence JSON with the readings, failure log and results. Replay the file on the page or run `python physical_study.py evidence.json`. The mean of the individual worst-case gain intervals reflects the supplied measurement bounds. It does not cover model error or sampling uncertainty. Matching limits use corrected point readings. Pair standard deviation describes scatter across runs.
4. For replication, give a second team the same procedure and condition ID. Load the complete original evidence under **Optional first-run evidence** before freezing their plan. The correction is the first mean gain minus the original prediction. Test that fixed correction on fresh measurements and compare absolute residuals. Keep both files. Exact reuse of the training table is rejected, but team labels and file checks cannot establish independence, authenticity or collection time. Inspect the records and raw logs before claiming replication.

Files can contain identifying instrument or team details. The local page does not archive them automatically. Synthetic examples used by tests supply no physical evidence.

## Guided first experiment

1. In **Research desk → Portable projects**, select **New research project**. Choose water collection, astronomy, mathematics, geometry, engineering or field trials.
2. Write the question and prediction in your own words. The selected method determines the calculation. The lab does not interpret the text as a command or automatically decide whether your hypothesis is true.
3. For a first field trial, keep the synthetic measurements and choose **Review inputs → Run locally**. B exceeds A in two of three pairs. The mean change is 2 mL. Consider whether the two Hill observations should carry twice the weight of the single Lake observation.
4. Choose **Save with result**, then **Replay locally**. The evidence history records both events. Open the saved file and create a revision to preserve a link to the previous run.

## Plan with the research assistant

1. Choose **Research → Plan with assistant**. Enter a question such as “Does the mean increase exceed 5 mL across paired measurements?” and choose **Suggest a method**. The offline assistant matches keywords to the six guided templates. Check the proposed method yourself. A suggestion does not establish that the design answers your question.
2. Choose **Field trials**. For this exercise, use the synthetic sample. Write “The mean B minus A exceeds 5 mL” as your prediction. Choose **Greater than** and enter **5**. The lab evaluates the numeric rule, so update it if you change your prediction.
3. Answer the remaining **Worth running?** questions, described below, or choose **Skip to the design**. Then review the comparison, units and possible confounders. For a real study, import your measurements and provide their source.
4. Choose **Review inputs**. Check the exact method, sources, decision rule, inputs and recording preference. **Approve and run once** authorizes one local plugin call. It stops on success or error. A simulation call can evaluate a whole seeded batch. Additional runs require a new action.
5. In **Analyze**, inspect the draft conclusion. The synthetic mean increase is 2 mL, below the threshold. Edit the conclusion and, if recording was enabled, choose **Edit in notebook → Append entry**. Your approved plan appears in project notes. Only appended conclusions become notebook entries. A later revision inherits the original notes, so document any changes to the plan.

### Decide whether the study is worth running

Before the design, the assistant asks four questions, one per screen.

1. **What do you think will happen?** Set the prediction and the numeric rule that decides whether it was right.
2. **How sure are you?** Give a chance from 0 to 100% that the rule will be met. At 5% or below, or 95% or above, the lab warns that the run may teach you little.
3. **What would you do with the answer?** Describe your next action for each outcome. The lab warns you if both lead to the same action.
4. **Why answer this now?** Name what changed, such as a new tool, dataset or decision.

Warnings never block a run. Repeating a result that others rely on can be worthwhile even when you expect agreement. The action and timing answers start as examples, and the record marks any you leave unedited. The confidence slider has no default answer. Skipped questions are recorded as not answered.

The answers are saved in the project notes with the plan. After the run, the draft conclusion shows your stated chance and the action you planned for that outcome. The lab does not yet summarize forecasts across studies. **New research project** and **Import measurements** keep their shorter setup without these questions.

The questions draw on [On Taste](https://sciscape.io/taste) by Claire Wang.

### Compare evidence and choose a follow-up

Use **Draft prediction from rule** to turn the outcome and threshold into an editable hypothesis. Describe a competing explanation and the observation that would distinguish it. Recheck the text after changing the rule.

Review compares the plan with bundled examples and checks the latest 100 entries across local notebooks for the same plugin, method, requirements and inputs. A replay adds no independent evidence. The three most recent matches show their status and project digest. An earlier failure or mismatch removes the suggested budget shortcut until you investigate. Review itself runs no experiment.

Water, simulation, transit and cube studies can also show a related director recommendation and up to three cached titles. Shared words help identify papers to read. They establish neither agreement nor novelty. Review never searches online. **Save private evidence brief** keeps the comparison as JSON. Its fingerprint in the plan identifies the snapshot. Treat the snapshot as private because it can reveal research topics, dates and project fingerprints.

After a recorded rain or multisite paired run, **Review follow-up budget** opens the notebook without starting a calculation. Check the rain capture target or the proposed site exclusions. Choose 2–12 runs including the baseline. **Check baseline** lets you approve each subsequent run separately. **Approve full cycle** authorizes the displayed budget. A small budget can leave some sites untested.

### Optional model critique

The assistant works offline without credentials. For a second opinion, expand **Optional model critique** and supply a browser-accessible chat completions URL, model name and optional token. Loopback HTTP and HTTPS are supported. The provider must allow browser requests from your lab origin.

Review the destination before confirming each request. The browser sends your question, method and a fixed request for a prediction and confounder to that provider. Keep sensitive measurements out of your question. An external service can retain requests and charge for use. Its response is plain text and cannot run tools. The plan includes a labeled excerpt, model name and endpoint origin. Review them before sharing. The lab does not store the token in projects or notebooks.

## Keep a research notebook

The desktop lab starts a local notebook on the first recorded run. Check the recording box before running. Each entry keeps the question, prediction, method, sources, credit, notes, inputs and result. A replay difference preserves both outputs. Plugin validation failures on well-formed projects are recorded. Use **Failed attempt** to document earlier problems such as rejected imports.

1. After running, scroll to **Research notebook**. Choose an entry type, write an assumption, observation, conclusion or open question and select **Append entry**. Unsubmitted text and unrun edits are temporary.
2. Choose **Create revision**, change one assumption and run again. The old snapshot stays in the notebook. A repeated calculation is not an independent observation.
3. After restarting, choose a saved notebook and **Resume notebook** to inspect the last recorded project. Use **Create revision** to edit it. Opening a standalone project file separately starts a new notebook on its next recorded run.
4. Download **Markdown** or **HTML**, or use **Print / Save PDF** and select the PDF destination in your browser. **Research ZIP** includes both documents, entries.json with run receipts, and one portable .qwxrk file for each attempt. Extract and open an individual project to replay it. Failed attempts may need correction first.

For paired studies, compare the mean, median and sample standard deviation of B minus A. The chart counts increases, ties and decreases. Repeated measurements from the same site may be dependent. Explain the sampling assumptions in your own words before drawing a conclusion.

Read the [privacy and retention guide](EVIDENCE.md) before working with sensitive observations.

## Run a supervised research cycle

1. Record a **Water collection** study or **Field trials** study with at least two sites. Find **Research cycle** in its notebook. The baseline is the most recent recorded project. Each cycle gets its own local notebook containing the full data.
2. Set a budget of 2–12 runs including the baseline. **Check baseline** replays the result and pauses for review. **Approve next run** authorizes one follow-up. **Approve full cycle** or **Approve remaining runs** lets the browser request one experiment at a time until a stopping condition is met.
3. **Stop cycle** ends the study after any in-flight calculation. Closing the tab prevents further scheduling. Resume the cycle notebook to review pending work and approve the next step. A changed notebook requires a fresh review.
4. Read the final decision and checked results near the end of the notebook. The editor shows the last experiment, which may differ from the best one. Download **Research ZIP** for individual replay files and receipts.

Open **Evidence and decision** to inspect the assumption, competing explanation, proposed test, decision rule and limits. For water collection the score estimates expected information gain in bits assuming equally likely remaining thresholds, including an unreachable target when possible. For field trials the ranking measures influence. It gives no probability of replication.

Before each follow-up the assistant checks the latest 100 entries outside this notebook for identical inputs, method, plugin and requirements. Failed runs, mismatches, conflicting output hashes or unavailable history pause automatic approval. Review the cited project hashes, then stop or explain the retry and approve one run. A newly detected conflict pauses before spending a run. This window can miss older work.

**Decision rationale** records up to 600 characters with the next action, including a manual stop. The Research ZIP contains the full data and notes. Review them before sharing. In entries.json, each cycle.decision records the action, rationale, baseline hash, run hash when available, proposed input hash, recent references and explanation. The surrounding cycle records the budget, trials, approval mode and outcome.

**Water collection.** Choose a target percentage. The lab uses binary search over integer capacities from 5 through 50. For fixed routing, extra capacity cannot reduce flow at any outlet. A second implementation follows each channel and checks capture rounded to 0.01 percentage points. The baseline design reaches 60% at capacity 31. Try a smaller budget to see an unresolved search.

**Field trials.** The lab ranks sites by the absolute sum of deviations from the pooled mean change. It drops one site at a time from the original data until the mean changes sign, reaches zero or every site has been tested. An exact-ratio calculation on the supplied numbers checks the mean within absolute or relative tolerance of 1e-12 and requires the same sign. Repeated samples at one site may be dependent.

Both protocols stop on verification failure or exhaustion of the approved budget. They use fixed rules and local calculations. A matching arithmetic check cannot validate the model or establish causation.

## Import paired measurements

Choose **Research → Import measurements**. Open a UTF-8 CSV, TSV or JSON file, or select **Paste measurements**. For a spreadsheet, copy the header and data cells together and keep **Spreadsheet (tabs)** selected. To try the example below, select **CSV** and paste the block.

~~~csv
site,pair,A,B
Hill,1,42,48
Hill,2,44,46
Lake,1,45,43
~~~

For JSON use an array of records like `[{"site":"Hill","pair":"1","A":42,"B":48}]` or rows like `[["Hill","1",42,48]]`. Check the preview before running. Results describe the imported observations and do not establish causation.

Enter a prediction, measurement unit, source and reuse terms. Use anonymous site names and a unique pair ID within each site. Both measurements must use the same unit. The import request and finished project must each fit within 256,000 bytes including JSON formatting. Up to 5,000 pairs and 100 sites are supported.

### Map your own columns

Remove private columns before importing. **Map columns** and **Review inputs** send the full dataset to the local coordinator. Use 4 to 256 unique, nonempty headers. CSV supports quoted commas. For JSON objects, the first object's keys define the choices and all records must contain the selected fields. JSON arrays of positional rows use the fixed order shown above. Choose four distinct columns. The project keeps the selected fields, import format and mapping. Use string IDs to preserve leading zeros.

~~~csv
Location,Trial,After,Before,Ignore
Hill,01,48,42,omit
Hill,02,46,44,omit
Lake,01,43,45,omit
~~~

Choose Location for site, Trial for pair ID, Before for A and After for B. Enter mL and describe the synthetic source. Select **Review inputs**. Hill supplies two pairs and Lake supplies one, so Hill has twice the influence on the mean. Check the baseline and comparison before recording the run. These values give a mean B minus A of +2 mL. Reversing the columns changes the sign.

Review the counts, ranges and individual rows. If the import flags missing measurements or duplicate IDs, correct the source and retry. Record numbers start at the first data row. The lab shows up to eight record errors at once and rejects the entire import on error. Use **Run locally** and then **Save with result** in Analyze to download a replayable project.

### Share and check a recorded experiment

1. Enable notebook recording before **Run locally**. Add a note about sampling, missing observations and reuse terms. Review every revision for private data before sharing **Research ZIP**.
2. Open README.txt and notebook.html from the extracted ZIP. Project and data filenames use notebook entry numbers. The JSON data retains strings and numeric values. Load CSV identifiers as text. Formula-like identifiers cause CSV to be omitted. Failed runs stay in the history.
3. From a trusted updated lab folder run `python tools/check_pairs.py "path/to/research.zip"` with Python 3.12. This reads the ZIP directly, checks internal file hashes and recalculates the paired mean and direction counts. The checker accepts up to 128 MiB expanded. A recorded mismatch stops the check. Older ZIPs lack the checksum list.
4. For other methods open the numbered .qwxrk files in Portable projects and replay locally. A matching checksum cannot authenticate the sender. A repeat calculation cannot validate the sampling design.

## Interpret paired results

Run a field trial or replay a matching paired project. Read the two rows on the same horizontal scale. The dot marks mean B minus A in the original unit. A capped line shows a two-sided 95% Student?s t confidence interval. The dashed line marks zero. An interval spanning zero is compatible with changes in either direction under the model. It does not establish equivalence.

- **Every pair equally** uses all paired changes. Sites with more pairs contribute more. Correlation within sites can make this interval too narrow.
- **Every site equally** takes the mean change within each site and then averages those means. This answers a different question about the average site. It does not adjust the original pair estimate.
- **Paired Cohen?s dz** divides the pair mean change by the sample standard deviation of the changes. Positive values favor higher B readings. Whether a higher reading is desirable depends on the experiment.
- **Pair mean after each omission** recalculates the original pair mean after removing all observations from each site in turn. Inspect the largest shifts and check collection conditions before excluding observations. This exploratory check does not justify removing a site.

Each interval uses the mean plus or minus the 97.5th percentile of Student?s t with n ? 1 degrees of freedom times the sample standard deviation divided by ?n. The observations at that level must be independent and approximately normal for the small-sample model. Few sites, skew, unequal precision or repeated sampling can make interpretation difficult. A single observation or zero spread yields no interval. A single pair or zero spread in paired changes leaves dz undefined.

For the synthetic gutter example, the pair mean is +2 mL (95% CI ?7.94 to +11.94), while the two-site mean is +1 mL (95% CI ?37.12 to +39.12). Paired dz is 0.5. Leaving out Hill reverses the pair mean to ?2 mL. The direction depends on which sites contribute.

The Research ZIP includes analysis/NNNN.json for each computed or matching paired entry. It records sample sizes, means, sample standard deviations, interval endpoints, dz and omission results. Missing estimates are null. These summaries are derived when viewing or exporting. The original paired@1 replay comparison and the standalone checker verify the core result only. A replay adds no observations.

## Prepare a paired-trial manuscript

Record a paired trial or resume its notebook. Expand **Prepare a paired-trial manuscript** below the notebook viewer. Check the recorded question and revision. The exporter uses the last recorded project, even if the editor contains unsaved changes. A failed run or mismatch blocks the draft. To report a particular baseline after a research cycle, replay its saved project in a fresh notebook.

Choose a title, optional byline and figure color. Review the prefilled source field and supply the actual dataset citation, attribution and reuse terms. Choose **Download draft ZIP**. The local coordinator recomputes the original paired result and checks that the notebook has not changed. Draft settings are temporary.

- manuscript.md is editable. Keep figure-1.svg beside it. The figure uses a common scale centered at zero.
- software.bib cites the software base. provenance.json includes the recorded project hash, revision, statistical summaries and file checksums. Preserve the matching Research ZIP separately for replay.
- For editable Word, PDF and a 400 dpi figure, install requirements-manuscript.txt in the coordinator environment and select **Add Word, PDF and 400 dpi PNG**.

Review the question, prediction, units, byline and citation for identifying information. The draft omits individual rows, site identifiers and notebook notes, but small groups and free text can still disclose information. Verify sources and credit. Add sampling procedures, exclusions, study context and any required disclosures before submission. Exporting creates a local draft only.

## Create a study with advanced templates

1. Expand **Advanced templates** and select **paired@1** and **New project**. Replace the synthetic example with your own question, hypothesis and readings. Each row is a site name, pair ID, baseline A and comparison B. Both readings must use the stated unit.
2. Describe how you collected the readings, how to credit contributors and which reuse terms apply. Include limitations, failed attempts and any adjustments in the notes. Remove private identifiers before sharing.
3. Choose **Save draft** to keep the inputs or **Run locally** and **Save with result** to create a replayable file. The editor lives in the current tab. Save before leaving.
4. Open the downloaded file on another installation and replay it. Use **Create revision** to change the study. This increments the revision and clears the old result. Keep the original for comparison.

The paired plugin reports the average of B minus A across all pairs. Sites with more pairs carry more weight. This descriptive statistic alone cannot establish a causal effect. Matching a recorded calculation on shared inputs also leaves independent replication open.

## Command line

From the extracted folder with the core environment activated, run

~~~sh
python qwxrk.py list
python qwxrk.py inspect examples/cubes.qwxrk
python qwxrk.py run examples/cubes.qwxrk
python qwxrk.py new paired@1 -o draft.qwxrk
python qwxrk.py run draft.qwxrk -o recorded.qwxrk
python qwxrk.py run recorded.qwxrk
~~~

Edit the draft before recording a real study. The CLI refuses to overwrite existing output files. A draft run reports **computed**. A replay reports **match** or **mismatch**. Mismatches and invalid requests exit nonzero. The SHA-256 shown on inspection describes the normalized project contents. It does not identify the author.

## File contract

A version 1 file is one UTF-8 JSON object up to 256,000 bytes. Only the following keys are accepted. Each is required except **expected** and **parent**. See [evidence history](EVIDENCE.md) for replay receipts and review notes.

| Field | Meaning |
| --- | --- |
| format | Literal qwxrk/1 |
| plugin | Lowercase name and positive integer version, for example cubes@1 |
| revision | Integer from 1 through 999999 |
| parent | Optional lowercase SHA-256 of the previous recorded project. Older readers may reject this field. |
| question, hypothesis | Nonempty research statements |
| method, requirements | Exact descriptions supplied by the installed plugin |
| credit, sources, notes | Text fields that may be empty |
| inputs | One JSON object validated by the selected plugin at run time |
| expected | Optional result object for exact replay |

Text fields are limited to 4000 characters. JSON nesting is limited to 32 levels. Keys must be unique and numbers finite. Encode integers beyond the browser safe range as strings. Replay compares the compact, UTF-8, key-sorted Python JSON representation of result objects. Array order and numeric representation matter. Plugins should define any rounding needed for reproducibility.

## Build a plugin

Read [the complete spread example](examples/spread.py). A trusted Python file exports **register(registry)** and calls **registry.register(Plugin(...))** with a versioned ID, method, requirements, example and run function. The example supplies a question, hypothesis and inputs, plus optional credit, sources and notes. Choose a new version when the calculation, method or input contract changes.

The run function receives a copy of the input object. Validate types, units, ranges and resource limits before computing. Reject invalid data with ValueError and return a deterministic JSON object. Use small fixtures to check known answers and deliberate mismatches. Test the example from the project root with

~~~sh
python qwxrk.py --plugin examples/spread.py new spread@1 -o readings.qwxrk
python qwxrk.py --plugin examples/spread.py run readings.qwxrk
python field.py --plugin examples/spread.py
~~~

Stop any existing coordinator before starting the last command. Select **spread@1** in the dashboard. The example readings span three degrees. Repeat **--plugin** for additional trusted files. Duplicate IDs are rejected.

## Trust and scope

Opening a project sends its data to the local coordinator for inspection. Project files cannot install plugins or supply executable paths. An unavailable plugin leaves the file inspectable. The coordinator processes one portable project request at a time. Built-in plugins have bounded inputs and need no model or external service.

Explicitly loading a Python plugin executes it at startup with the coordinator's permissions. Only load reviewed code. There is no Python sandbox or automatic timeout. Keep large datasets and executable replay ZIPs in their existing workflows. A portable file records one study, its embedded inputs and optionally one result.
