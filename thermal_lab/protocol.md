Thermal pilot R1 | qwxrk lab

Question
Does the finned design increase steady heat transfer per nominal solid volume at the same base-to-air temperature rise? The frozen model predicts +13.98% at its nominal setting and +22.62% at half surface conductance. These are dimensionless simulation comparisons. The model has no calibration to this fixture.

Specimens
Print six independently manufactured pairs, ideally one pair per job. Alternate plate positions. Use the same H2D, 0.4 mm nozzle, 0.20 mm layers, IEMAI PETG-CF preset and spool, flat underside down, solid 100% rectilinear infill, no supports. Inspect the slice for internal gaps. No scaling. Label containers, not contact surfaces. Measure mass and dimensions and record defects. Flat is 48 x 48 x 4 mm. Finned has the same base and six 4 x 48 x 4 mm ribs. Nominal volumes are 9.216 and 13.824 cubic centimetres.

Before collecting data
Use a calibrated temperature-controlled heat-flow fixture with a 48 mm square contact area, base and ambient thermometry and metered time-averaged power. Follow its rated operating instructions. Establish the fixture's parasitic loss at the test conditions using the instrument's calibration procedure. An uncovered plate is not a zero-flow reference. If net heat flow is measured directly, enter net watts as power and zero as loss. Without a calibrated measurement, leave this study pending.
Register the material lot, instruments, resolution, calibration dates and uncertainty, loss correction, interface material, mounting pressure, orientation and airflow. Keep the same contact method, enclosure and sensor positions throughout. Ambient is measured outside the heated plume. The target rise is 10 degrees Celsius above room air.

Run
Use the registered order. Each pair uses a fresh flat and finned print. Test one at a time, fins up. Return to baseline between mounts. After equilibration record five consecutive one-minute averages of base and ambient temperatures, input watts and fixture loss watts. Minute 0 is the first average. Use the first complete window after the controller indicates equilibrium. Keep the raw instrument logs. Record timestamps, specimen IDs, masses, dimensions, failed mounts and deviations in the run log. Do not replace an unfavorable outcome. Preserve a failed study and register a new one for a repeat.

Analysis
Each window requires rise from 9 to 11 C, rise and ambient ranges at most 0.5 C each, and net power range at most 5% of mean net power. Paired mean ambient temperatures must agree within 1 C and rises within 0.5 C. Violations flag the whole pilot. All pairs remain in the record.
For each specimen divide mean net watts by mean temperature rise and nominal volume. For each pair calculate 100 times (finned / flat - 1). Report the mean gain, its difference from prediction in percentage points and a two-sided 95% Student t interval across six independent pairs. This assumes approximately normal pair effects. Five readings are subsamples. The interval excludes systematic calibration and fixture errors. A positive direction requires the lower bound above zero and all quality checks passing. Even a positive pilot does not validate the numerical model or establish general performance.
