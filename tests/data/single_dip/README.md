# Stored single-dip measurements (scorecard replay)

`replay.csv.gz` holds every single-dip event (real dips, `sign` 1, and upside-down bumps, `sign` -1) and every planted
fake of the six single-dip searches up to 30 Nov 2026, each with the measurements of `transit.single.metrics` (v2 code,
unchanged in v3). `tools/transit/sreplay.py` replays any `single_transit_gates_vN.yaml` on them in seconds; the
scorecard lines `single_null_false_alarms` and `single_fakes_pass` come from it.

| Sample | Stars | Rows kept | Measurements from |
| --- | --- | --- | --- |
| TTS-0013 Sun-like dwarfs (single-transit run) | 12,820 | events above SES 15 (under 6 h) and 10 (6 h+) | `searches/TTS-0013/data/single_events*.csv`, A1 from `single_a1*.csv` |
| TTS-0042 Gaia companion hosts | 512 | events above 7 | `searches/TTS-0042/data/run/single_gated.jsonl.gz` |
| TTS-0072, TTS-0081, TTS-0084, TTS-0089 K dwarfs | 4 x 400 | events above 7, 4 x 400 fakes | re-measured from the light curves (shared cache) on 29-30 Nov 2026 with the same code, identical to the searches' own gate results (7,259 of 7,259 first failures match for TTS-0072) |

`a1_hits` is -1 where SkyBoT was never asked; it was asked for every event that passes all other gates with C10
switched off (26 look-ups on 30 Nov 2026). The replay counts an unasked upside-down bump as passing A1 (worst case).

Rebuild (about 50 minutes on 4 cores with a cold light-curve cache, needs network for SkyBoT):

```bash
export SD_WORK=/tmp/single_dip_work NUMBA_NUM_THREADS=1
python3 tests/data/single_dip/scripts/regate.py searches/TTS-0072 $SD_WORK/rg72
python3 tests/data/single_dip/scripts/regate.py searches/TTS-0081 $SD_WORK/rg81
python3 tests/data/single_dip/scripts/regate.py searches/TTS-0084 $SD_WORK/rg84
python3 tests/data/single_dip/scripts/regate.py searches/TTS-0089 $SD_WORK/rg89
python3 tests/data/single_dip/scripts/build_replay.py      # writes tests/data/single_dip/replay.csv.gz
```

(`calibration/single_transit_gates_v3.yaml` names the file by its first path, `tests/data/single_dip_replay.csv.gz`; it
moved here before the pull request merged.)

## Empty-sky control rows (DIPLO 0.5)

Rows with `sign` 0 are dips found in the empty-sky control (`tools/transit/skyctl.py`) of the four K-dwarf slices,
measured 1-2 Dec 2026 with `scripts/control.py measure` (settings: `control:` block of
`calibration/single_transit_gates_v5.yaml`) and added with `scripts/control.py add`. `control_coverage.csv` gives the
stars whose control was measured per sample (400 of 400 each; none for TTS-0013 and TTS-0042). Rebuild (about 6.5
hours, mostly TESScut downloads; use a scratch cut-out folder, not the shared cache):

```bash
export LCCACHE_BULK=/tmp/scratch-bulk CONTROL_DELETE_CUTOUTS=1 NUMBA_NUM_THREADS=1
for s in TTS-0072 TTS-0081 TTS-0084 TTS-0089; do python3 tests/data/single_dip/scripts/control.py measure <transit-trials>/searches/$s $SD_WORK/ctl/$s; done
python3 tests/data/single_dip/scripts/control.py add $SD_WORK/ctl/TTS-0072 $SD_WORK/ctl/TTS-0081 $SD_WORK/ctl/TTS-0084 $SD_WORK/ctl/TTS-0089
```
