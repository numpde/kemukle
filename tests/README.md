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
Ctrl+C cancels the active worker before disconnecting from the browser. If the
debug connection is unavailable, cleanup is reported and the worker's existing
35-second deadline remains the fallback.

The check uses the real module worker from that page's origin. It does not
navigate, close, or restart the browser. It checks every source atom and generated
H parent, connectivity, isotope, charge, H count, and specified atom/bond stereo
against RDKit, including both E and Z double bonds. This is chemistry/mapping
regression coverage; it does not establish UI, device, or network privacy quality.
Mapped source hydrogens remain in the canonical comparison; only generated,
unmapped hydrogens are removed. This preserves source-token parent identity.

To check rejection of changed chemistry and wrong hydrogen metadata without a browser:

```sh
python3 -B -m unittest discover -s tests -p test_chemistry_oracle.py
```

These oracle tests use serialized molecular graphs. The worker checks above
separately exercise OpenChemLib generation in the real browser.

For keyboard controls, focus the 3D viewer and check that bare `=` / `-` zoom
the molecule and `[` / `]` select atoms. Ctrl-, Alt-, or Meta-modified keys
must leave the model alone and remain available to the browser or operating
system. Plain Escape clears selection; modified Escape preserves it. Keep this
check separate from chemistry generation.

To check rendered input acceptance and keyboard behavior in the existing browser:

```sh
python3 -B -m unittest discover -s tests -p test_viewer.py
```

These checks navigate the existing tab and restore its original URL and draft.
They verify that malformed 2D input preserves the committed image and URL, ions
remain accepted, and modified Escape is not intercepted. Both views read new
SMILES with the same local molecule worker; only 3D requests a conformer.

To check interruption cleanup against the existing idle browser on port 9333:

```sh
python3 -B -m unittest discover -s tests -p test_checker_cleanup.py
```

This pauses a real checker worker, interrupts the checker process, and verifies
that the worker is gone and the page URL is unchanged. It creates no reports or
snapshots and does not reload or close the browser. Use `-B` to avoid bytecode
residue when importing the checker module.
