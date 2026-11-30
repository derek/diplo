"""transit: the project's shared, tested toolkit for transit searches.

In plain words: one package that every planet search uses, in the order a signal flows through it.

    data      get a star's light curve and basic numbers (through the shared cache, lccache)
    periodic  search for repeating dips (box search), with a fair upside-down null
    single    search for one-off dips (single transits), same null
    vet       measure a periodic signal: depth, odd/even, secondary, seasons, ...
    known     is it already known? (TOI, CTOI, SPOC TCE, at every period ratio n/m <= 10)
    asteroid  was a known asteroid passing at that moment? (SkyBoT, VOTable only)
    sgates    single-dip gates (cutoffs from calibration/single_transit_gates_vN.yaml)
              (periodic gates are tools/gates.py, cutoffs from calibration/periodic_gates_vN.yaml)
    star      the star's own radius, mass and density from Gaia + 2MASS
    pixels    which star in the image actually dims? difference image + faint-neighbour limit
    aperture  is the missing light on the target or a pixel away? our own photometry in two circle sizes
    fit       transit fit with the star's density free, and the shape test
    vetters   LEO-Vetter and TRICERATOPS, each one call
    record    write every result to the shared verdicts table
    report    turn results into a plain-language case folder
    pipeline  the whole chain: search -> cheap gates -> deep tests -> verdicts -> report
    inject    plant fake transits and measure what the chain recovers

Rules built in (see AGENTS.md):
- every check returns a Check with outcome 'pass', 'fail' or 'unmeasured';
- missing data, NaN, empty input or an outage is 'unmeasured', and unmeasured never passes;
- cutoffs are never written in code; they come from frozen files in calibration/.
"""
__version__ = '0.1.0-rc10'  # x-release-please-version (PEP 440 reads it as 0.1.0rc3)
