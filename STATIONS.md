# qwxrk lab research stations

This station kit performs fixed network, lattice, water or thermal simulations. No review invitations, raw measurements or station keys are bundled. Inspect the files and confirm the kit source before running. Use Python 3.12 and install the pinned dependencies with python -m pip install -r requirements.txt.

## Coordinator

In the main project run python research_grid.py and open http://127.0.0.1:8750/. The warehouse of pinned evidence is the existing private review database. Choose a director nomination and create one campaign per finding. The administrator and station endpoints listen on loopback only. The separate queue is in data/grid.sqlite. Do not expose the admin port or forward the ordinary lab coordinator.

Enroll each station separately. Copy the displayed key once and transfer it privately. Revoke the station if a key is lost. Give the station operator a trusted copy of the numerical kit and agree on the campaign fingerprint. Revocation releases unfinished work and preserves submitted evidence. Pausing stops new leases and lets assigned work finish.

## Worker

The worker always connects to 127.0.0.1. On the coordinator machine run python station_node.py --watch and enter the station key when prompted. For a separate computer use an already authorized private SSH connection to the coordinator, for example

    ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8751:127.0.0.1:8751 username@coordinator

Confirm the SSH host identity with the administrator. Leave that session open and run the same worker command on the remote computer. The coordinator checks the Host header, so use the same port at both ends. No SSH server or firewall rule is configured by this software. Stop the worker with Ctrl+C. Without --watch it exits when no job is immediately available.

## Interpretation

The first 12 batches of eight pairs replay the original director findings. The remaining 12 test 96 new pairs sampled under the original cost constraints with prior transfer and director designs excluded. Choices are frozen before scoring. Only the assigned designs, model setting, method and lease are sent to a station. Each batch requires two different station credentials using different solver implementations. Leases last 120 seconds. The coordinator compares both answers within 1e-8 and checks historical scores where available. A disagreement stops new leases and withholds the pooled result. Retain and investigate disputed returns.

The two-sided exact sign test excludes ties. The mean advantage over uniform random selection includes ties at zero and uses the selected design score minus the average of the two scores. The descriptive interval resamples design pairs. The p value applies to one seeded challenge and is unadjusted across campaigns. The same seed is not an independent repeat. Shared methods, operator identity and hardware independence require separate review.

## Replay

Extract an exported campaign into its own directory, inspect its scripts and run python research_grid.py --replay campaign.json. Compare its ID with the separately saved commitment. A partial replay checks only submitted batches. A complete result requires all 48 returns. Station IDs are codes, not verified identities. A local demonstration counts only as a software check. Results never change rankings, publication status or scientific maturity.

## Phase 20 sensitivity audit

Save the registration fingerprint separately before enrolling stations. It binds the campaign ID, settings, decision rule, analysis code and local registration time. Local timestamps do not establish an externally witnessed registration. Existing campaigns with enrolled stations or issued work and local demonstrations are treated as retrospective.

Opening the dashboard or exporting a completed campaign triggers local replay and analysis. Until every batch agrees, the audit withholds all pooled results. Each model setting uses the same 96 fresh pairs and the original frozen choices. All available local solvers must agree within tolerance. An audit failure leaves the original returns available through Download without audit.

For each setting the two-sided exact sign test discards ties. Holm correction controls the family of settings in this campaign at 0.05. Support requires adjusted p at most 0.05, more wins than losses and positive mean gain. A reversal requires the same significance threshold with more losses and negative gain. Any reversal takes precedence. Limited support means some settings passed and others were inconclusive. The bootstrap intervals are descriptive, with no simultaneous coverage guarantee. Reusing pairs across settings cannot establish independent replication, and the tests do not correct for selection across campaigns.

The replay ZIP includes raw scores, the largest loss at each setting when present, and the registration under campaign.json. Run the replay command above and compare both fingerprints with your saved records. Replay recomputes the sensitivity results when included. A raw export omits this analysis.

## Phase 21 counterexample research

Open the station dashboard or export a completed campaign to run one local follow-up. An incomplete or disputed campaign cannot enter this step. The study lists every pair that lost at any audited setting. Feature differences suggest possible explanations, without identifying a physical cause.

The candidate rules prefer higher or lower values of each alternative feature, either on all decisive comparisons or when the original feature differs by one. Original ties remain ties. Thermal studies also consider the number of exposed edges, counting one horizontal edge per column plus every exposed vertical edge. All candidates use the original nominal scores. A revision must fix more errors than it introduces and increase mean score. The largest mean increase wins, with generation order breaking ties. No qualifying candidate or insufficient unique designs stops the experiment.

The coordinator saves the hypothesis, original and revised predictions, and 96 new pairs before scoring. Identity exclusions cover training, prior challenges, archived pairs and both station panels. The demonstration and live follow-ups reserve separate sets. Each setting uses the same pairs and local solver checks. A positive change means the revised selection beat the original on that pair. The sign test excludes unchanged outcomes and differences within tolerance. Holm correction covers the panel settings. Settings reuse designs and cannot be counted as independent experiments. Intervals are descriptive.

The replay ZIP contains the revision proposal, fingerprint, scores, fixes and regressions in campaign.json. Offline replay regenerates the proposal and recomputes the comparison. The local commitment is not an externally witnessed preregistration. Refreshing reuses saved evidence. No result automatically replaces the original rule, establishes physical validation or changes scientific maturity.

## Phase 22 autonomous experimental design

After a completed revision study, Next experiment ranks settings and proposes a new comparison. Nothing is assigned to stations or scored. Download the plan JSON and save the fingerprint separately. The replay ZIP regenerates the proposal from the earlier evidence. A proposal is neither a completed experiment nor an independently timestamped registration.

The planner keeps the two rules fixed. It excludes archived, training, station and revision designs by symmetry-aware identity and separates demonstration and live pools. It draws disjoint pairs in seed order, retaining only opposite predictions. The target is the revised rule's win probability among disagreements with a non-tied score. A test of average gain across the whole population would need a separate representative sample.

Inconclusive settings come first. Within each group, the priority is the expected reduction in posterior variance of the win probability from one additional comparison. For planning only, use a uniform Beta prior for wins among decisive disagreements and another for the probability that a disagreement is decisive. With a = wins + 1 and b = losses + 1, multiply a*b/((a+b)^2*(a+b+1)^2) by (wins+losses+1)/(prior disagreements+2). Ties in priority favor the nominal setting. The same pairs are reused across settings, which do not count as independent replications.

Size each setting for at least 80% probability of rejecting in the favorable direction under a two-sided exact sign test. Use a family error budget of 0.05 split equally across all settings by Bonferroni. The primary planning scenario assumes a 70% win probability, with 60% and 80% alternatives. Search integer counts in order because exact power may fall between successive sample sizes. The target assumes independent, identically distributed decisive signs and applies per setting, conditional on reaching the count. It is not a guarantee of success or simultaneous power.

Allow enough disagreements for at least a 95% chance of filling the count per setting assuming independent 90% non-ties. If there are too few distinct disagreements within 50,000 draws, the plan is incomplete. Otherwise, in a future experiment, process the same fixed list in order at each setting. Skip differences within solver tolerance. Stop at the specified non-tie count without inspecting intermediate significance. A shortfall is inconclusive. Never pool prior results with the new test. The budget counts design evaluations per solver, excluding screening.

## Phase 23 autonomous confirmation

Opening a completed campaign or exporting its replay ZIP now runs confirmation when the Phase 22 proposal has a full reserve. The coordinator saves the complete protocol and code fingerprint in the local ledger before scoring. A refresh reuses the result. Incomplete, disputed or ineligible campaigns receive no confirmation. Raw export remains available for investigation.

For a separately saved, pre-confirmation campaign, use the matching project version and station environment. Run the following from the project root with a new output filename.

    python research_grid.py --confirm station-output/local-demo.zip --plan station-output/demo-plan.json --output station-output/new-confirmation.zip

This command reads the campaign JSON from the ZIP and compares the regenerated design to the supplied plan. It uses the local solver code. Keep the original plan as a separate record. To verify a confirmation ZIP, extract it into a fresh folder, inspect the code and run python research_grid.py --replay campaign.json. CONFIRMATION.md summarizes the decisions. In campaign.json, each confirmation row lists only the prefix of pairs evaluated, with scores in protocol design order for every solver. A positive sign favors the revision.

For each setting, skip ties within the frozen tolerance and stop at the fixed count. Solver disagreement or a conflicting sign withholds the calculation. A reserve shortfall has no p-value. Compare the two-sided exact sign test with a direct binomial tail sum and apply Bonferroni across all planned settings. Accepted means significant evidence of a revised win probability above one half on decisive disagreements. Rejected means significant evidence below one half. Otherwise the result is unresolved. The Phase 23 panel decision requires unanimity. It does not pool correlated settings. No prior scores enter the test and no rule is automatically replaced. Repeating a rehearsal with the same pairs checks software only.

## Phase 24 scientific knowledge base

Open http://127.0.0.1:8750/knowledge on the private coordinator. Opening the page checks for new pinned review packages. Index pinned reviews checks again. Only evidence ZIPs are read from the review database. Private review slots, correspondence, station credentials and labels are outside the index. Back up data/knowledge.sqlite with the other station databases while the coordinator is stopped. It contains the indexed records and their source archives.

Research includes review snapshots and completed station studies. Select Demonstration to inspect local test results separately. Search uses all terms across record text, identifiers, limitations and structured data. Filters are preserved in the page URL. Expand a record for evidence, source location and a ZIP download. Export matching JSON saves the filtered records with their identifiers and archive checksums. Record counts do not count independent replications. Related records can share the same archive, sampled pairs or study.

Review snapshots are checked against the pinned package hash and internal manifest. They preserve the original module verdicts and maturity, without independently repeating the study. The index includes stress failures, transfers and follow-up decisions. Viewing or exporting a completed station analysis archives the replayed study, including unsuccessful candidates, unresolved outcomes, losing pairs and confirmation results. A rule marked Not selected lost the development comparison or failed eligibility. That label does not imply formal rejection.

Run python knowledge_base.py to index pinned reviews without opening the dashboard. To add the local rehearsal, run python knowledge_base.py --demo station-output/confirmation-demo.zip. This reads campaign.json, checks the demonstration flag, replays the evidence using local code and stores a newly packaged replay archive. The original ZIP remains unchanged. Repeated imports of the same campaign data or review package do not duplicate records. The index does not promote findings, alter rankings or change maturity levels.

## Phase 25 knowledge-driven research director

Each scheduled or manual study build indexes pinned reviews and reads the knowledge base before assigning director work. Demonstrations are excluded. Existing integrity blocks, paused modules and the evaluation budget still apply. Research priorities are scheduling weights, not probabilities or maturity scores. Only the existing bounded transfer and transit-window experiments run automatically. New designs, power studies and independent observations are recommendations.

A comparison must match the source, target, feature, preference direction, nominal model setting and simulation code before opposite transfer verdicts are flagged. Mixed support and inconclusive findings are separate from opposing directions. Conflicts outrank routine jobs and withhold the affected nomination. The review queue also identifies control failures, unresolved hypotheses and rejected or unresolved station confirmations. Repeated reversals call for changing the hypothesis or conditions. Search a listed knowledge record ID in the knowledge base for its evidence.

Only an identical locked experiment can reuse a prior result. The plan includes the sampled pairs or window data and the numerical method identity. Changing scheduling or presentation alone preserves that identity. The report freezes eligible facts and saved outcomes in director.json, with the memory digest in its policy and the director commitment in challenges.json. Extract the evidence ZIP and run python director.py --replay . to regenerate priorities and verify the calculations without the live knowledge database. Reuse is not independent replication.

## Phase 26 autonomous research campaigns

The standard study build now checks the knowledge priorities for thermal, network and emergence failure questions. A campaign also needs a reproduced loss on a current parameter sweep. It starts from the first failing ranked design in that module, using its existing control. Disabled modules, failed integrity checks and the director budget still apply. Set the optional campaigns property to false in data/director.json to disable this extension while retaining the other director jobs.

A screen proposes up to four distinct local variants. Thermal variants relocate one cell without changing the total. Network variants relocate one chord. Emergence variants change one rule bit. Simulations retain all solver outputs. At each setting the margin is the lowest candidate score minus the highest control score. Select the variant with the largest minimum margin, breaking ties in locked order. A screen must beat the control by more than 1e-8 at every sampled setting. A failure can seed the next round even if the best variant regressed. The search stops after three screens or when the neighborhood is exhausted.

Thermal screens include the original worst conductance and fixed reference settings. Emergence screens include the worst grid seed and up to three additional seeds. The first passing variant is frozen and tested once against 12 disjoint settings. A single missed setting ends the campaign. The reserved outcomes never train another round. The network campaign handles the one-site failure bound separately. The ring already connects all surviving sites and each additional chord increases the length penalty. No reallocation of extra chords can beat the plain ring under this condition. This does not settle the multiple-outage case.

Each round is committed to reports/director.sqlite before scoring and links to its parent by plan ID. An item costs one evaluation per design and setting including the shared control, irrespective of how many solvers cross-check it. The per-build budget must cover a complete round. Unfinished rounds resume from their locked plan on a later build. Solver disagreement stops the affected chain and requires review. Exact completed jobs are reused at zero new cost. Changing the starting evidence or the model may generate a new campaign.

The evidence ZIP includes campaign_studies.py and the ordered decisions in director.json. Extract and run python director.py --replay . to regenerate proposals, evaluate scores and check adaptive choices, stopping points and spending. Pinning the new report for review makes recorded rounds available to the knowledge index. These screens test a strict finite-set condition. They neither estimate population success rates nor establish physical performance.

## Phase 27 scientific theory development

The director adds an explanation test after eligible campaign outcomes. Set the optional boolean theories property to false in data/director.json to disable these jobs. The same per-build evaluation budget, disabled modules, integrity gates and committed job ledger apply. The plan fixes the parent job, model code, expected score differences, competing predictors and test cases before scoring. Cost counts each design and each distinct control setting once per job. No scores feed back into the parent campaign.

Thermal checks use a uniform-temperature trial field to upper-bound heat flow. The explanation test includes the derivation, equality cases for isolated fins, touching and stacked layouts, and the selected campaign variant. The threshold refers to the simulator's normalized conductance and objective. The analytical argument is supplied in the module. The numerical checks are finite examples, not a formal proof or a physical calibration.

The network job fits length and per-chord penalties to the one-failure campaign. It compares them on five single chords against the equation derived from path connectivity and probes the same equation outside its domain with two failures. The two-failure probes are shown separately. They cannot invalidate the one-failure identity.

The emergence job uses the completed campaign check as development data, including losses. It selects one of three linear predictors by leave-one-out mean absolute error. It freezes the coefficients and predictions before evaluating 24 separate seeds. The comparison is against the prior mean margin, using mean absolute error. A lower error is descriptive and does not establish causation. Replays on those seeds do not supply extra independent samples.

Extract the evidence ZIP and run python director.py --replay . to verify the chain. The theory jobs in director.json store predictions in plan.checks and the corresponding full solver outputs in result.rows in matching order. Explanation tests become searchable through the knowledge index when their report is pinned for review. Results do not promote a hypothesis or alter maturity.

## Phase 28 autonomous mathematical discovery

The director searches for equations after a completed explanation test. It fits earlier simulated score differences (candidate minus control). Turn off the optional equations flag in data/director.json to skip this stage. The normal director budget counts new design and control simulations, not linear algebra over previously recorded data. A report refresh uses the same plan ID and saved observations. A changed algorithm or parent plan produces a new commitment.

The finite search considers one or two numerator monomials through degree three and a denominator of one plus up to three nonconstant monomials through degree two. At most one fitted coefficient per three examples is allowed. Coefficients are fit by linear least squares after cross multiplication. Rank-deficient fits and denominators at or below 1e-7 on the development inputs are discarded. Near-rational coefficients within 1e-10 of a fraction with denominator at most 256 are simplified. The display clears small common denominators. No expression strings are executed.

Rank candidates by held-out mean absolute error in the original score units across development folds. Break ties after rounding errors to nine decimal places by expression complexity and then formula text. The five leaders, selected equation, feature values, controls and test predictions are saved in director.json. The simulator is called after the plan is locked. Undefined held-out predictions are reported, not replaced with a different equation. Independent solver implementations must agree.

- Thermal uses isolated single-cell layouts grouped by fin count for validation. The new layouts have 2, 4 or 5 fins. Touching cells test the boundary of the relationship.
- Network uses all five single-chord spans, with one failed site. It tests two-chord graphs and separately probes two failures.
- Emergence reuses 24 previous seeds for five-fold development and evaluates seeds 280001 through 280032 once. The features are initial live fraction, first-step turnover and first-step boundary density.

The test baseline is the development mean. Out-of-scope probes are excluded from test error. A match within 1e-8 is a numerical check. The thermal and network relationships were known from Phase 27. The features and search family were selected with that background. No novelty, proof, causal interpretation or physical validation follows from a match. Repeated seeds and report refreshes are not independent studies.

Run python director.py --replay . in an extracted evidence ZIP to regenerate the search and verify predictions and solver outputs. Pin the report for review to include its equation records in the knowledge index.

## Phase 29 formal equation checks

During a study build, completed equations matching the numerical tolerance are eligible for typed Lean generation. Only the network and thermal reference laws currently have proof templates. The system writes the stored coefficient and variable structure into the theorem, using a small rational only if it converts back to exactly the stored float. It checks the display equation against the same model. Equation text is never executed. The emergence association has no analytical reference law and remains empirical. No claim of scientific originality, physical validity or simulator correctness follows from these proofs.

The network checks enumerate the surviving path after one site fails on the twelve-site ring. Separate score theorems assume the surviving connected fraction is one for both graphs, with the same original length, positive added chord length and penalty rate 1/100. The surviving-path lemmas and algebra do not formalize the entire graph simulation. The two-failure probes are outside this argument.

The thermal checks assume isolated single-cell fins on twelve columns and real positive fin count and surface conductance. The normalized cell balance is t + 3 h t = 1. The theorem compares the resulting heat score to the flat score and separately establishes strict improvement exactly when h is less than 1/6. This does not prove the general bound for arbitrary stacked or touching fins.

The director evidence stores the job and model identifiers, source checksums, Lean version, Mathlib revision, status and axiom lists under equationProofs in director.json. The report commitment is in challenges.json. The original per-module input checks remain in proofs.json. Numerical replay and manifest inspection do not rerun Lean. To check the equations in an extracted package use the archived toolchain and the configured FIELD_LEAN and FIELD_MATHLIB locations. If needed, from the matching Mathlib checkout with the matching Lean bin directory on PATH, run

    lake exe cache get Mathlib.Data.Real.Basic Mathlib.Tactic.FieldSimp Mathlib.Tactic.Ring Mathlib.Tactic.Positivity Mathlib.Tactic.Linarith

From the extracted evidence folder run

    python equation_proofs.py

The command checks the commitments, regenerates the Lean source, compares the archived bytes, compiles and audits the axioms, and compares the outcome and environment to the archive. It returns nonzero when no supported claims can be checked, when an attempted proof fails or when the evidence differs. A failed tactic is not a mathematical disproof. The report distinguishes missing toolchain, failed proof, unsupported input and numerical mismatch. Proof status never changes scientific maturity automatically.

## Phase 30 autonomous theorem discovery

A report build searches the rational equations that passed Phase 29. The search uses only the model terms, without accepting conjectures from free text. It tries first and second forward differences for each variable present in the expression. A first difference compares the score difference at x+d with x. A second difference compares the next equal increment with the first. Other variables stay fixed and d is positive.

The search takes its first sign conjecture from an exact rational example. It checks nine positive rational values per input and three step sizes, giving 243 probes per conjecture. It retains the first disagreement. For a failed sign test, the engine looks for a positive split in the other variable using ratios of opposite-signed numerator coefficients separated by one power. A split is proposed only when the below, equal and above groups are all represented and each has a uniform sign. A failed global conjecture can remain without any replacement.

The probes concern the positive-real extension of the formula. A fractional fin count is an algebraic input, not a manufactured layout. Physical interpretations require feasible values for all compared points and the original model assumptions. The generated conclusions do not extend to touching fins, multiple outages or physical measurements. The search grammar is bounded and does not assess worldwide novelty.

Sampling alone never establishes a theorem. Lean checks universally quantified inequalities or equalities over positive real inputs and positive steps. A failed tactic remains unproved. Missing tooling remains unavailable. A successful proof must pass the same axiom audit as the parent equation. The engine uses no new simulation evaluations. The symbolic search and Lean checks have separate computation costs.

The director evidence contains theoremSearch with exact witnesses, refinement attempts, theorem names, axiom lists and source hashes. Extract the evidence ZIP into a fresh directory and run python theorem_search.py with the Phase 29 Lean and Mathlib setup. The command rechecks the parent laws, regenerates the conjectures and Lean code, checks commitments and reruns the proofs. Run python director.py --replay . separately for numerical replay. A pinned review package makes the generated claims and failed conjectures available for indexing.

## Phase 31 - Autonomous novelty assessment

Each report build compares the leading equation for each equation job and each generated theorem branch with published mathematical forms and the study's cached literature. Open data/reports/novelty.html for the ordered review queue. The director and the evidence ZIP include the same assessment. Only pinned snapshots enter the knowledge base.

The small reference catalog covers the affine law in [OpenStax Linear Functions](https://math.libretexts.org/Bookshelves/Algebra/College_Algebra_1e_%28OpenStax%29/04%3A_Linear_Functions) and the positive rectangular hyperbola in [Wiley Example 1.58](https://catalogimages.wiley.com/images/db/pdf/9780470699782.excerpt.pdf#page=46). The matcher uses rational coefficients with denominators up to 256 that round-trip to the stored floats. It checks polynomial proportionality before reporting a scaled hyperbola. Only differences along the matched variable inherit the comparison. Zero and negative scales are extensions of the positive form. Check the original domain, scale and assumptions before applying a result.

The queue favors checked claims identified by a reviewer as potentially original, then checked claims outside the catalog, followed by those with a known form. Incomplete checks and negative numerical results remain visible. Priority measures the next investigation to undertake. It gives no probability of originality and confers no maturity credit.

Up to three related titles appear per claim. Each shared focus term contributes three points and each shared topic term contributes one. A match requires a focus term or two topic terms. The report retains source coverage, failed requests and empty results. Search links are manual follow-ups. The comparison does not read full papers or patent claims. Refresh the study metadata with python studies.py data --literature as needed.

### Recording a claim review

Read the sources and compare assumptions, parameters, outcomes and limits. Copy the full ID from the expanded claim. Replace every placeholder below with the actual review information.

    python novelty.py data --review CLAIM_ID "CLASSIFICATION" "REVIEWER" "RATIONALE" "HTTPS_CITATION"
    python studies.py data

Choose Previously established, Independently rediscovered, Improvement, Potentially original or Unresolved. Supply one or more HTTPS references. Explain any priority claim, independent derivation or measured improvement using those sources. A search with no hits cannot establish originality. Reviewers are responsible for citation quality and identity. A study-level classification never sets a claim decision.

Each decision is saved once under data/literature/claim-reviews using the claim fingerprint. Changed evidence, scope, proof status or search metadata requires fresh review. Earlier files remain in place. The extracted package supports python novelty.py . for offline reconstruction and the package audit checks the assessment commitment. These checks verify consistency. They cannot authenticate a reviewer or establish physical validity.

## Phase 32 - Autonomous discovery validation

Open data/reports/validation.html for the current experiments. The director groups checked unresolved or potentially original claims in novelty queue order. Only recorded numerical matches in enabled thermal and network models have protocols. Deferred IDs and reasons remain in validation.json. The system uses the remaining director budget on each rebuild. Each complete thermal protocol costs 13 evaluations and each network protocol costs 9, including controls. A design and setting already present in a theory check, equation check or campaign candidate grid defers that protocol.

The software hashes the case list, predictions, competing explanation, claim IDs, difference tests and tolerance before evaluating a plan. This local commitment is reproducible from the ZIP. It does not establish an external preregistration date. These are deterministic challenges of the same model under new inputs, with independently coded calculations. They provide no independent observations or statistical confidence about nature.

- Thermal uses two through four isolated one-cell fins at model conductances 1/12, 1/6 and 1/4. A local relaxation solver measures heat flow from the base relative to a flat control. The rival assumes perfect contact. Three touching fins probe the boundary.
- Network uses three through five equal-span chords at spans two and five. A bitset reachability calculation enumerates single-site outages relative to the bare ring. The rival charges the span-two cost for every chord. A two-site outage experiment probes the boundary.
- Each in-scope margin must match within 1e-9. The rival must miss at least one in-scope prediction. Each selected theorem must reproduce its sign on all applicable equal-step differences, with values within tolerance treated as zero. Out-of-scope errors remain visible and never contribute to passing the test.

Only a successful thermal comparison recommends physical testing. Model conductance is dimensionless. Calibrate the physical mapping and preregister the measurement and uncertainty plan before collecting evidence. This report does not start a station, change a locked experiment, certify originality or award maturity credit.

The ZIP contains validation.html, validation.json and discovery_validation.py. Run python discovery_validation.py from the extracted directory to regenerate plans and simulations and check the archived commitment. The package audit also checks the source manifest and upstream evidence.

## Phase 33 - Autonomous theory refinement

Open data/reports/refinement.html to review extensions of the thermal and network equations. The source equation stays intact. A failed out-of-scope probe triggers one revision round when the enabled model still matches its original domain. The director ranks three predefined mechanisms by mean absolute error on the failed probes alone, breaking ties in listed order. Each revision adds the selected correction to the parent equation. The software hashes the selection and predicted values before evaluating fresh designs. This local step supplies no external timestamp.

- Thermal compares averaged exposure, independent local exposure and coupled temperatures within each touching run. The run solution assumes unit base and neighbor conductance. Its interior balance is (3+h)T(i) - T(i-1) - T(i+1) = 1. End cells have two exposed faces and one neighbor. Singletons have three exposed faces. The correction sums the isolated temperature minus the revised temperature over all fins and divides by 12 plus the fin count. The sparse graph solver tests the forecasts.
- Network compares recovery from the best single chord, the sum of individual recoveries and the union of bridged outages. Counting each outage once avoids double-counting pairs restored by multiple chords. A separate depth-first traversal checks the actual connected pairs and cost.

Cases previously seen in validation, theory or equation checks and campaign candidate grids are excluded by exact design and setting. This is a deterministic test set within a shared simulator, not an independent experimental sample. Each protocol requires at least three new cases in each of its original and extended domains. A complete thermal run costs 21 evaluations and a complete network run costs 14 including controls. Work that exceeds the remaining director budget is deferred.

Support requires every test to match within the parent's absolute tolerance and the extended-domain mean absolute error to improve by more than that tolerance. The comparison uses scores rounded to 13 decimal places for reporting. Failure preserves the selected revision and misses without switching to another candidate on the test data. The revision does not inherit formal proof, novelty, physical validation or maturity credit.

In refinement.json each revision links to the equation job, validation plan and results by digest. It retains the trigger, alternatives, scope, forecasts, controls and observed differences. Report history ZIPs preserve earlier snapshots and pinned reviews feed the knowledge base. Rebuilding unchanged evidence repeats the same tests. Run python theory_refinement.py inside the extracted package to reproduce the validation and refinement stages. The package audit also checks upstream commitments.

## Phase 34 - Autonomous theory generalization

Open data/reports/generalization.html to compare the size and geometry tests. Each protocol starts with a supported Phase 33 revision and must reproduce its archived forecasts at size 12. Enabled modules with a compatible rule receive complete protocols in revision order as the director budget allows. The tests use sizes 8, 16, 24 and 36. They require no fitting or physical equipment.

- Thermal uses the coupled run solution on spaced, mixed and fully occupied one-layer layouts at model conductances 0.009, 0.22 and 1.2. The score denominator becomes base width plus cell count. The boundary test doubles the height of alternate occupied columns in the mixed layout and forecasts using only the footprint. A separate two-dimensional cell balance includes all vertical and horizontal neighbors. The control is a flat base at the same conductance. Cost is 48 cases and 12 controls.
- Network uses fan and crossing chords on circular and elliptical rings with minor-to-major axis ratios 1 and 0.55. The length penalty uses actual distances. For two outages, every bridged split contributes the product of the two surviving arc sizes divided by the number of surviving unordered pairs, averaged over all outage pairs. One outage has no recovery term. For three outages the probe deliberately reuses the two-outage forecast. Independent graph traversal counts connected pairs for every outage set relative to the ring without chords. Cost is 48 cases and 24 controls.

A single in-scope error above the parent tolerance contradicts the sampled extension. Probe misses are tabulated separately. Each group stores the maximum absolute error and zero-based indices into the complete case and result arrays. Values are rounded to 12 decimal places for archival, with comparisons made against the stored forecast before rounding the observed margin. The results only characterize the sampled simulations. They do not establish a universal limit, physical accuracy or originality.

Each plan includes the parent revision ID, result digest, geometries, assumptions, controls implied by size and setting, and predictions. The plan is hashed before scoring. The package includes generalization.html and generalization.json. Run python theory_generalization.py in the extracted ZIP for offline replay. The package audit verifies the commitments and upstream evidence. Pinned snapshots make both outcomes and counterexamples available to the knowledge base.
 
## Phase 35 - Autonomous theory expansion

Open data/reports/expansion.html to inspect multilayer heat flow and multiple simultaneous network outages. Each enabled Phase 34 experiment with matching in-scope forecasts and failed probes is eligible. The system compares three predefined mechanisms per module, selecting the lowest mean absolute error on the earlier failed probes alone. Ties retain the first listed candidate. It checks the selected candidate against all earlier cases and hashes the forecast plan before scoring new sizes. No reselection occurs after seeing those scores.

### Thermal model

The uniform hypothesis imposes a common temperature. The column hypothesis transmits heat vertically and ignores lateral flow. The coupled model eliminates horizontal layers from the top down. For layer j, A_j contains the sum of link conductances and exposed-face conductance on each diagonal, with -1 between horizontal neighbors. With B_j selecting the supporting columns of the layer above, the effective balance is

    S_top = A_top
    S_j = A_j - transpose(B_j) * inverse(S_(j+1)) * B_j    [B_j maps the lower layer to the upper layer]

Equivalently, subtract the inverse upper effective matrix at the rows and columns supporting that layer. Solve S_bottom T = 1. Sum 1 - T over occupied base columns, add h for each uncovered column, divide by base width plus cell count, then subtract the flat score h. The reference calculation solves the full two-dimensional cell balance. Unit links, fixed normalized base and ambient temperatures, and solid columns without overhangs are assumed.

### Network model

After each set of k failed sites, contract each surviving arc of a ring into a group weighted by its site count. Compare counting every chord, counting each directly linked arc pair once, and merging connected groups. Merging groups of sizes a and b restores ab unordered pairs. Sum the gains, divide by the number of outage sets times the number of surviving pairs per set, then subtract 0.01 times total chord length. Outages are uniform and at least two sites must survive. Reference calculations traverse the full surviving graph with and without chords.

### Evaluation and replay

Fresh trials use sizes 10, 15 and 20. Thermal layouts reach heights 1, 2, 3 and 5 at conductances 0.025 and 0.41. Rings with axis ratio 0.72 use two chord layouts and 2 through 5 outages. Each module has 6 original-scope checks and 18 expanded cases. Thermal costs 30 evaluations and network costs 36 including controls. Protocols that do not fit the remaining director budget are deferred.

Support requires matching all earlier and new cases within the inherited tolerance, and reducing mean absolute error on the 18 expanded cases by more than that tolerance. Archive values use 12 decimal places. The parent predictions on expanded cases are extrapolations. Error reductions measure simulator agreement. They confer no physical validation, external replication, novelty or formal proof.

The ZIP includes expansion.html and expansion.json. Training indices refer to the corresponding generalization.json case list. Each plan retains the parent ID and result digest, all candidate forecasts on training cases, prior-case checks and forecasts for new sizes. Run python theory_expansion.py inside the extracted ZIP for offline replay. The package audit checks upstream evidence and pinned reviews feed the knowledge base.

## Phase 36 - Autonomous mathematical proof

Open data/reports/expansion_proofs.html for the separate simulation verdict and Lean result for each selected expansion. The lab applies a fixed set of proof templates to supported layers and components rules. It records the expansion plan ID, simulation result digest, generated source digest, toolchain and axioms. No other candidate inherits a proof. The director does not award maturity, originality or physical validation credit.

### Layer elimination

Write the lower and upper balances as A x - B y = f and D y = C x. If R is a two-sided inverse of D, solving A x - B R(C x) = f and recovering y = R(C x) is equivalent to solving both balances. For a positive joint energy whenever x is nonzero, the reduced energy is positive if R is a right inverse and the upper pairing with zero residual vanishes. These are conditional statements for one elimination step. The existence of each inverse, positivity of a particular assembled system and numerical stability remain separate obligations.

For the normalized unit-link score, width w > 0, n >= 0 fin cells, k occupied columns and bottom temperature sum t, the score exceeds the flat baseline exactly when t < k - (k+n)h. This threshold assumes the stated score and does not calibrate h to equipment.

### Network accounting

The proof counts ordered pairs using n(n-1). Reordering a list of component sizes preserves its total. A merge of two entries of sizes a and b increases the total by 2ab. Induction extends this accounting to any finite sequence of such merges. A valid trace must omit internal links and links incident to failed sites. Lean does not verify that the Python traversal constructs a valid trace. The uniform-outage score is positive exactly when 100 times the accumulated unordered gain exceeds extra length times the number of outages times surviving pairs per outage, with positive denominators and the 0.01 cost.

### Verification

Extract the evidence ZIP and run python expansion_proofs.py in its root. The command checks the expansion evidence, regenerates the sources, runs Lean, compares audited axioms and requires matching toolchain metadata. FIELD_LEAN and FIELD_MATHLIB can point to the Lean executable and built Mathlib checkout. The normal package audit checks commitments, source bytes, claim coverage and the allowed axiom list. Replaying the proof command is the separate compiler check.

The ZIP includes expansion_proofs.json, expansion_proofs.html and eligible proofs under proofs/expansion_thermal.lean and proofs/expansion_network.lean. A missing toolchain or interrupted compiler leaves a group unavailable. Rejected compilation or axiom checks leave it unproved. Every theorem in a module must pass before its group is checked.

## Phase 37 - Autonomous proof completion

Open data/reports/proof_completion.html to see which assumptions have supporting proofs. This stage has two predefined proof families. It generates Lean source only for a checked Phase 36 parent with the corresponding theorem. It binds the source to the parent record digest, includes the original definitions and checks each group with the same compiler and axiom audit as Phase 36. A missing toolchain, compilation failure or ineligible parent cannot produce a checked group.

### Grounded thermal layers

For a finite linear operator D with a unit link below each cell, let the weighted contributions have incidence vectors b and nonnegative weights w. The assumed assembly is D = I + sum of w times the outer product of b with itself. A difference of two coordinate vectors represents a lateral link and a single coordinate vector represents a link to ambient. Lean derives the energy identity, a sum of squared temperatures plus nonnegative weighted squared drops. This implies a trivial kernel and hence a two-sided inverse in finite dimensions. The supporting elimination theorem invokes the Phase 36 equivalence using the inverse derived from that energy identity.

The proof covers blocks satisfying the assembly or stated energy identity. Establishing the energy representation for every recursively reduced block in the simulator, the separate joint energy assumption and the numerical accuracy of a solve remain open.

### Connectivity and restored pairs

For any initial vertex labels and list of surviving chords, Lean checks that relabeling the second endpoint's component to the first endpoint's label produces exactly the least equivalence relation containing initial label equality and those chords. The proof counts sites from the labels directly. Each cross-component merge increases the ordered pair count by twice the product of the two populations. Induction gives the full count, including zero change for internal or repeated links. The diagonal pairs cancel in the difference.

For that count to represent the ring, the initial labels must encode the surviving arcs and the vertex list must contain each surviving site exactly once. Correspondence of the Python outage filter, arc construction and mutable size cache with the formal definitions remains open. No physical evidence or maturity credit follows from these checks.

### Reproduction

Use the recorded Lean and Mathlib versions. The thermal source imports Mathlib.LinearAlgebra.FiniteDimensional.Basic. If it is missing, run lake exe cache get Mathlib/LinearAlgebra/FiniteDimensional/Basic.lean from the matching Mathlib checkout. See the Phase 36 setup for FIELD_LEAN and FIELD_MATHLIB.

Run python proof_completion.py in the extracted evidence ZIP. It replays the parent proofs, checks report commitments, reconstructs the supporting sources and invokes Lean. The package includes proof_completion.html, proof_completion.json and eligible sources under proofs/completion_thermal.lean and proofs/completion_network.lean. The package audit checks consistency without recompiling Lean. Pinned review snapshots retain individual claims and remaining obligations.

## Phase 38 - Verified scientific computing

Open data/reports/execution_checks.html for per-case bounds and statuses. This stage repeats the Phase 35 expansion cases with tracing enabled when the selected solver has a supported result and checked Phase 37 proofs. The cases are existing forecasts, so replay adds no new discovery trials. These checks cover the recorded inputs only. They do not certify the whole program, a physical experiment or the correctness of the checkers themselves.

### Thermal trace

Each layer records its level, active columns and reduced balance matrix. The last entry holds the solved bottom temperatures. The independent checker starts with one unit link below each cell and three exposed faces, replaces each shared face by a unit link and reconstructs the reductions using exact rational arithmetic. For every symmetric block it checks all successive elimination pivots are strictly positive. This establishes positive definiteness and invertibility of those exact blocks. It compares every recorded matrix entry and bottom temperature with its exact counterpart, then recomputes the exact normalized score. The intermediate bound is the maximum absolute entry or temperature error.

### Network trace

Every outage set records the failed sites, initial labels, initial sizes, accepted merges, final labels and restored pair count. Each merge records the zero-based chord index, two labels and both cached populations before the update. The last event stores the aggregate restored pairs and signed length cost. The checker independently walks the surviving ring, maintains explicit sets of sites, checks which chords must be skipped, and compares the pair gain with the difference of connected pair totals. It requires every outage combination in order.

The geometric cost is checked independently using rational bounds on the Cartesian coordinates. Machin's identity with alternating-series remainders encloses pi. Angle reduction, bounded Taylor remainders for sine and cosine, and integer square roots enclose chord lengths. Endpoint error enters through the triangle inequality. The intermediate bound here covers the signed length cost. Pair counts and labels must agree exactly.

### Interpretation and replay

All numeric bounds refer to stored binary inputs treated as exact. For an exact interval [lo, hi], the checker takes the larger absolute distance from the reported value to either endpoint and rounds the bound outward. The solver column covers the unrounded Python return value. Forecast and simulation columns include the effects of rounding archived margins to 12 decimal places. The inherited absolute tolerance applies separately to each bound. The executed solver must also reproduce its locked forecast after rounding.

In the extracted ZIP, execution_checks.json binds the expansion plan and proof metadata to per-case input and trace digests. The traces directory contains one JSON file per case. A discrepancy is retained and causes audit failure. Run python execution_checks.py to check archived traces and repeat the instrumented runs. The normal package audit validates the stored traces and source manifest. Run python proof_completion.py separately to recompile the Lean proofs.

## Phase 39 - Autonomous adversarial verification

Open data/reports/adversarial.html to see stress findings first. The director runs deterministic searches for enabled modules with checked Phase 38 results. Each complete search must fit the remaining director budget, reserving up to 79 thermal and 63 network trials. Only executed trials are charged. A deferred search or an empty report provides no evidence of success.

### Thermal

Five layouts include isolated cells, touching ridges, steps, tall towers and a solid wall. Settings range from 1e-18 to 1e10, including the nearest binary64 values around 1/6. The search reflects asymmetric designs. Where the initial endpoints at 1 and 1e10 bracket a tolerance miss, it performs up to six geometric subdivisions. The resulting bracket is local. Roundoff is not monotone and a bracket cannot define a universal safe operating range.

The checker compares each run to an exact rational reconstruction using the stored binary input. The condition estimate is the largest infinity-norm condition number of any reduced floating-point layer matrix in that trial. It is not a bound on the full system. The floatFloor field bounds the distance to the nearest representable binary64 score. An absolute tolerance smaller than that distance cannot be met at this precision. A zero computed score for a strictly signed exact result is marked unresolved even if its absolute error is tiny. For weak cooling below 1e-6 the expanded solver reconstructs upper temperatures and sums exposed-face losses to avoid cancellation in the base flux.

### Network

The screen covers six, nine and twelve sites, single chords, fans and dense chord sets. It checks every outage combination for one failure, roughly half the sites lost, and all but two sites lost. Every geometry is repeated with chord order and endpoint directions reversed. The highest score error in each family seeds three extra ellipse ratios. Chord length now uses the absolute index separation so reversing an undirected edge preserves its cost. The Phase 38 checker independently verifies all accepted merges and encloses the geometric cost.

### Interpretation and replay

The ZIP includes adversarial.html, adversarial.json and stress/ trace files. Each trial binds its inputs, stage, parent indices, raw execution digest and result. The checker retains the exact rational reference interval and reports absolute error bounds separately for the solver and intermediate values. Symmetry tests also compare paired scores. A stress finding is a negative experimental result and stays in the archive. The package audit rejects changed traces, missing trials and altered classifications. It does not require every stress trial to pass.

Run python adversarial.py inside the extracted ZIP. It checks the Phase 38 evidence, reconstructs the search from the archived stress traces, and repeats the search with the current solvers. Exact replay may differ across numerical libraries or machines. Results cover these model inputs only and do not establish physical validity.
 
## Phase 40 - Adaptive precision computing

Open data/reports/precision.html for the outcome of each Phase 39 finding. The original stress results remain unchanged. Thermal score or intermediate tolerance failures, unresolved signs and sign reversals trigger decimal retries automatically. Trace inconsistencies, execution failures, symmetry violations and unsupported modules require investigation. They cannot be cleared by increasing precision.

The thermal solver uses decimal symmetric LDL transpose factorization and triangular solves at 18, 34 and 68 significant digits. Each attempt uses its own local arithmetic context. The conductance is converted directly from the stored binary input to preserve the original problem. Near the gain threshold, replacing that input with the exact fraction 1/6 would answer a different question.

For each attempt, the Phase 38 rational checker independently reconstructs the reduced blocks, bottom temperatures and score. Both absolute error bounds must meet the parent tolerance. The sign must agree exactly, including a true zero. For nonzero reference scores the relative error bound must also be at most 1e-12. Each decimal solve consumes one remaining director evaluation. The first accepted result stops escalation. An exhausted budget defers a case. Exhausted precision leaves it unresolved. A rejected score is never published as the accepted result.

For a standalone occupied thermal layout, call precision.solve_thermal([3,4,2], 1e10). The function first checks the binary64 solver and uses the same escalation policy on numerical findings. A successful result stores its score as text. Use decimal.Decimal(result['score']) to retain precision. The standalone function runs outside director scheduling and is intended for small finite model inputs. It does not change the original binary64 solver or physical experiments.

The ZIP includes precision.html, precision.json and decimal traces in precision/. The decision record binds each trial to its original stress report. Each completed attempt stores its input, decimal matrices, temperatures and score without converting them back to binary64. Run python precision.py in the extracted package to validate archived stress evidence and regenerate decimal decisions and traces. It returns a nonzero status if any finding remains open or no module was checked. A reproducible negative result can pass the package consistency audit.

## Phase 41 - Autonomous uncertainty quantification

The thermal R1 station has a frozen comparison of a flat plate and six isolated 4 mm fins. Its primary outcome is the percentage change in net heat flow per degree of temperature rise per nominal volume. Open data/reports/uncertainty.html for a planning analysis. No station readings are imported and the pilot registration, specimen geometry and analysis remain unchanged.

### Planning assumptions

The defaults below are illustrative excursions selected for sensitivity analysis. They have no empirical calibration. To replace them, save a JSON object with any of these keys in data/uncertainty.json and rebuild with python studies.py data. The resolved settings travel with the evidence. Keep that input file separate from the generated data/reports/uncertainty.json.

    {
      "materialPct": 10,
      "environmentPct": 20,
      "heightMm": 0.2,
      "netPowerPct": 1,
      "riseC": 0.1
    }

Each factor independently takes the nominal value minus its excursion, the nominal value, or the nominal value plus its excursion. Weights are 1/4, 1/2 and 1/4. An excursion of zero holds the factor fixed. Percentages must be below 100, height excursion below 4 mm and rise excursion below 10 degrees Celsius. No excursion may be negative.

### Model and measurement propagation

The nominal dimensionless surface conductance is 0.08 and the half-conductance comparison uses 0.04. A third diagnostic uses exactly 1/6, the model break-even point. The first two predictions must reproduce the archived design scores. Each condition uses 27 combinations of relative material conductivity k, surface conductance h and relative fin height z. The model assumes identical fins with fixed width, axial conductance proportional to k/z, exposed area factor A = 1 + 2z, six bare base faces, unit base temperature, and nominal volume normalization. Its finned-to-flat ratio is

    R = (1 + A / (1 + h A z / k)) / 3

This height and conductivity perturbation is a modeling assumption. The fixed R1 nominal volume denominator follows the pilot even when the actual height is perturbed. Shared surface conditions affect the flat and finned specimens together. The plate is treated as isothermal. Width, warping, contact resistance, correlations and structural model error are outside the calculation.

Power excursions represent relative residual errors after fixture loss correction. Temperature excursions refer to the measured rise at a nominal 10 degrees Celsius. Independent residuals apply to each specimen. A common multiplicative error would cancel. For relative power errors p and relative rise errors t, the reading model is

    reading gain (%) = 100 [R (1+p_finned)(1+t_flat) / ((1+p_flat)(1+t_finned)) - 1]

All 81 combinations of these four errors are propagated algebraically per model output. The full three-condition grid contains 6,561 weighted combinations from 81 model evaluations. It uses exact rational arithmetic for scenario ratios, sign comparisons and cumulative percentile selection. The summaries report weighted means, 2.5th and 97.5th percentiles, extrema and positive/tied weights. A decision change means the model and reading disagree on whether the gain is strictly positive. The readings describe one hypothetical pair, not a six-pair confidence interval. The first-order sensitivity for a factor is the variance of its conditional mean divided by total reading variance. Measurement combines all four error factors. The residual share is due to interactions. Constant output has zero shares.

The director defers the calculation if thermal checks are inactive, numerical findings remain unresolved or fewer than 81 evaluations are available. The ZIP includes thermal_lab/design.json, the resolved plan and model grid in uncertainty.json, and uncertainty.html. Run python uncertainty.py from the extracted directory for deterministic replay. The package audit checks the design, precision evidence and scenario commitments. The analysis provides no evidence of measured performance and changes no maturity rating.

## Phase 42 - Autonomous experimental design

Open data/reports/experimental_design.html to compare 54 candidate follow-ups for the nominal R1 mean gain. The plan uses the Phase 41 scenario grid. It does not start equipment, register an experiment, modify the frozen six-pair pilot or treat synthetic scenarios as observations. The objective averages over fin height at fixed material lot and nominal environmental realization. The model settings require a calibrated mapping to a physical fixture.

### Candidate designs and selection

The three Phase 41 conductance settings are crossed with 6, 8, 10, 12, 18 or 24 independently manufactured pairs and three accuracy requirements. Net power and temperature-rise error excursions use the Phase 41 values, half those values or one quarter of those values. These are assumed error bounds on net power after loss correction and measured temperature rise, not instrument display resolutions. Each pair has fresh fin height variation. Five consecutive averages per part remain subsamples.

The default planning target is one percentage point of root mean square error (RMSE). Set a different positive target by saving e.g. {"targetRMSE":0.75} in data/experimental_design.json before rebuilding studies. The system charges all 54 analytical comparisons to the remaining director budget or defers the comparison. No new experiment is recommended if the prior already meets the target, no candidate qualifies, or Phase 41 was unavailable.

The ranking uses the largest RMSE across four scenarios. In one pair of scenarios, the material and relative environment factors transfer from the candidate setting to the nominal condition. In the other pair only the material factor transfers when the operating setting changes. At the nominal setting the environmental realization is the target itself. In each pair of scenarios, residual measurement factors either vary independently across pairs or persist across the whole experiment. Persistence prevents repeated readings from eliminating common calibration bias.

For each scenario compute the minimum-MSE affine predictor of target T from the sample mean Y. The slope is Cov(T,Y)/Var(Y) and the intercept is E[T] minus slope times E[Y]. With zero reading variance use the prior mean. The planning MSE is Var(T) minus slope times Cov(T,Y). For the conditional gain mean G, meter ratio M and n pairs, the reading variance combines these terms.

- Var(G) times E[M] squared
- Mean conditional height variance times E[M squared] divided by n
- Var(M) times E[(100+G) squared], divided by n only for independent errors

The archived scenarios include predictor coefficients and modeled variance reductions. Each scenario has its own predictor. The largest modeled RMSE is a planning comparison across those assumptions, not a guaranteed error bound, a power calculation or a confidence interval. Select the fewest pairs meeting the target, then prefer the least stringent precision and the smallest worst-scenario RMSE. Costs of acquiring instruments are unknown.

### Draft and replay

For a qualifying design, the ZIP includes draft_followup.csv with a deterministic balanced order and empty fields for specimen, temperature, power, losses and notes. The order is derived from the design commitment. It is not an externally witnessed randomization. Use a separate prospective registration after confirming instrument calibration, specimen independence and fixture conditions. Keep measurements out of the evidence ZIP and do not import the draft as a completed pilot.

The ZIP also includes experimental_design.json and experimental_design.html. Run python experimental_design.py from the extracted directory to regenerate Phase 41, reproduce the ranking and verify the draft order. The package audit checks parent evidence and worksheet bytes. Pinned knowledge records retain the planning status and limitations.
