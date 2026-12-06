# The same numbers on any processor

DIPLO should give the same answer for a star whatever computer runs it. Before this change it did not: two stars
in Trackway, the release benchmark, changed result depending on which GitHub machine they landed on (DIPLO 0.5 to
0.7.2). From `periodic_gates_v11` (configs `quick@8` and `full@8`) the search and the quick tests give the same
numbers, to the last digit, on every processor we have checked.

## What was wrong

Computers round every calculation to about 16 digits. Adding the same numbers in a different order can change the
last digit. Usually that doesn't matter, but a search picks the best of many nearly tied candidates, and a change in
the 16th digit can pick a different one. Three parts of DIPLO added up in an order that depended on the processor:

| Where | Why it depended on the processor | Seen on |
| --- | --- | --- |
| The dip search (box search) | Compiled with "fast math", which lets the compiler reorder sums to use the widest instructions the chip has: 4 numbers at a time on an AVX2 chip, 8 on an AVX-512 chip | Upside-down TIC 198492127 gained an 86.8-day signal on AMD EPYC 7763 machines only |
| Ranking the search's peaks | numpy's default sort uses a different routine on AVX-512 chips, and the two leave equal values in different orders | Upside-down TIC 219166768 had 922 tied scores; a different one won on the 7763s (68.66126 d instead of 68.661918 d) |
| The spin-period periodogram (spot cleaning, spin tests) | astropy's Lomb-Scargle runs on the linear-algebra library (OpenBLAS), which picks a different kernel per chip family | The spin power (rotPow) changed in its last digits between the AVX-512, AVX2 and older kernels |

## How it was found

`scripts/same_numbers.py` runs a star and records an exact fingerprint of the numbers after every step: the data,
the cleaning, the search, the peaks, the vetting. Run on two machines, the first step whose fingerprint differs is
where they part ways. The workflow `same numbers` runs it on 8 GitHub machines (GitHub hands out different
processors). On 6 Dec 2026 the 8 machines were 3 AMD EPYC 7763 (AVX2), 2 AMD EPYC 9V74, 2 AMD EPYC 9V45 and 1 Intel
Xeon 6975P (all AVX-512). The 7763s reproduced both Trackway flips exactly.

The 7763 can be imitated on any AVX-512 machine, which made it possible to test the fixes without waiting for
GitHub:

```
NUMBA_CPU_NAME=znver3 NUMBA_CPU_FEATURES=<this machine's features with every avx512 one turned off> \
OPENBLAS_CORETYPE=Haswell NPY_DISABLE_CPU_FEATURES=X86_V4,AVX512_ICL,AVX512_SPR \
python scripts/same_numbers.py --tic 219166768 --out imitated.json
```

## The fix (transit.exact)

- The box search has an exact twin, `exact.bls`: the same code, compiled without fast math, so every chip adds in
  the written order. A test checks the two copies stay the same code.
- The peaks are ranked with a stable sort: equal scores keep their original order.
- The spin periodogram is computed directly (`exact.ls_power`) instead of with astropy's fast approximation. Even
  sine and cosine are computed with plain arithmetic, rather than taken from the system's maths library, which
  differs between Linux and macOS. The result matches astropy's exact (slow) method to about 1 part in 10^13, and
  its fast method to about 1 part in 10^11.

All three are switched on only by the new cutoff file. Every cutoff in it is the same as before. The older
configs (`quick@7`, `full@7` and earlier) give exactly their old results, machine differences included.

Speed: no measurable change. On a 4-core machine, upside-down TIC 198492127 took 98-99 s and TIC 219166768
50-51 s, both before and after.

## What is not covered yet

- **Macs.** The fixed parts use only +, -, x and / in a fixed order, which every IEEE 754 chip (Intel, AMD, Apple)
  computes the same way. But the box search still takes a cube root from the system's maths library, and the deep
  tests (shape fit, pixels, TRICERATOPS) still use ordinary libraries. Same verdicts on a Mac are expected, but
  same digits are not yet checked.
- **The deep tests and TRICERATOPS.** These were not part of this check. TRICERATOPS is random by design, which
  is why its score is quoted as a range.
- **The circumbinary search** has its own copy of the peak ranking, with its own cutoff file; not changed here.
