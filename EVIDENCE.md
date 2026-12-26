# Reading the evidence for a study

Open **Research desk > Portable projects**, choose **Open .qwxrk** and load [the water example](examples/water.qwxrk). The recorded result belongs to the file's author. Choose **Replay locally** to compare the local calculation with that record. Expand the new entry under **Evidence history**.

## What a result supports

| Entry | Interpretation |
| --- | --- |
| Hypothesis | A draft describes a question and inputs. No local result has been recorded for this draft. |
| Imported result | This file carries a claimed result. The local journal has no checks for this exact version. |
| Simulation or calculation | The lab computed a result. A simulation supports statements about the model and sampled candidates. |
| Replay matched | The same inputs reproduced the recorded numerical output under the portable format's exact JSON comparison. |
| Replay differed | Preserve the original file. Check the first differing fields, method, software versions and input data. |
| Cited review | A person reported independent replication, a physical test, a dispute, a refutation or a correction. Evaluate the reference and scope before accepting it. |

A successful replay cannot establish independent replication. A mismatch alone cannot refute the scientific hypothesis. Both positive and negative evidence remain visible. Any mismatch, dispute or reported refutation keeps a review warning on that revision even after a successful replay or correction.

## Exchange a peer review offline

**Author.** Run a project and save it with its result. Under Evidence history, expand **Exchange peer review** and select **Download review ZIP**. The ZIP contains study.qwxrk and instructions. The project includes all inputs, notes, credit and sources. Check consent and reuse terms first. A sanitized project needs its own run and review. Notebook entries and local evidence history stay on your machine.

**Reviewer.** Extract the ZIP, inspect study.qwxrk in Portable projects and compare the project ID against README.txt. Choose **Replay locally**. Under **Write a review**, disclose relationships, cite the evidence checked, describe any objections and propose a change or explain why none is needed. **Download review JSON** includes your latest local replay outcome, expected and observed result hashes and review text. Check the file before returning it privately. A mismatch can be reported. If replay cannot run, describe the blocker to the author separately.

**Author.** Open the original recorded project on an installation where it has been run. Choose **Import a returned review** and read the preview. Confirm the reviewer and any permission to retain their text. Only **Append to local history** records the report. Exact duplicates, inconsistent replay hashes and returns for other revisions are rejected. Reports are self-attributed. A consistent hash cannot establish who ran a calculation or whether they used independent data.

**Respond and revise.** Expand **Respond to this review** in the timeline. Record your decision, rationale and planned changes. Use **Show older events** for earlier reports. **Create revision** preserves a link to the prior project. Make changes, run and save the new project. Keep the old file and history. A response or later replay does not clear the old warning. Requests for changes, inconclusive reports and reported mismatches all keep a warning. Responses and reviews appear in history downloads. Obtain permission before redistributing those files.

## Add evidence from another study

1. Run or replay the project. Choose **Add a cited review**. Record the reviewer or team, an evidence reference, and what the observation supports or contradicts.
2. For independent replication, identify who collected fresh observations, the protocol, sample size, deviations, uncertainty and null results. For a physical test, describe the apparatus and calibration. Link a dataset or stable record that a reviewer can actually inspect.
3. For a correction, cite the earlier event and explain what changed. Use **Create revision** to change data, methods or hypotheses. A revision retains a reference to the parent and starts with its own history.
4. Save the project and use **Download history** for the separate JSON history. Review both files for private details before sharing. No upload occurs.

Citations and reviewer names are self-reported. The application does not authenticate identities, follow links, establish independence or endorse an external claim. A parent fingerprint identifies a claimed predecessor. It cannot prove authorship.

## Reproduce a check from the terminal

From the lab directory, use the core Python environment. The following commands use the dashboard's default data folder.

~~~sh
python qwxrk.py --evidence-dir data run examples/water.qwxrk
python qwxrk.py --evidence-dir data history examples/water.qwxrk
~~~

The first command records an event. The second reads the full history without running the study. Omit the directory on a run to return a receipt without storing it. If the coordinator uses a custom data folder, point the command at that same folder.

Each receipt includes UTC time, project and input fingerprints, recorded and observed result fingerprints, a versioned plugin ID, Python and operating system, selected loaded library versions and selected source file hashes captured at plugin registration. The complete project fingerprint includes metadata and the recorded result. Whitespace and key order are normalized. A changed credit or note starts a separate history. Source hashes cover the named files only. They do not capture the entire environment or prove a result correct.

Mismatches report a count and up to ten JSON pointers. For example, /B/area means the area in shape B differs. The lab checks exact serialized values, including numeric types. A platform rounding difference deserves investigation before drawing a scientific conclusion. The larger Research desk replay ZIP has a separate numerical tolerance policy.

## Privacy and retention

**Research notebooks store full project data.** Desktop recording starts enabled. Clear **Keep a local research notebook** before running, or clear the matching box in the guided review step, to skip these snapshots. The browser remembers this choice for the current address. Turning recording off leaves existing entries intact. The separate evidence journal still records receipts.

The coordinator stores notebooks in **notebooks.sqlite** in the run folder. Anyone with access to this coordinator can resume its notebooks. Avoid confidential inputs on a shared coordinator. A notebook ZIP includes all its snapshots, researcher notes and run receipts. Check the whole notebook before sharing. Cited reviews remain in the separate evidence history.

The dashboard writes receipts and review notes to evidence.sqlite in the run folder. Back up the folder while stopped. The journal stores fingerprints, differing paths and review text. Keep the original project files separately because a fingerprint cannot reconstruct inputs. The dashboard shows the newest 20 events, and history downloads include all events for that fingerprint.

The app appends events and provides no edit or delete action. Anyone with write access to the database or an export can modify it. Receipts are unsigned local records. To check a shared history, compare its project fingerprint with the one shown on opening the file, then run the project yourself. Treat attribution and external evidence as claims requiring review.
