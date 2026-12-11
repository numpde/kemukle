# Chemistry checks

Requires Python 3 and RDKit for an independent chemical comparison. The viewer
itself remains a static site with no Python or Node dependency.

Open `show.html` over HTTP in an existing Chromium browser with a debugging port,
then run:

```sh
python3 tests/check_chemistry.py --port 9333 --output /tmp/chemistry-checks.json
```

For a focused stereo check:

```sh
python3 tests/check_chemistry.py --port 9333 --smiles 'F/C=C/F' 'F/C=C\F'
```

Each fixture runs and reports separately. Failed chemical comparisons remain
failures with `-O` or `PYTHONOPTIMIZE` enabled; interrupted runs save completed
results when `--output` is supplied.

The check uses the real module worker from that page's origin. It does not
navigate, close, or restart the browser. It checks every source atom and generated
H parent, connectivity, isotope, charge, H count, and specified atom/bond stereo
against RDKit, including both E and Z double bonds. This is chemistry/mapping
regression coverage; it does not establish UI, device, or network privacy quality.

For keyboard controls, focus the 3D viewer and check that bare `=` / `-` zoom
the molecule and `[` / `]` select atoms. Ctrl-, Alt-, or Meta-modified keys
must leave the model alone and remain available to the browser or operating
system. Keep this check separate from chemistry generation.
