# Does a learned loss bound transfer to a new surface?

## Review the medium-motion decision

Run `python commission/decision.py --json` to export a reproducible rejection record with input and binary digests, fitted assumptions, grant horizon, controller timestamps, held resources and next action. Omit --json for a short report. Use --require-fit in a deployment check. A reproduced rejection exits 1 with this flag and 0 in regression mode. An unresolved audit exits 2. This command checks the bundled negative case only. It never approves equipment or resets an interlock.

The sinusoidal pair fell from 23.8 to 19.9 in 40.451765 ms. At 42 units/s the predicted floor was 22.1. [The QNX run](witness-c/wafer-clean.json) used the two values with fresh timing and simulated companion channels. Its sample age plus 25 ms action budget was 33.844999 ms, giving a floor of 22.3. The endpoint applied once. The bad postcondition triggered compensation. [The endpoint CSV](witness-c/endpoint.csv) confirms simulated application and secure feedback. The guest experiment tests the response to a failed prediction. Only the original observations test the measured loss rate.

To repeat the guest portion use `python commission/witness.py commission/medium.csv sinusoidal build/medium-case --crossing --rate 42 --threshold 20 --unit signal --expect bad_effect --guest gp-local`. The new timestamps will differ. Inputs require exactly surface,elapsed_ns,suction in order, nonblank labels and finite signals within ±1,000,000. Invalid CSV input exits 2.


A developer choosing the loss parameter for a gripper can test a proposed value before accepting a contract. The experiment uses measurements from an independent lab and the same [projection function](../testbed/policy.c) that the resource manager calls. It exercises the function offline on QNX. No robot was controlled by GripPact.

~~~powershell
python commission/study.py
python commission/replay.py --rate 35 --require-bound
~~~

The first command reconstructs all 40 per-surface results in the [QNX recording](measured.json) and checks the input and source fingerprints. The second intentionally exits 1. At 1,930.170 ms on grit-220, the signal reads 23.6. At 1,971.100 ms the model predicts at least 22.1 and the measurement is 21.8. Both clear 20. **Reject this loss assumption even though the threshold test passed.**

| Rule | Hypothetical grants | Floor above observation | Grants ending below 20 | Above-threshold endpoints withheld |
|---|---:|---:|---:|---:|
| Keep the last reading | 50,531 | 21,866 | 38 | 0 |
| Allow 10 units/s | 50,313 | 1,195 | 3 | 183 |
| Fit on nine other surfaces | 49,948 | 5 | 0 | 545 |
| Allow 100 units/s | 49,246 | 0 | 0 | 1,247 |

## Method and limits

- Select every horizontal 228 g low-dynamics plot at the same nominal velocity and acceleration. Ten surfaces, one recording per surface, 62,721 observations. Each start pairs with the first sample at least 40 ms later, yielding 62,685 overlapping windows. Longer trials contribute more windows. We assume the plots use elapsed seconds and retain their native Suction scale. No conversion to kPa or load capacity is assumed.
- Round readings down to tenths. Skip decisions starting below 20. Project each remaining reading over the actual endpoint interval using integer ceiling loss and zero added sensor error. A floor below 20 withholds the hypothetical grant. Compare that floor to the later measured signal even after a refusal. Check only sampled endpoints. Endpoint timestamps determine the evaluation horizon retrospectively. This is a signal study without independent ground truth about grip, device latency, bias, intermediate extrema or successful release.
- For each held-out surface, search integer rates from 0 through 1,000 units/s for the smallest rate with zero floor violations on the other nine. Use the maximum of their individual minima because the floor decreases monotonically with rate. Nine folds selected 42 and the fold excluding grit-220 selected 35. All five held-out misses occurred on grit-220. An exploratory threshold of 20 and a 40 ms minimum interval illustrate the calculation. Rates and counts are descriptive. The windows share observations and cannot establish reliability on unseen equipment.
- For your own CSV supply --csv with columns surface,elapsed_ns,suction, strictly increasing timestamps per trial and a distinct label per trial. Specify --threshold, --rate and --ms in the same signal units and milliseconds. With --require-bound, any violated prediction returns 1. With no violations but at least one trial lacking eligible starts, the tool returns 2 for insufficient coverage. A refusal from an eligible start still tests the bound. The tool cannot establish sensor accuracy, noise allowance or maximum actuator time. Measure those separately before using a contract.

## A second motion profile with a frozen contract

**Reject the low-motion fit for the higher-dynamics profile.** Before retrieving the medium-dynamics traces, we fixed the [test plan](holdout-plan.json) using only the low-dynamics fit. This was an internal holdout on previously published data. There was no independent preregistration or new physical collection. We kept all horizontal 228 g trials at 0.3v and 0.5a, using the same ten surface labels. The proposed rate of 42 units/s is the smallest whole rate covering the eligible low-dynamics observations. We retained the illustrative threshold of 20, zero additional error and minimum horizon of 40 ms.

Run `python commission/holdout.py` to compare the [QNX output](holdout.json) with the [medium-profile measurements](medium.csv). On these 73,540 overlapping windows the proposed rate **overestimated the signal 13 times and admitted three below-threshold endpoints**. All three occurred on the sinusoidal surface. The constant-reading comparison admitted 75 below-threshold endpoints. A rate of 100 had zero observed misses, withholding 1,469 above-threshold endpoints versus 531 at 42. These are sampled signal comparisons. They do not demonstrate a safe operating rate.

| Surface | Eligible starts | Grants | Missed lower bounds | Grants ending below 20 | Withheld above 20 or equal |
|---|---:|---:|---:|---:|---:|
| 3D-print-rough | 7,823 | 7,729 | 0 | 0 | 78 |
| 3D-print-smooth | 9,889 | 9,887 | 0 | 0 | 2 |
| Cardboard | 7,666 | 7,513 | 2 | 0 | 133 |
| Foam | 7,781 | 7,655 | 0 | 0 | 120 |
| Grit-120 | 0 | 0 | No coverage | No coverage | 0 |
| Grit-220 | 147 | 138 | 3 | 0 | 5 |
| Grit-320 | 7,031 | 6,879 | 0 | 0 | 135 |
| Plastic film | 9,633 | 9,605 | 0 | 0 | 24 |
| Sinusoidal XY union | 6,589 | 6,558 | 0 | 0 | 27 |
| Sinusoidal | 103 | 95 | 8 | 3 | 7 |

Use `python commission/holdout.py --archive fera_piab.zip` to verify extraction. The same attribution and CC BY 4.0 license below cover both CSV files. Run `python commission/holdout.py --guest gp-local` after the low-profile guest study to refresh the recorded comparison with the same executable. The additional 35 units/s comparator is calculated on the host only.

## From the measured trace to a transaction

Run `python commission/challenge.py` to check the [zero allowance](challenge-0.json) and [one-unit allowance](challenge-1.json) guest runs. [Mapping version 1](challenge.py) selects the worst held-out grit-220 miss and maps its two values to simulated pre- and post-action observations. One wire unit represents a tenth of the published signal. The rate of 35 becomes 350. The challenge sets a deliberately discriminating threshold of 22.0 and a 25 ms action budget. These are test choices made after examining the counterexample. They do not come from device specifications.

The adapter supplies the two measured values to simulated processes. Acquisition ages come from the new QNX run, so this does not recreate the original motion timing. The other channels and recovery feedback are synthetic. At zero allowance, the recorded 8.174599 ms sample age plus 25 ms budget yields a projected 22.4. The broker grants once, then refuses confirmation at 21.8 and compensates. With a one-unit allowance it refuses before dispatch. Both masks stay held. This is a regression fixture for testing changed assumptions. Choosing a production error allowance would require separately validated instrumentation.

## Turn another CSV into an acceptance case

Run these from the checkout. The first command exports an inspectable plan, a SHA-256 fingerprint of the normalized source data, the offending time window and a commissioning suite. The second command repeats the same export and runs it on the configured QNX guest. Each new trial needs a fresh output directory to preserve previous evidence.

~~~powershell
python commission/witness.py commission/suction.csv grit-220 build/review-a --rate 35 --threshold 22 --unit signal --expect bad_effect
python commission/witness.py commission/suction.csv grit-220 build/review-a --rate 35 --threshold 22 --unit signal --expect bad_effect --guest gp-local
python commission/check.py build/review-a/suite.json --records build/review-a
python commission/witness.py commission/suction.csv grit-220 build/review-b --rate 35 --threshold 22 --unit signal --error-tenths 10 --expect margin --guest gp-local
~~~

Substitute a new CSV and series label, set the signal unit, rate per second, threshold, observation interval (--ms), action budget (--budget) and assumed positive error in tenths. By default the exporter requires the worst miss to straddle the chosen threshold. Add --crossing to choose the largest miss among only the threshold crossings. The live result prints the original interval and floor alongside the guest horizon and floor or a refusal. It refuses to invent a failure if none is found. The generated plan uses integer tenths and the wire maximum of 100000. The guest trial runs the normal simulated wafer channels with no additional fault injection. Its fresh sample ages can lead to a different result. The suite fails on a changed expectation. Review the example [before](witness-a/mapping.json) and [after](witness-b/mapping.json) mappings with their separate QNX captures.

## Reproduce on target

Use the [Windows and VMware setup](../docs/QNX.md) with an existing build directory. From the repository root in an SDP-enabled shell run the following. The second command deploys the executable, reads it back, runs the measured trial and replaces measured.json only after comparison succeeds.

~~~powershell
qcc -Vgcc_ntox86_64 -std=gnu11 -O2 -Wall -Wextra -Werror -Itestbed commission/measured.c testbed/policy.c -o build/measured
python commission/study.py gp-local
~~~

The host sends per-surface point counts, fitted rates and timestamped signal values. The C program pairs points using a forward scan. Python independently locates endpoints by binary search. Each raw stdout row gives the zero-based surface index in CSV order, rate, window count, grants, floor misses, threshold misses and withheld opportunities.

## Data credit and reconstruction

[**Suction-based Gripping and Sealing Data under Dynamic Robot Motions**](https://doi.org/10.5281/zenodo.17572045), Michele Rocca, Sheldon Andrews, Kenny Erleben and Hang Yin, 2025, Zenodo. The authors recorded a UR5e and Piab suction system. The [CSV subset](suction.csv) is adapted under [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). The authors have no affiliation with this analysis. Changes include selecting plots, extracting one signal, converting the horizontal coordinate to rounded nanoseconds and adding surface labels. The source dataset and its derivatives retain their attribution separately from the MIT code.

Download fera_piab.zip from the linked record to reproduce. Zenodo lists archive MD5 1add181221e426a74cb595b654b4d258. This checkout used byte ranges for the central directory and all twenty matching members across both profiles, verifying their ZIP CRCs. The full archive digest was not checked. Run the following in PowerShell 7.4+.

~~~powershell
python commission/extract.py fera_piab.zip > reproduced.csv
python commission/replay.py --csv reproduced.csv --rate 35
~~~

The extractor parses embedded Plotly data as JSON and little-endian doubles without running scripts or loading serialized Python objects. The normalized CSV SHA-256 is in measured.json.

## Bring a controller export

Copy [example.json](example.json) next to your CSV. For an offline profile keep just the first five fields. Choose a loss rate in units per second, a threshold in signal units, a minimum observation interval in milliseconds and a minimum grant count per surface before examining outcomes. Set csv relative to the manifest. Invoke the same command with your file.

~~~powershell
python commission/decision.py --contract commission/example.json --require-fit --json
python commission/test_decision.py
~~~

A missed floor means REJECT and exit 1 with --require-fit. Without misses, a surface below min_grants means INSUFFICIENT and exit 2. Otherwise NO OBSERVED VIOLATION exits 0. Per-surface grants, eligible starts, withheld opportunities and misses expose uneven coverage. Overlapping windows are correlated. No result authorizes equipment operation.

For a crossing, generate a witness with --crossing --unit signal --expect bad_effect and your own rate, threshold, --ms and --budget. Preserve the endpoint.csv from that guest trial alongside the four generated JSON files. Keep all manifest fields and pin the approved arena binary digest independently. Set series and witness directory. The command reconstructs the chosen crossing and validates the plan, simulated application, compensation and held resources. A missing tail after application, including loss of the endpoint before shutdown, leaves the record unresolved. This tests incomplete evidence offline. No live endpoint death is claimed.

An optional clock object binds the trial to a constant offset and symmetric error bound in nanoseconds. Normalize controller identity and tokens to the [history schema](../docs/COMMISSIONING.md) first. Add offset_ns to device time to obtain estimated guest-relative time. Supply uncertainty_ns covering synchronization, quantization and drift throughout the trial. Each mapped interval must contain its harness timestamp. The entire application interval must fit from driver receipt up to strictly before expiry and finish before the earliest recovery feedback. The earliest possible end must cover the last event. Uncertain timing or disagreement exits 2. The example shares one simulated clock. The tests perturb clock assumptions synthetically. Independent calibration, device identity across resets and field validation remain external responsibilities.
