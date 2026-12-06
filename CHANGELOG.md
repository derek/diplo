# Changelog

Written automatically by release-please from the commit messages (`feat:`, `fix:`, `docs:`, ...) when Derek merges
its release pull request. Entries for 0.1.0rc1 and 0.1.0rc2 were written by hand.

0.x versions are test releases for install and packaging problems: **not for real science yet.** Results are
the Transit Trials toolkit's; differences from it are listed in [DRIFT.md](DRIFT.md).

## [0.9.0](https://github.com/derek/diplo/compare/v0.8.1...v0.9.0) (2026-12-06)


### New

* the star's size is corrected for interstellar dust (deep_tests_v12) ([#131](https://github.com/derek/diplo/issues/131)) ([fdc4a05](https://github.com/derek/diplo/commit/fdc4a055f7d7babd076af382af23db5f5fe234a6))

## [0.8.1](https://github.com/derek/diplo/compare/v0.8.0...v0.8.1) (2026-12-06)


### Fixed

* TRICERATOPS takes a TESS image straight from TESScut when MAST's search fails ([#130](https://github.com/derek/diplo/issues/130)) ([2abff95](https://github.com/derek/diplo/commit/2abff95f7621e478dc3884fb7846af80a33dcf30))

## [0.8.0](https://github.com/derek/diplo/compare/v0.7.3...v0.8.0) (2026-12-06)


### New

* the flatness check's size bar is 10% of the dip, not 3% (0.8, periodic_gates_v10) ([#117](https://github.com/derek/diplo/issues/117)) ([910b22a](https://github.com/derek/diplo/commit/910b22a1b8983a8769bb596efa532a1a1fcea2b7))


### Faster

* vetting about 3x faster with identical results; Ember release check offline (0.8.1) ([#124](https://github.com/derek/diplo/issues/124)) ([33bd244](https://github.com/derek/diplo/commit/33bd244afd5db9e1469ce67efba2b182cdea610e))

## [0.7.3](https://github.com/derek/diplo/compare/v0.7.2...v0.7.3) (2026-12-06)


### New

* a first hunt that explains itself (welcome, starter stars, AI guide, no TRICERATOPS by default) and Gaia DR3 via ESA ([#119](https://github.com/derek/diplo/issues/119)) ([bd5e57d](https://github.com/derek/diplo/commit/bd5e57d311ce40663bb873ad9fc949ca191f81a9))


### Documentation

* keep the PyPI page free of stale version text ([#120](https://github.com/derek/diplo/issues/120)) ([7355836](https://github.com/derek/diplo/commit/735583619ceb82c56be7003df0684643d07feb4a))


### Other

* release 0.7.3 (no release candidates below 1.0) ([5d068c7](https://github.com/derek/diplo/commit/5d068c7c5fcdb633ae5a1c46b36e30fe61897938))

## [0.7.2](https://github.com/derek/diplo/compare/v0.7.1...v0.7.2) (2026-12-05)


### Fixed

* 0.7.2 — TRICERATOPS helpers share the main machine's setup, saved runs outlive lost runners, mirror test reuse ([#116](https://github.com/derek/diplo/issues/116)) ([e775f20](https://github.com/derek/diplo/commit/e775f20b3453a093abe04e810242e2da4ce97629))

## [0.7.1](https://github.com/derek/diplo/compare/v0.7.1-rc1...v0.7.1) (2026-12-05)


### Fixed

* the Quartermaster no longer counts its own card as Fable spend ([#113](https://github.com/derek/diplo/issues/113)) ([d1654bd](https://github.com/derek/diplo/commit/d1654bd0a8165ccfece0e07517ce889260c6f41c))


### Other

* release 0.7.1 (official, not a release candidate) ([ad6239d](https://github.com/derek/diplo/commit/ad6239da62556cd215557e9a32252f03736e4f09))

## [0.7.1-rc1](https://github.com/derek/diplo/compare/v0.7.0...v0.7.1-rc1) (2026-12-05)


### New

* fake-moon generator, cheap moon screens and first sensitivity numbers ([#98](https://github.com/derek/diplo/issues/98)) ([3958777](https://github.com/derek/diplo/commit/395877723ea711ea1e4f6d3ebc36f39e5fca0a3e))


### Fixed

* the release workflow step name had a colon followed by a space, so GitHub treated the whole file as broken; it now parses, and a test checks every workflow file. ([4d8d9fc](https://github.com/derek/diplo/commit/4d8d9fc4363f6227d1f6ff531a531e441af55f26))
* TRICERATOPS saves each run as it finishes so a retry continues from them ([#100](https://github.com/derek/diplo/issues/100)) ([087de56](https://github.com/derek/diplo/commit/087de5690725d3d114353a90ae8ecea074b66767))


### Faster

* TRICERATOPS runs side by side, over helper machines, and its star setup is saved (0.7.1) ([#92](https://github.com/derek/diplo/issues/92)) ([2c4b713](https://github.com/derek/diplo/commit/2c4b71384bdd4644fefe10786d4a64bae1d21e8f))


### Documentation

* every DIPLO release, RC and patch gets its own thread ([#107](https://github.com/derek/diplo/issues/107)) ([5ff49de](https://github.com/derek/diplo/commit/5ff49dea4280ba5bf21c651b2415d961d584e8c4))
* put the real-planet fixes first in the roadmap (0.8 flatness, 0.9 restless stars, 0.10 hold-out), renumber 0.8-0.17 ([#111](https://github.com/derek/diplo/issues/111)) ([8868d70](https://github.com/derek/diplo/commit/8868d70f17bb0827c8e98d31cbddc28d3a994b06))
* second roadmap queue, 0.24 to 0.43, with evidence and success measures ([#104](https://github.com/derek/diplo/issues/104)) ([0643071](https://github.com/derek/diplo/commit/0643071537316b25e0fc1902a7b19651e6a6e979))


### Other

* cut this release as 0.7.1 (0.7.1-rc1), not 0.8.0 ([#110](https://github.com/derek/diplo/issues/110)) ([f6bf32d](https://github.com/derek/diplo/commit/f6bf32d30b986886c0ebaba6b15008495e2457af))
* start the 0.8.0 release candidates (0.8.0-rc1) ([41eed13](https://github.com/derek/diplo/commit/41eed1325abc0c7242d8eacbfb548acddd0ddbb1))

## [0.7.0](https://github.com/derek/diplo/compare/v0.7.0-rc5...v0.7.0) (2026-12-05)


### Other

* release 0.7.0 (official, not a release candidate) ([b1b4b97](https://github.com/derek/diplo/commit/b1b4b97144a18918283a9acbe1ab503355d64935))

## [0.7.0-rc5](https://github.com/derek/diplo/compare/v0.7.0-rc4...v0.7.0-rc5) (2026-12-05)


### Documentation

* bigger roadmap (0.13 to 0.23 queue, test bench) ([#89](https://github.com/derek/diplo/issues/89)) ([3753295](https://github.com/derek/diplo/commit/3753295546030f2e3f1a7fa627ef6d5d5f150e7d))
* per-dip timing is 0.14 and exomoons 0.15, right after Kepler; later queue moves down ([#95](https://github.com/derek/diplo/issues/95)) ([089d664](https://github.com/derek/diplo/commit/089d6649d7bf4d725ef5807ac62cc0cd5c03b336))

## [0.7.0-rc4](https://github.com/derek/diplo/compare/v0.7.0-rc3...v0.7.0-rc4) (2026-12-05)


### New

* fall back to the public AWS copy of TESS light curves when the archive and MAST mirror fail ([#82](https://github.com/derek/diplo/issues/82)) ([b6f5dc9](https://github.com/derek/diplo/commit/b6f5dc915f8a2da3fb0f49839d4bf1513fefc59e))

## [0.7.0-rc3](https://github.com/derek/diplo/compare/v0.7.0-rc2...v0.7.0-rc3) (2026-12-05)


### New

* optional shared light-curve copy (LCCACHE_REMOTE) and a fast cache size check ([#77](https://github.com/derek/diplo/issues/77)) ([e3a7bc5](https://github.com/derek/diplo/commit/e3a7bc5f7d54726b127d288f1eab0b4e7172f277))
* write the shared index gzipped by default ([#51](https://github.com/derek/diplo/issues/51)) ([8502088](https://github.com/derek/diplo/commit/8502088aa988b5cc642509c6888de8e9359f44ab))

## [0.7.0-rc2](https://github.com/derek/diplo/compare/v0.7.0-rc1...v0.7.0-rc2) (2026-12-05)


### Documentation

* add speed work to the roadmap (four batches, no result may move) ([#72](https://github.com/derek/diplo/issues/72)) ([45ac948](https://github.com/derek/diplo/commit/45ac948d6928207ab816ecfec404749be76afb06))
* plain-words 0.7 summary for the release notes; roadmap states for 0.6 and 0.7 ([#76](https://github.com/derek/diplo/issues/76)) ([0234005](https://github.com/derek/diplo/commit/0234005e7b6eb2bdcbb97a7ae772502b34d4c7e9))

## [0.7.0-rc1](https://github.com/derek/diplo/compare/v0.6.0...v0.7.0-rc1) (2026-12-04)


### New

* a TRICERATOPS answer made without the star's own numbers, or the placeholder it gives then, is not measured instead of a score (deep_tests_v10, configs quick@4 and full@4) ([#59](https://github.com/derek/diplo/issues/59)) ([5601694](https://github.com/derek/diplo/commit/5601694f1142694716eb54fa580e6869e1286680))


### Documentation

* always keep at least two release threads open (docs/RELEASING.md) ([5601694](https://github.com/derek/diplo/commit/5601694f1142694716eb54fa580e6869e1286680))


### Other

* start the 0.7.0 release candidates (0.7.0-rc1) ([c861763](https://github.com/derek/diplo/commit/c8617637447e64f44999bd6bcb55de88c3326680))

## [0.6.0](https://github.com/derek/diplo/compare/v0.6.0-rc1...v0.6.0) (2026-12-04)


### Other

* release 0.6.0 (official, not a release candidate) ([40b5d73](https://github.com/derek/diplo/commit/40b5d73988c777a08dff8a550f3f469adfef5c90))

## [0.6.0-rc1](https://github.com/derek/diplo/compare/v0.5.1-rc1...v0.6.0-rc1) (2026-12-04)


### New

* the mirror test for pulsating stars (0.6, periodic_gates_v9) ([#60](https://github.com/derek/diplo/issues/60)) ([711ce92](https://github.com/derek/diplo/commit/711ce9265296b968edb1b19c274302ad074f3e79))


### Fixed

* correct TESS exposure times for sectors 14-26 (30 min), off until a new cutoff file switches them on ([#62](https://github.com/derek/diplo/issues/62)) ([e97f419](https://github.com/derek/diplo/commit/e97f41961296b944fe46c2855ef6de041f2e5994))
* Gaia look-ups use ESA's archive when the Heidelberg copy does not answer ([#61](https://github.com/derek/diplo/issues/61)) ([5ce506d](https://github.com/derek/diplo/commit/5ce506d29f632bfb2c3f92980872965e8db6b92e))

## [0.5.1-rc1](https://github.com/derek/diplo/compare/v0.5.0...v0.5.1-rc1) (2026-12-03)


### Fixed

* **ci:** release bot crashed starting the deep scorecard (argument clash on 'ref') ([#57](https://github.com/derek/diplo/issues/57)) ([55cf266](https://github.com/derek/diplo/commit/55cf266fd2136d8b3a587e86a61ce182b9733e9d))


### Documentation

* plan 0.8 for small dips on restless stars; light curves move to 0.9, Kepler/K2 to 0.10 ([#52](https://github.com/derek/diplo/issues/52)) ([bc50e48](https://github.com/derek/diplo/commit/bc50e48fc2c9ae2172b303c6adb13c59c06392fa))
* schedule the Gaia black-hole search fix as 0.9 ([#53](https://github.com/derek/diplo/issues/53)) ([3894438](https://github.com/derek/diplo/commit/38944383b99f67e547bdcfa245e4509e5635ed6c))


### Other

* start the 0.5.1 release candidates (0.5.1-rc1) ([103eb95](https://github.com/derek/diplo/commit/103eb95cb5c8fbb70eddd346b3b772651eeeb9f1))

## [0.5.0](https://github.com/derek/diplo/compare/v0.5.0-rc1...v0.5.0) (2026-12-02)


### Other

* release 0.5.0 (official, not a release candidate) ([#48](https://github.com/derek/diplo/issues/48)) ([cb873e7](https://github.com/derek/diplo/commit/cb873e7ee9229a0cd9b3f07e0533526e4a23d0f4))

## [0.5.0-rc1](https://github.com/derek/diplo/compare/v0.4.0...v0.5.0-rc1) (2026-12-02)


### New

* second noise test for single dips (empty-sky control, gate S1) ([#45](https://github.com/derek/diplo/issues/45)) ([bc18e39](https://github.com/derek/diplo/commit/bc18e3974b5418676d30ae41d5f25a9f2fd8b9d9))


### Documentation

* review the roadmap (0.4 released; TRICERATOPS guard as 0.7; one-off issues on watch) ([#44](https://github.com/derek/diplo/issues/44)) ([273aeb1](https://github.com/derek/diplo/commit/273aeb1a6a8a7d3cf5e910debc5aaeb6bbe70b62))


### Other

* start the 0.5 release candidates (0.5.0-rc1): a second noise test for single dips (empty-sky control, gate S1) ([#47](https://github.com/derek/diplo/issues/47)) ([e1425ea](https://github.com/derek/diplo/commit/e1425eae6984af06a3b41af041e7a5ac8a4391d4))

## [0.4.0](https://github.com/derek/diplo/compare/v0.4.0-rc2...v0.4.0) (2026-12-02)


### Other

* release 0.4.0 (official, not a release candidate) ([#42](https://github.com/derek/diplo/issues/42)) ([64acdb2](https://github.com/derek/diplo/commit/64acdb2fe9e6230fa9493fa6349799a9b721ee49))

## [0.4.0-rc2](https://github.com/derek/diplo/compare/v0.4.0-rc1...v0.4.0-rc2) (2026-12-02)


### Fixed

* read gzipped index parts; optional gzipped merge of the shared index ([#40](https://github.com/derek/diplo/issues/40)) ([be1f724](https://github.com/derek/diplo/commit/be1f72461ed9286849fb62cf6a56ebce6afba82f))

## [0.4.0-rc1](https://github.com/derek/diplo/compare/v0.3.0...v0.4.0-rc1) (2026-12-02)


### New

* the held-out check no longer calls a dip missing when the half it learned the timing from cannot say where the other half's dips fall; it says "not measured" instead (deep_tests_v9, configs quick@3 and full@3). Passes are unchanged and the check stays information only. Graded once on 122 settled TOIs it had never seen: real signals wrongly called missing 19 -&gt; 5, passes 81 = 81, upside-down passes 0 = 0; Transit Trials deep scorecard 28 of 28 lines the same as 0.3.0 (docs/HOLDOUT.md) ([c570113](https://github.com/derek/diplo/commit/c570113c04535abb88f7562cd2186a579dcbde61))


### Fixed

* say the 2-minute NASA detection row covers 2-minute targets only ([#35](https://github.com/derek/diplo/issues/35)) ([f021bb7](https://github.com/derek/diplo/commit/f021bb7a9b42c416623c01f698e3e9b3295b95c0))


### Other

* start the 0.4 release candidates (0.4.0-rc1): the held-out check calls a dip missing only when it knows where the dips fall ([#38](https://github.com/derek/diplo/issues/38)) ([c570113](https://github.com/derek/diplo/commit/c570113c04535abb88f7562cd2186a579dcbde61))

## [0.3.0](https://github.com/derek/diplo/compare/v0.3.0-rc1...v0.3.0) (2026-12-01)


### Other

* release 0.3.0 ([#30](https://github.com/derek/diplo/issues/30)) ([abeea87](https://github.com/derek/diplo/commit/abeea87a6074728e4f7c322c0b73617ee72e65b6))

## [0.3.0-rc1](https://github.com/derek/diplo/compare/v0.2.1...v0.3.0-rc1) (2026-12-01)


### New

* giant planets get the same flatness rule as small planets (giant_gates_v2, draft) ([15c2834](https://github.com/derek/diplo/commit/15c2834e79f5db3862464c173b653c617126a84a))
* giant planets get the same flatness rule as small planets (giant_gates_v2): on the held-back halves 12 of 20 Exoplanet Watch giants pass instead of 10, 14 of 28 settled giant planets are kept instead of 13, and no more false positives get through (7 of 34) ([9231698](https://github.com/derek/diplo/commit/92316982e1df2a4959f402eeff88bb8fbdf8dad0))
* the shipped configs quick@2 and full@2 use periodic_gates_v8; quick@1 and full@1 still ship unchanged, so 0.2 results can be reproduced exactly ([9231698](https://github.com/derek/diplo/commit/92316982e1df2a4959f402eeff88bb8fbdf8dad0))


### Fixed

* the light-curve cleaning no longer deletes the middle of dips deeper than 20 times the scatter (periodic_gates_v8, draft) ([d273656](https://github.com/derek/diplo/commit/d2736565e5b93f2986fec41aa24299cdd4aa2060))
* the light-curve cleaning no longer deletes the middle of dips deeper than 20 times the scatter, which shrank deep planets (WASP-18 b measured at a third of its depth) (periodic_gates_v8; Transit Trials deep scorecard 28 of 28 lines the same) ([9231698](https://github.com/derek/diplo/commit/92316982e1df2a4959f402eeff88bb8fbdf8dad0))


### Documentation

* make the header Diplodocus walk ([#26](https://github.com/derek/diplo/issues/26)) ([4da80ad](https://github.com/derek/diplo/commit/4da80adc63316f161df0f9f297ddef62b1ad7cba))
* plan a report cache on diplodic.us ([53209c8](https://github.com/derek/diplo/commit/53209c80cecb2fb1faaa0d06ab26a7888091cb28))
* plan for a faster TRICERATOPS, with measured timings, and ExoMiner++ roadmap line ([d75da27](https://github.com/derek/diplo/commit/d75da2755b295c2f69c2f4d609c3c752fa201f67))
* the roadmap records what 0.3 shipped and what it left for later (the spin test's weak-signal cutoff; giant-sized signals in DIPLO's own runs) ([9231698](https://github.com/derek/diplo/commit/92316982e1df2a4959f402eeff88bb8fbdf8dad0))


### Other

* start the 0.3 release candidates (0.3.0-rc1): the deleted-dip fix and the giant-planet flatness rule, each scored on its own ([9231698](https://github.com/derek/diplo/commit/92316982e1df2a4959f402eeff88bb8fbdf8dad0))

## [0.2.1](https://github.com/derek/diplo/compare/v0.2.0...v0.2.1) (2026-12-01)


### Faster

* the vetting step cleans each star's light curve once and reuses it for every signal (about 40% faster, same results) ([c4b03c0](https://github.com/derek/diplo/commit/c4b03c0bfa44bcb56a65ce560a8c188db2fc338b))
* vetting cleans each star's light curve once (about 40% faster, same results) ([3274f14](https://github.com/derek/diplo/commit/3274f14da6984628ade872060ba37834d535d523))


### Documentation

* roadmap item for an optional GPU search (for very large runs such as a full-frame sector), after 0.3 ([5d84d40](https://github.com/derek/diplo/commit/5d84d40f3deef5e2f9918d8fe91e966aaaed8344))
* roadmap item for an optional GPU search, after 0.3 ([889901a](https://github.com/derek/diplo/commit/889901a9fed998aea9d2a7b40692519573ccc87d))

## [0.2.0](https://github.com/derek/diplo/compare/v0.2.0-rc1...v0.2.0) (2026-12-01)


### Documentation

* the pulsating-star fix is not in 0.2: checked on 96 pulsating A and F stars it did not lower the upside-down cutoff and found no more planted planets that pass every gate, so it is parked on its own branch with its results in docs/PULSATION.md; the roadmap says so ([f8fceaa](https://github.com/derek/diplo/commit/f8fceaa56bd2adcbb7355711d39affe4daf8b18f))


### Other

* release 0.2.0: --config, neutral reports and rule files, the same results as 0.1.0 (Transit Trials deep scorecard 28 of 28 lines the same; upgrade check 16 of 16 cases the same) ([f8fceaa](https://github.com/derek/diplo/commit/f8fceaa56bd2adcbb7355711d39affe4daf8b18f))

## [0.2.0-rc1](https://github.com/derek/diplo/compare/v0.1.0...v0.2.0-rc1) (2026-11-30)


### New

* --config describes a whole run: which steps, which frozen cutoff files (by name, never numbers), which rules (none gives a neutral report) and which reports. DIPLO ships the quick and full configs; --quick and --rules are gone. Every result records the config's name, version and fingerprint ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))
* diplo check [--config ...] checks this computer for a config, and every run first does its fast local part (about a second) and stops before downloading anything if the config needs something missing (LEO-Vetter, diplo-setup, a writable folder). --check is gone ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))
* reports are neutral by default: what was measured and against which cutoff, with no verdict. A config with a rule file (such as the Transit Trials rules, gauntlet.yaml) adds a tier; the measurements are the same either way ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))
* tiers come from a rule file; DIPLO ships no rules of its own. Rules only read measurements, and something not measured never counts as a pass whatever a rule file says ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))


### Fixed

* the Gaia archive's maintenance page no longer floods the screen during the TRICERATOPS step (display only; an outage still makes the score not measured) ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))


### Documentation

* README, guide, install notes, troubleshooting and roadmap describe --config, neutral reports and rule files; AGENTS.md says DIPLO is now the only copy of the toolkit (Transit Trials pins it since 30 Nov 2026) and DRIFT.md is closed ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))


### Other

* start the 0.2 release candidates (0.2.0-rc1): --config, neutral reports and rule files; no science change ([a50f92e](https://github.com/derek/diplo/commit/a50f92e064a4082a5091e968e81298d27ecbe453))

## [0.1.0](https://github.com/derek/diplo/compare/v0.1.0-rc10...v0.1.0) (2026-11-30)


### Documentation

* DRIFT.md records why pi Men c's known answer changed, and that Transit Trials gives the same answer ([e948119](https://github.com/derek/diplo/commit/e948119006b1b11d827a4faa62a4d38c2f488c41))
* troubleshooting for uv not seeing a just-released version (--refresh), and for a run started in a deleted folder ([baf5ae0](https://github.com/derek/diplo/commit/baf5ae0d67657c6b0e06d5b619eba615292b5a4f))


### Other

* release 0.1.0, the first version that is not a release candidate (DIPLO gives the same results as the Transit Trials toolkit) ([39198f3](https://github.com/derek/diplo/commit/39198f30f42ae7456e1ab5e93b34ab454dfcbeab))

## [0.1.0-rc10](https://github.com/derek/diplo/compare/v0.1.0-rc9...v0.1.0-rc10) (2026-11-30)


### Fixed

* the dip-shape test judges the star's density from the fit's own profile, and the fit no longer crashes when its starting guess sits outside the allowed range (deep_tests_v8, from Transit Trials PR [#279](https://github.com/derek/diplo/issues/279)) ([04ee567](https://github.com/derek/diplo/commit/04ee5674c0925e60e0b860e93fd6637188f17faf))
* the single-dip test's cutoff is sized by the number of stars searched and its quiet-star test is relaxed (single_transit_gates_v4, from Transit Trials PR [#269](https://github.com/derek/diplo/issues/269)) ([71c8613](https://github.com/derek/diplo/commit/71c8613249b5856cf48189b685b286fd7d52bd5f))
* transit.record.Recorder no longer crashes when no verdicts table is given (transit.data.SHARED is back; Transit Trials PR [#278](https://github.com/derek/diplo/issues/278)) ([05c0de6](https://github.com/derek/diplo/commit/05c0de6892c17774e3ede47bf5e86b859c7a76a7))


### Documentation

* a roadmap of the planned releases, 0.1.0 to 1.0 ([c3bc9bb](https://github.com/derek/diplo/commit/c3bc9bba9225b505b76a780bbbcedabd7d4cfdab))
* the roadmap's 0.2 now has rule files, with the Transit Trials rules kept in Transit Trials ([5e1fdd2](https://github.com/derek/diplo/commit/5e1fdd223384d485e284f5407121300804ef366f))
* which light curves DIPLO reads, now in the guide and troubleshooting (moved out of the README) ([247fd2d](https://github.com/derek/diplo/commit/247fd2d867cb4eff865fa315d0bfef9e63ede81a))

## [0.1.0-rc9](https://github.com/derek/diplo/compare/v0.1.0-rc8...v0.1.0-rc9) (2026-11-30)


### Documentation

* README brought up to date (status, install with LEO-Vetter, known limits) and a linked list of the data and tools DIPLO relies on ([d5ade5e](https://github.com/derek/diplo/commit/d5ade5e6d5bae8593772858e11d7ea7d610da12f))

## [0.1.0-rc8](https://github.com/derek/diplo/compare/v0.1.0-rc7...v0.1.0-rc8) (2026-11-30)


### Fixed

* the toolkit always uses the download module installed next to it, never another copy found first (Transit Trials PR [#259](https://github.com/derek/diplo/issues/259), plan step 4) ([ea55c89](https://github.com/derek/diplo/commit/ea55c892ea293322f141d29dc23897e086a93c65))


### Documentation

* plan step 4 is done ([766bd74](https://github.com/derek/diplo/commit/766bd741a3ef8e5c8a89bbac4bc701c4c7ea0be6))

## [0.1.0-rc7](https://github.com/derek/diplo/compare/v0.1.0-rc6...v0.1.0-rc7) (2026-11-30)


### Fixed

* diplo --check warns instead of failing when VizieR or HEASARC (information-only catalogues) are down ([03d67b1](https://github.com/derek/diplo/commit/03d67b11aac961e0a9ec62c86b3b53f7f1fbcd09))


### Documentation

* animate the README header ([90929b9](https://github.com/derek/diplo/commit/90929b99c9a9b9211774a6c3a9f690290cb70ca4))
* animate the README header (the Diplodocus walks across the star as the dip is drawn) ([da5dfa4](https://github.com/derek/diplo/commit/da5dfa4973d19fbffc98f97f338d8b83a454a292))
* show measurement dots along the README header's light curve, add a social preview card ([14ebf16](https://github.com/derek/diplo/commit/14ebf1629fc06590bafa604b790aeacda5bc87a6))
* step-by-step Mac test for each official release, usable as a dry run on a release candidate ([232744a](https://github.com/derek/diplo/commit/232744abf4ad3ada6c47399bfd75cd7236063d46))
* wider, deeper dip and a higher light-curve line in the README header ([71bfcfb](https://github.com/derek/diplo/commit/71bfcfb7a6261861af5c4565be66ea0818d46cb3))
* wider, deeper dip, a higher line and measurement dots in the README header ([15b03c4](https://github.com/derek/diplo/commit/15b03c45762c3054f7a8460b0d4bbd9c275786c7))

## [0.1.0-rc6](https://github.com/derek/diplo/compare/v0.1.0-rc5...v0.1.0-rc6) (2026-11-30)


### Fixed

* the flatness test no longer rules out strong real signals (Transit Trials periodic_gates_v7); notch cleaning for strongly variable stars ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))


### Documentation

* a first-runs guide with two stars whose answers are known (TOI-270 and a Sun-like star with no known planet) ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))
* list the nightly check among DIPLO's own files ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))
* version plan: 0.1.0 is the first non-RC release and the switch-over version; 1.0 after review ([ad24dd5](https://github.com/derek/diplo/commit/ad24dd5ddf41cc1c865c606c02a20b4d834ea14b))

## [0.1.0-rc5](https://github.com/derek/diplo/compare/v0.1.0-rc4...v0.1.0-rc5) (2026-11-29)


### Fixed

* the dip-shape fit gives the same numbers every run; catch up with Transit Trials (pixel exclusion, Gaia DR4 lookup); examples use Ember ([4f213e2](https://github.com/derek/diplo/commit/4f213e24f11c6694991c21a6379fa6c7a9f770f5))


### Documentation

* 1.0 waits for professional review, not only for passing checks ([3a3caa9](https://github.com/derek/diplo/commit/3a3caa938d8fbaa68136d4059c62674efd7db5a0))
* examples use TOI-270 (a known planet system) and a Sun-like star with no known planet ([de4a108](https://github.com/derek/diplo/commit/de4a108cdc021fe6c742a7b2f2a104cc2094e99e))
* plan diplo timing and a read-only AAVSO step for older eclipse times ([01a8e57](https://github.com/derek/diplo/commit/01a8e573c86708e5ce44bdcec2779d65d9361bb0))
* restore the opening of the README's first sentence ([bf72c87](https://github.com/derek/diplo/commit/bf72c8768e5619a20f5dbf3df40f17d1a790312f))

## [0.1.0-rc4](https://github.com/derek/diplo/compare/v0.1.0-rc3...v0.1.0-rc4) (2026-11-29)


### Fixed

* diplo-setup is safe to run twice (a second run stopped TRICERATOPS importing) and repairs that ([79c23c2](https://github.com/derek/diplo/commit/79c23c246e0092a712b06c873fd15a80d7edde54))
* diplo-setup says it is checking TRICERATOPS instead of sitting silent for minutes ([0a35be0](https://github.com/derek/diplo/commit/0a35be009c727194c9010020475a38eae6f5caee))
* hide library warnings (invalid escape sequence, pkg_resources) in diplo-setup and diplo --check ([6b458d3](https://github.com/derek/diplo/commit/6b458d38279f75bfd99be7c9f1acb2f781bb6d04))
* progress bar no longer stuck during TRICERATOPS; Gaia maintenance pages hidden from the output ([fbcd8b3](https://github.com/derek/diplo/commit/fbcd8b3e85d3c24558502511b3a8e01f528b4aba))


### Documentation

* install Python 3.13 with uv when pyenv cannot build it ([1ec903f](https://github.com/derek/diplo/commit/1ec903fb164f7a66386c3ceaeb6207cedad99891))
* plan diplo inject, diplo survey and diplo scorecard as steps 6 to 8 ([bcb44fe](https://github.com/derek/diplo/commit/bcb44feced522d925c7ca2ae3931836074d3754c))

## [0.1.0-rc3](https://github.com/derek/diplo/compare/v0.1.0-rc2...v0.1.0-rc3) (2026-11-29)


### New

* `diplo --check` checks in about 30 seconds that this computer is ready: Python, the compiled parts, the download folders and every archive ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* each finished step stays on screen with its result (passed, failed with the reason, not measured, information only) and the time it took, plus a running "so far" line ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* every report and provenance.json ends with a "How to credit this" line, and CITATION.cff gives GitHub's "Cite this repository" ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* progress inside the long steps (TESS image cut-outs, TRICERATOPS run 3 of 5), a header line naming the star, and colour on terminals (NO_COLOR turns it off) ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))


### Fixed

* notices from other libraries about their own internals no longer clutter the screen ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))
* the time left now allows for TRICERATOPS's 20 runs (about 50 minutes) and follows each run as it finishes ([c4942d8](https://github.com/derek/diplo/commit/c4942d80bfff105acf46d048383e911c4d4ba1ad))


### Documentation

* troubleshooting asks pyenv for the Python 3.13 path instead of guessing it ([4f9a070](https://github.com/derek/diplo/commit/4f9a07000b785fe44299e45e782c84bf9a0520b6))
* troubleshooting guide for install and run problems, a changelog, rules for AI helpers, and a bug-report form that asks for `diplo --check` ([8fdcf99](https://github.com/derek/diplo/commit/8fdcf999d425c7474eb13b8798603428c0065813))

## 0.1.0rc2 (29 Nov 2026)
- **Needs Python 3.13 or newer**, TRICERATOPS 1.1 or newer, numpy 2.1+, scipy 1.14+. On Python 3.12 pip
  had quietly installed TRICERATOPS 1.0.x, whose TRILEGAL server fails with SSL errors, and batman was compiled
  against numpy 1 and crashed at the first deep test.
- Intel Macs: numba held below 0.62 (newer versions have no Intel-Mac build).
- A progress bar (step, rough percentage, minutes left); `--quiet` turns it off.
- Star names: `TIC38699429`, `TIC-38699429`, `"TIC 38699429"` or `38699429`.
- LEO-Vetter's divide-by-zero warnings hidden.
- Checks on every push: fresh installs on Linux, Intel Mac and Apple-silicon Mac; Python 3.12 refused. A release
  reaches PyPI only after a real star (TIC 278139343) comes out Ruled out.
- No change to any result.

## 0.1.0rc1 (29 Nov 2026)
- First release candidate: the Transit Trials toolkit as an installable package with the `diplo` command
  (give it a TIC and optionally a period; get an automatic tier, a test table, TRICERATOPS, plots, `case.yaml`
  and a plain report). Frozen cutoff files ship inside the package unchanged.
- Known problems, fixed in rc2: installs on Intel Macs and on Python 3.12 (see above).
