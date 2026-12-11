# SMILES Viewer quality criteria

Scope: `show.html`, `show-smiles.js`, and `show-molecule-worker.js`.
Independent regression runner: `tests/check_chemistry.py`.
These are acceptance criteria, not a claim that the current implementation passes.

## Round criteria and scope

Baseline: static hosting and the connected Chromium browser. Narrow layouts and
200% zoom-equivalent reflow are required checks. Actual touch-device, browser-zoom,
and other-engine behavior must be distinguished from emulation and reported as
unverified unless exercised; this document does not declare universal browser or
SMILES-dialect support. Unsupported syntax must be rejected explicitly, not
silently truncated. Standard molecular SMILES in the fixtures below form the
minimum supported input set.

The conditions in the second column are mandatory within this scope. The last
column names graded qualities beyond those conditions. Each criterion receives
its own findings, evidence, uncertainty, and x/10 assessment.

| Criterion | Must be true and why | Realistic counterexample | Decisive evidence | Graded qualities |
| --- | --- | --- | --- | --- |
| 1. Chemical fidelity | Accepted input preserves atoms, bonds/orders, charges, isotopes, specified stereochemistry, and H counts. A generated conformer is identified as generated. This prevents a plausible-looking picture from representing another molecule. | Aromatic parsing adds H or flips a specified stereocenter; an extension tail is ignored. | Compare input and output graphs and specified stereo using an independent chemistry implementation; verify explicit rejection of unsupported syntax. | Breadth of accepted chemistry, clear limits, repeatable geometry generation. |
| 2. Exact atom correspondence | A heavy-atom pick selects its full original atom token, including brackets. H picks select written bracket H-count notation where present, otherwise the parent token with an implicit-H indication. Explicit `[H]` has its own token. No guessed mapping or ambiguous 2D pick. | Parser reordering makes a click on Si select a C; a generated H is presented as a literal H token that does not exist. | Actual clicks and DOM selection ranges, plus atom-by-atom identity checks through parsing, generation, and serialization. | Discoverability, coherent selection across representative syntax and views. |
| 3. Predictable interaction | Pick/replace, click-away/Esc clear, click-to-caret, wheel-up-in/down-out, and drag/zoom preserving selection behave consistently. Focus alone does not activate a pick. This prevents manipulation from changing molecular identity. | A native click clears the atom it just selected; dragging picks another atom; clearing moves the caret. | Pointer/keyboard flows and resulting model/text selection, including repeated activation and nearby non-events. | Consistency, control feel, ease of repeated exploration. |
| 4. Clear, stable presentation | Minimal input/action/3D-toggle UI; atom feedback stays inside the viewer without shifting the form, viewer, or page. Highlight brightens the atom's own hue where possible, enlarges radius at most 10%, and restores on clear. Focus is distinct. | A comment inserts a row above the molecule; selecting Si turns it blue or obscures neighbors with a large sphere. | Rendered inspection, before/after layout measurements, original/selected/restored styles and screenshots. Validation errors are assessed for useful placement, not mistaken for atom feedback. | Hierarchy, legibility, restraint, visual comfort. |
| 5. Trustworthy input and URL state | Enter/Render commit the draft; typing alone does not clear the last rendering. Committing empty input clears it. Errors, view changes, and background work preserve drafts. Picking cannot use offsets from another molecule. Successful URL state restores SMILES and view on reload, decoding once. | A pending result overwrites newly typed text; toggling submits a draft; `%99` breaks a shared link. | Draft/error/empty/pending/view-change flows; URL round trips, encoded ring/stereo/charge cases, failure before commit. Back/forward history is not promised by replace-in-place sharing. | State clarity, predictable restoration and recovery. |
| 6. Accessibility | Every exposed action, including 3D atom selection and clearing, has a keyboard path. Names, native semantics, checked/selection states, focus, and feedback announcements describe the actual action. | A user enters 3D using the keyboard but cannot choose an atom; focus styling impersonates selection. | Keyboard-only tasks and accessibility tree; semantic and announcement inspection. | Focus order, announcement quality, contrast (4.5:1 normal text, 3:1 meaningful boundaries/focus), 44px primary and 24px atom targets. Numeric proxies do not establish operability. |
| 7. Responsive layout | Form, molecule, hit targets, feedback, and selected token remain usable at 320/390/1280 CSS pixels and 200% zoom-equivalent reflow, without body horizontal overflow. | A width check passes while 2D hit targets drift away from drawn atoms after resize. | Rendered layout, actual picks and measured target alignment after resize/reflow; separate evidence for real devices or actual browser zoom. | Space use, zoom/device coverage, touch ergonomics where verified. |
| 8. Responsive work and recovery | Conformer computation runs off-thread and its worker lifetime is bounded to 30 seconds including startup. Completion, failure, cancel and timeout terminate it. Current intent wins; pending work is perceptible; prior usable structure and drafts survive failure. Retry and switching to 2D work. | A finished old job replaces newer intent; an expired worker leaves the action blocked forever; retry multiplies workers. | Controlled delayed, failed, timed-out and cancelled work; observed commits, pending state, termination, retry, and retained state. | Responsiveness, failure distinctions, pending accessibility, cleanup robustness. |
| 9. Local computation and resources | Molecule parsing/generation stays in-browser; molecule data is not disclosed in third-party requests, bodies, query strings or referrers. Public CDN code/resources may be fetched. Retained workers, models and contexts remain bounded during repeated use. | A remote conversion request or Referer contains SMILES; repeated picks/renders retain models or live workers. | Actual network capture including worker requests; repeated-render/cancel resource observations and source inspection. | Lazy loading, pinned dependencies, bounded cache choices and efficient reuse. |
| 10. Maintainable implementation | Static hosting works without a Node build; source mapping fails closed on broken invariants. Changes remain understandable through clear ownership of draft/rendered data, views, selection and work. | Neat code silently falls back to an atom index after a mapping failure; state copies diverge. | Trace owners and failure/commit paths in source; focused behavioral and independent chemistry evidence. Internal cleanliness never substitutes for criteria 1–9. | Locality of changes, clarity, economical abstractions and durable validation. |

## Required verification

Use the working molecule:

```text
COc1cccc(OC)c1-c1ccccc1P1CC[Si](C)(C)CC1
```

Also cover:

- Simple and aromatic molecules: `CCO`, `c1ccccc1`.
- Specified stereochemistry: `N[C@@H](C)C(=O)O`, `F[C@](Cl)(Br)I`,
  `F/C=C/F`, and `F/C=C\F` (both double-bond configurations).
- Explicit hydrogen and isotopes: `[H]OC([2H])(Cl)Br`, `[1H]OC`.
- Existing atom maps and bracket fields: `[13CH3:42][C@@H:5](O)F`.
- Charges and disconnected fragments: `[NH4+].[Cl-]`.
- Percent-numbered ring closures: `C%99CCCCC%99`, including URL reload.
- Empty input, malformed input, and long valid input.

Exercise full flows, including repeated picks, click-away, Esc, drag and wheel
non-selection, draft editing, view changes during generation, clearing, reload,
failed downloads, unavailable WebGL, timeout, cancellation, and recovery.

Verify chemistry and source correspondence against an independent chemistry
implementation, not solely the library performing the conversion. Verify
interaction through actual browser actions, DOM selection ranges, and observable
state. Compare layout measurements before and after feedback; inspect rendered
desktop and narrow views. Source-text checks alone do not establish usability or
runtime correctness. Desktop viewport emulation does not establish touch-device
or cross-browser support.

## Assessment

Record mandatory conditions as **Pass**, **Fail**, **Unverified**, or **Deferred**,
with evidence and concrete remaining defects, and grade each criterion x/10.
Use these qualitative anchors before assessing:

- **10**: mandatory behavior directly evidenced across the defined cases, with no material defect in the assigned slice.
- **8**: sound core behavior; only bounded low-impact defects or evidence limits.
- **6**: common flows work, but a meaningful failure class or important proof gap remains.
- **4**: recurring failures in the criterion's core purpose.
- **2**: mostly missing or unusable.
- **0**: absent or fundamentally contrary to the required outcome.

Interpolate other scores with reasons. No desired numeric threshold has been
specified. Mandatory failures and missing mandatory proof remain explicit
regardless of the score. Do not average
away incorrect chemistry, wrong atom correspondence, lost input, stale results,
or molecule-data disclosure. Passing checks are evidence for the paths exercised,
not proof of every supported input or environment.

The working molecule's existing 2D overlap is explicitly deferred at the user's
direction. Keep it recorded as a limitation, not a passed depiction check;
ambiguous picking must remain explicit and 3D must remain available.
