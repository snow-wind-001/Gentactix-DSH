# Release QA tools

Run from the repository root. These tools create evidence under `.cache/qa/`;
never publish that directory because it can contain model outputs and local paths.

## Repeatable offline checks

### Fixed-source reader acceptance matrix

Run with the API runtime Python environment (`requirements.txt` and
`requirements-dsh.txt`), installed frontend dependencies, and installed
Playwright browsers. The runner builds the current frontend,
starts isolated loopback services, and writes `summary.md`, `result.json` and
per-case logs under a new `--out` directory.

```bash
python -m tools.qa.fixed_reader_acceptance --out .cache/qa/fixed-reader-core
python -m tools.qa.fixed_reader_acceptance --profile full --desktop --out .cache/qa/fixed-reader-full
python -m tools.qa.fixed_reader_acceptance --profile full --desktop --multiprocess --archival-regressions --out .cache/qa/full-archive-acceptance
```

Both profiles use Chromium, Firefox and WebKit by default. `--engines` can
select a subset and `--browser-cache` can point to another existing browser
installation. `full` adds the complete 67-entry read and backup round trip,
failure and recovery checks, narrow map and reader controls, and the user
guide walkthrough with invalid model-address rejection and cold readback.
It also checks where keyboard focus lands after explicitly opening or returning
to an archive, at narrow and wide viewports. Use `python -m tools.qa.archive_open_focus
--frontend frontend/dist --out <new-evidence>` to run that case on its own.
On Linux, `--multiprocess` adds four archive cases, a shared-model-config
case, and a launch-readiness recovery case. These reject a stale connection
test, reconcile a draft, and check whether the same window recognizes a peer
repair or a restored key. They do not contact a model provider. `--desktop`
adds Linux source Electron checks without building an installer. Missing
browser executables are failures, and omitted cases are recorded as not run.
With `--archival-regressions`, the runner checks the archive fault modes
below on all selected engines. It also checks UTF-8 backup integrity and
completion after import, question isolation across two windows before and
after a refusal, and cancellation of a known question during a status outage.
It completes a 12-entry fixture documentary in isolated Chromium before
reopening it without writes. With
`--desktop`, it also terminates the real Linux managed backend and verifies
that the same window reconnects without adopting an invalid archive snapshot.
A separate desktop crash test recovers both saved annotation receipts and
follows their citations back to the original question or review without writes.
These checks use `playwright-cli`, isolated checkpoints and offline model
fixtures. The report does not cover multi-waypoint actions, live model
execution, DSH, AFSIM or an installer.

The full profile reuses its private completed 67-entry fixed reader to test
the saved-library steps in the Chinese guide. It seeds eight complete copies
and 36 short archives across two titles, starts a fresh backend for each
browser, and verifies incremental listing, title/version and exact-ID
filtering, keyboard clear, refresh, cancelled delete, and a read-only visit
from a statistic to its linked document. It verifies the backup's identity
and digest and compares the SHA-256 of all checkpoints before and after.
To run only this case after building the frontend, use
`python -m tools.qa.saved_library --frontend frontend/dist --source <private-completed-checkpoint> --out <new-evidence>`.

The full profile also adds three completed checkpoints after the server and
browser are already running. It holds the second list response while the
reader searches for the last ID using full-width characters. It checks the
3/4/5 visible and 2/1/0 remaining counts, preserved search text, exact opened
instance, recovery at entry 67 in a fresh backend, and unchanged checkpoint
hashes. Run this case alone with `python -m tools.qa.warm_archive_library
--frontend frontend/dist --source <private-completed-checkpoint> --out <new-evidence>`.

To repeat the late-arrival case at the actual local Core HTTP gateway, stage
a production web build separately from `frontend/dist` and inject the
container bootstrap. Use the ID of an existing local Core image with no
AFSIM payload. This test overlays the staged web build and the current
listing, storage and checkpoint codec modules on that image, uses private data, and does not
build or publish an image.

```bash
qa_web="$PWD/.cache/qa/core-warm-frontend"
npm --prefix frontend run build -- --base=/ --outDir "$qa_web"
node docker/inject_web_bootstrap.mjs "$qa_web/index.html"
cp docker/container-config.js "$qa_web/container-config.js"
python -m docker.qa.warm_archive_core --frontend "$qa_web" \
  --image-id-file <local-core-image-id-file> --source <private-completed-checkpoint> \
  --out <new-evidence>
```

Chromium opens the matching entry through the gateway. A second container
on the same loopback port reads the same saved entry through the API. Both
stop normally, and all five archive hashes must remain unchanged.

The same staged web build and local Core image can check browser storage with
`python -m docker.qa.browser_resume_storage --frontend "$qa_web" --image-id-file <local-core-image-id-file> --out <new-evidence>`.
Each browser uses two tabs, isolates a failure in each of the two local stores,
and checks that reload restores the newer archive and repairs the older record.
The fixture archives are checked by SHA-256 after the browser run.

For cold-open performance, use `python -m tools.qa.fixed_reader_restore_benchmark
--source <private-completed-checkpoint> --out <new-json-report>`. Each sample
checks API readback in a fresh offline backend, then repeats the read in
the same process. It separates file read, decoding, structure validation,
source sharing and the canonical signature. Timings are measurements on
that machine and fixture, not a release threshold. Do not benchmark while
other suites are running.

The full profile also holds a saved-list read while another client deletes
or reimports a private archive under the same ID. In each selected browser
at 320 and 1200 pixels, it checks that only the focus on a retired row
moves to the saved search and that Enter cannot target its replacement.
Run it alone with `python -m tools.qa.saved_list_focus --frontend frontend/dist --out <new-evidence>`.

The full profile also verifies backup file ordering. It delays a primary
file read, tests switching the selected backup, and delivers a real completed
preview after the dialog was closed and reopened. It checks exactly one
confirmed import of the final selection and no earlier writes.
Run it alone with `python -m tools.qa.import_file_order --frontend frontend/dist --out <new-evidence>`.

The full profile rejects a local V3 checkpoint and unknown explicit formats
even with a matching legacy companion snapshot. It checks that portable V1
and V2 still preview, and that unversioned exports reject conflicting IDs,
saved turns and content on both preview and commit. It checks the warning for
old metadata-only companions and restores a matching inert classroom record
through the API and each browser.
Run it alone with `python -m tools.qa.legacy_import_pairing --frontend frontend/dist --out <new-evidence>`.

Use `python -m tools.qa.documentary_advance_wait --frontend frontend/dist --out <new-evidence>`
to check a lost public-document advance response while the original request
is still active. It checks stopping the wait with keyboard focus, switching
to another archive, reloading before the write, and recovering the committed
entry read-only after release. On cold reopen it also holds the status read
past its deadline, checks the idle archive by a guarded snapshot, and tests
that a real writer conflict keeps advance disabled without locking archive
selection. It submits exactly one advance. Use `--disconnected-baseline`
only against a build expected to reproduce the old locked idle reader.

Pass `--cancel-mode verify` to the same runner to exercise request ownership.
One window's pending submit must not cancel a different request for the same
public document. Once its own request is identified, losing the status read
must not disable the matched cancellation. The only durable change on cancel
is the cancellation audit. An explicit retry advances exactly once.

On a private installed AppImage, run
`python -m tools.qa.desktop_documentary_launch_reopen --appimage-launcher <isolated-launch.sh> --cold-progress-archive <isolated-documentary-checkpoint.json> --out <new-evidence>`.
The probe copies a saved public document, forces the old desktop process to
exit, and verifies that its packaged backend relaunches. It then injects a
503 on status reads at renderer reload, checks the read-only recovery and
archive switching, and requires zero UI writes. Use `--baseline` with the
previous package only. The cold progress probe never starts the model runtime.

The import modal check delays the receipt-read bridge in each browser. It
checks modal exclusivity, cancellation and Escape, the settings draft and
focus, and receipt access on reopening without any request that writes data.

`python -m tools.qa.saved_archive_search_status --frontend frontend/dist --out <new-evidence>`
checks an unreadable file at startup and again with a different archive
becoming unreadable while the app is open. The search recognizes matching
archive numbers without inventing titles, does not confuse unknown titles
with absence, and restores the correct entry after repair and refresh.
Run it alone with `python -m tools.qa.import_modal_open --frontend frontend/dist --out <new-evidence>`.

Run the companion saved-session fault injection after building the frontend.
The test corrupts only the read response, not either private checkpoint.

```bash
python -m tools.qa.archive_open_snapshot --frontend frontend/dist --out .cache/qa/archive-open-snapshot
python -m tools.qa.archive_open_snapshot --commits --frontend frontend/dist --out .cache/qa/archive-open-commits
python -m tools.qa.archive_open_snapshot --advance --frontend frontend/dist --out .cache/qa/archive-advance-snapshot
python -m tools.qa.archive_open_snapshot --delayed --frontend frontend/dist --out .cache/qa/archive-delayed-advance
python -m tools.qa.archive_open_snapshot --preview --frontend frontend/dist --out .cache/qa/archive-preview-snapshot
python -m tools.qa.archive_open_snapshot --preview-position --frontend frontend/dist --out .cache/qa/archive-preview-position
python -m tools.qa.archive_open_snapshot --annotations --frontend frontend/dist --out .cache/qa/archive-annotation-snapshot
python -m tools.qa.archive_open_snapshot --annotation-reconnect --frontend frontend/dist --out .cache/qa/archive-annotation-reconnect
```

The preview-position case opens a second window to advance the same archive.
It checks that an incomplete snapshot cannot close the first window's preview,
that a clean retry reads the peer's saved position without writing, and that an
unchanged cursor still avoids a full download. Pass `--browser-module` when
using an existing Playwright installation with different browser builds.

To verify a large expanded export in the actual Linux save dialog, pass a
private completed 67-entry checkpoint. The probe stops a real response after
2 MiB, checks cancellation and disconnection, then manually retries and saves
the full expanded file. It leaves the original checkpoint unchanged.

```bash
python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-expanded --verify-native-expanded --native-export-source /path/to/private-completed-checkpoint.json
```

Use `--export-copy-crash-mode verify` with the same private completed
checkpoint to stop the owned Linux desktop after 1 MiB reaches the selected
filesystem, before replacing the old backup. Reopen must remove only the
identified temporary copy. The old backup, checkpoint and unrelated file
stay untouched, and a manual retry must match the server's export digest.
Use `baseline` only with the former code. Run `node tools/qa/test_archive_target_stage.cjs`
to exercise identity checks, symlink refusal and the removable-volume fallback.

Use `--export-sync-mode verify` with the same completed checkpoint to inject a
delayed file writeback error on a private Linux source desktop. The probe
checks that a failed overwrite preserves the existing backup, that a failed
first save does not create a target, and that directory-sync failure after
publication warns without discarding the complete file. A manual save to a
new path must match the export digest. `--export-sync-mode baseline` checks
the older path that published after copying without testing writeback. These
probes do not simulate media removal or loss of system power.

To check that the exact compact file written by the desktop is portable,
save the standard JSON output of `--verify-export-dialog-crash` in the
parent directory of its private profile. On the same build, run the
following browser check. It verifies the original export digest, cancels a
preview, imports once, starts a new browser and backend, and rejects a
duplicate import without changing the completed checkpoint.

```bash
python -m tools.qa.native_backup_roundtrip --frontend frontend/dist \
  --native-proof .cache/qa/native-backups/dialog-exit.log --out .cache/qa/native-backups/roundtrip
```

With the same completed checkpoint, `--export-no-link-mode verify` injects
`EPERM` on the native hard-link operation. It requires a complete backup
without copying into the final name. A second attempt creates a competing
file at the exact publication boundary and requires the native conflict
message and unchanged competing data. `baseline` captures an old build that
leaves its 1 MiB partial copy under the final name on forced exit. Run
`python -m unittest verify_archive_publish_linux` for the Linux helper checks.

```bash
.venv/bin/python verify_all.py --with-worker --with-container
conda run -n wargame python verify_release_boundaries.py
node tools/qa/electron_boundary.cjs
node tools/qa/build_proxy.cjs
```

The legacy environment skips desktop checks when the SDK is absent. Run the
desktop suites in the environment containing `requirements-dsh.txt`; inspect
`unittest_skipped` in the result JSON instead of treating task exit codes as
complete coverage.

For archived gzip V3/V4 records, compare a settled parent with its child at turn
zero using `python -m tools.qa.legacy_checkpoint_audit parent.json --handoff-to child.json`.
The read-only JSON report cross-checks lineage, time, identity and the stored
personnel, equipment, logistics and depot records without loading either file
into the application. Exit codes are `0` for matching records within scope,
`1` for ledger differences, unverified records or an unmet strict phase check,
and `2` for invalid input or mismatched checkpoints. Add
`--require-different-archive-phase` to require different phases from the same
embedded archive definition. Identical but missing account data does not count
as a match.
The test does not verify historical deployment, task execution, or save compatibility.

The build proxy regression covers HTTP/HTTPS downloads, NO_PROXY, checksum
rejection and untrusted TLS certificates using local servers. It validates the
scoped `@electron/get@3.1.0` → `global-agent@4.1.3` override, which removes the
vulnerable `roarr` → `sprintf-js` build dependency chain. Keep full `npm audit`
enabled; remove the override when the upstream downloader no longer needs it.

For a source-only stage audit, run the following from the repository root.
Window mode reads each window's pinned archive and reports its declared
neighbors. Catalog mode checks the latest sealed edition of each archive. Its
ordinary CSV keeps editorial neighbors, while the optional chronology CSV lists
all explicit source links with the two fixed entry numbers, including
non-adjacent phases and appendices. For window mode, `--latest-comparison`
writes a separate JSON report that looks up the same phase pair in the latest
sealed archive. It distinguishes forward citations, citations against the
registered order, shared documents, missing phases and unavailable sources.
The original window report stays unchanged. None of these reports certify personnel,
equipment, inventory, or task-group carryover. No model or engine is started.

```bash
mkdir -p .cache/qa/window-boundaries
.packaging-venv/bin/python tools/qa/history_window_boundary_audit.py \
  --all-window-versions \
  --output .cache/qa/window-boundaries/boundaries.json \
  --csv .cache/qa/window-boundaries/boundaries.csv \
  --latest-comparison .cache/qa/window-boundaries/latest-comparison.json
.packaging-venv/bin/python tools/qa/history_window_boundary_audit.py \
  --catalog-stages --output .cache/qa/window-boundaries/catalog.json \
  --csv .cache/qa/window-boundaries/catalog.csv \
  --chronology-csv .cache/qa/window-boundaries/chronology.csv
```

Use the parent-source-only audit after adding or correcting a roster citation.
It checks each cataloged archive's newest edition against its definition digest
and sealed source pack, then exports the complete parent review and the follow-up
rows. It uses the same review records as the full queue, ordered by profile ID.
If the newest edition is missing, invalid, or unsealed, it fails without falling
back to an older edition. It does not check superseded editions, unit facts or
scenario readiness. Omit `--parent-source-only` for the full completion audit.

```bash
.packaging-venv/bin/python tools/qa/historical_completion_queue.py \
  --parent-source-only \
  --output .cache/qa/parent-sources/parent-source-review.json
```

In the full completion audit and catalogue CSV, `known_position` counts only
records typed as `unit_position`. Use `position_area_reference_count` for
regional references, which still leave a unit-position gap. The unit fact CSV
also reports the position evidence kind and its phase, when available. The
catalogue JSON's `non_null_facts.position` remains a populated-field count;
compare it with `position_kinds`, not with verified deployment.

In `unit-fact-review.csv`, `document_provenance` retains same-unit navigation
even when the cited document and event use different place labels.
`place_relation` distinguishes that context from a literal place match with
shared scoped sources. `place_evidence` lists only those matching document
citations, not every citation on the event link. These are review leads, not
attendance or position facts.

Run the structural catalogue audit to compare local templates, cumulative
selection, and explicitly registered windows without opening a session.

```bash
.packaging-venv/bin/python -m tools.qa.campaign_readiness_audit \
  --output .cache/qa/scope-review --require-template-health
```

`coverage_by_profile` and the CSV compare these entrances per profile. For each
omitted ancestor, `parent_scope_review` separates selected immediate entries,
branches represented only by a more distant descendant, and registered branches
with nothing selected. An appearance in a branch is not coverage of that branch.
`declared_direct_list_selected` means only that every entry in an explicitly
complete direct list was selected, not that attendance, strength, or historical
process has been established. Window summaries use their own bound editions.

Use `history_process_audit --event-document-csv` for sealed event and cited
document comparisons. Keep `review_status` (document matching) separate from
`position_review_status` (what to review next). The latter distinguishes
reference-only mentions from recorded participant scope, and literal locator
matches from matches elsewhere in the same source. Neither establishes a unit's
deployment.

Check archive publication with both read-only commands. The objective check
examines every stored edition, including old editions omitted by the UI when
unreadable. It validates each objective citation and the edition's replay seal.
Both checks reject sealed profile IDs that are absent from the catalogue, even
if the stray profile has no editions. The source check also rejects catalogued
profiles without an initial definition file.
An explicit historical correction can still mark the objective unavailable
without making its fixed archive unreadable. Draft objective pins can be authored
before replay sources are sealed, but `--check` requires both registries.

```bash
.packaging-venv/bin/python tools/freeze_replay_sources.py --check
.packaging-venv/bin/python tools/pin_historical_objectives.py --check
```

The objective coverage audit is separate from citation validity. A readable
edition can still omit a phase. This report distinguishes explicit absence,
unregistered phases, and unregistered phases whose exact phase record and
previously cited sources still match an older edition. The last case is a review
lead, not permission to copy a prior objective into the current edition.

```bash
mkdir -p .cache/qa/objective-coverage
.packaging-venv/bin/python tools/qa/historical_objective_coverage_audit.py \
  --output .cache/qa/objective-coverage/catalog.json
```

For an archive release candidate, add `--check-edition PROFILE/VERSION`
(repeatable). Use `--check-latest` to check the newest edition of every
archive. The command still writes the full catalogue report, then exits with
status 1 if a selected edition omits a registration while the earlier phase and
its cited records are unchanged. Older editions outside that selection do not
fail this check. Changed evidence and explicit unavailability remain visible in
the report. This check never copies targets or changes any saved scenario.

After sealing, check that the latest archive kept prior reviews whose source
material and scope are unchanged. The audit ignores frame index shifts and
unrelated appendices. It separates a missing review from changed evidence or
a removed scope, and never copies an earlier opinion automatically. The
`verify_history_review_continuity.py` suite runs the check in offline regression.
Pass the seal check too, since this audit only reads sealed editions.

```bash
mkdir -p .cache/qa/history-review-continuity
.packaging-venv/bin/python tools/qa/history_review_continuity.py --check-latest \
  --output .cache/qa/history-review-continuity/report.json
```

## Full catalogue archival acceptance

Run the browser restart gate for the latest registered edition of every
profile. Use an installed Playwright module and Chromium (`PLAYWRIGHT_MODULE`
and `CHROMIUM_PATH` can point to their local paths). The runner builds the UI
once, creates isolated batches, and opens each fixed archive using the current
launch screen. It checks entries and dates before and after a cold restart,
including the saved cursor and disabled advance control at the last entry.
The separate audit validates the final on-disk checkpoint for every browser
receipt. Use a new output directory for each run.

```bash
python -m tools.qa.history_reader_restart --all --jobs 3 --out .cache/qa/reader-catalog-release
python -m tools.qa.history_reader_catalog_audit .cache/qa/reader-catalog-release
```

This gate covers the fixed-source browser workflow, not the simulation
engines, other registered editions, or the correctness of the historical sources.

Use the parent-review projection audit to check every sealed edition, not just
each profile's latest version. It compares the browser API payload and detailed
read-only roster observations with the authored review rows, then opens each
linked document preview in its own edition to check the ID, title, URL and
locator. An older edition sharing the same source pack is checked separately.
This does not validate the historical completeness of a roster.

```bash
mkdir -p .cache/qa/parent-review-projection
.packaging-venv/bin/python -B -m tools.qa.history_parent_projection_audit \
  --output .cache/qa/parent-review-projection/all-editions.json
```

The document-date audit builds its expectations from the registered date rows
and frozen document IDs. It checks previews and read-only search separately, so
two readers silently dropping the same date does not pass. The search probes
filing days, interval endpoints, surrounding days, and sample interior dates.
Unknown dates and month-only filing labels are not promoted to exact days.
The default checks each latest archive. Add `--all-editions` for older editions.

```bash
mkdir -p .cache/qa/document-date-audit
.packaging-venv/bin/python -B -m tools.qa.history_document_date_audit \
  --output .cache/qa/document-date-audit/latest.json
```

For the sealed reader's full catalogue, use the replay API audit below. It
checks each latest pinned edition against the archived source, reads every
frame and preview, and checks the midpoint and final checkpoint. The two
document switches compare date notes and paged document metadata with the
Native read-only dispatcher. They do not invoke a model or a simulation engine.

```bash
.packaging-venv/bin/python tools/qa/history_source_replay_audit.py \
  --guard-previous --verify-document-dates --verify-documents \
  --output .cache/qa/latest-source-reader
.packaging-venv/bin/python -m tools.qa.history_reader_receipts \
  .cache/qa/latest-source-reader/results.json
```

The second command checks whether that completed run still covers the current
sealed catalogue. It cross-checks the definition and pack digests, frame and
restore coverage, document identities, and date comparisons with the independent
archive inventory. It rejects partial runs, repeated or missing archives, and
receipts for an older edition. It does not re-run the API or verify historical
accuracy, combat execution, or release readiness.

## Browser acceptance

Build `frontend/`, start `fixture_server.py` with the desktop Python environment,
then serve `frontend/dist` on loopback port 8784. The fixture API uses port 8724.
Use a separate Playwright CLI session and set the backend before loading the UI:

```javascript
async page => {
  await page.addInitScript(() => {
    window.gentactix = { backendUrl: 'http://127.0.0.1:8724' };
  });
  await page.goto('http://127.0.0.1:8784');
}
```

Run `browser_acceptance.js`, followed by `browser_faults.js`, with
`playwright-cli run-code --filename=...`. Check for `### Error` as well as the
reported JSON result: CLI process success alone does not prove browser success.
Responses are fixed fixtures; these checks do **not** establish model quality.

### Isolated Linux backend packaging

Use a clean Python 3.11 virtual environment with the dependencies from
`requirements.txt` and `requirements-desktop-build.txt`, including the SDK
and runtime wheels pinned by `requirements-dsh.txt`. Do not inherit system
site packages from a Conda environment, which can inject obsolete backports
that the freezer rejects.

```bash
qa_build=$(mktemp -d /tmp/gentactix-backend-qa.XXXXXX)
python tools/build_linux.py --backend-only --output-root "$qa_build"
```

This freezes and validates the backend under the given directory without
overwriting the normal build output. Files in a final desktop candidate must
still be checked in `resources/backend`, and reader behavior in the actual
desktop UI. `python verify_desktop_launcher.py` runs launcher regression cases,
including refusal to attach an installed client to another instance's API.

To test a full candidate without replacing the repository's release or frozen
backend, omit `--backend-only` and keep the isolated output directory. The
command builds the frontend, validates the freshly frozen reader, and passes
that exact backend to Electron Builder with publishing disabled.
The optional `python tools/build_linux.py --check-environment` checks the
pinned Python runtime packages and Node.js, and starts the same PyInstaller
interpreter in the same isolated environment used by the build. It creates
no artifacts and reports incompatible backports before freezing. The frozen
reader comparison includes the archive API, storage, and documentary receipt
and review modules in addition to the historical reader modules.
The packaging tools can also use temporary space outside `--output-root`.
If the system volume is low on space, set `TMPDIR` to a writable scratch
location with enough space for the packager's intermediate files.
For a single-format regression candidate, add `--target AppImage` (or
`--target deb`, `--target tar.gz`) to an isolated `--output-root` build.
Normal releases still produce all three formats.

```bash
qa_release=$(mktemp -d /tmp/gentactix-linux-candidate.XXXXXX)
python tools/build_linux.py --output-root "$qa_release"
python -m tools.qa.desktop_exit_lifecycle .cache/qa/linux-candidate --bundled "$qa_release/release/linux-unpacked/gentactix-dsh"
```

After building the Linux formats, compare the reader payload with the desktop
candidate that actually ran the checks. Extract the AppImage into a scratch
directory and pass its `resources` directory. The archive checks stream the
Debian and tar.gz payloads without installing them.

Use independently extracted copies outside the source tree to check the
default configuration location. Make the Debian program directory
non-writable for the real test user, and leave the portable extraction
writable and free of an existing settings file. Both checks press the
same save button in the native UI, verify the displayed storage location,
force a whole-desktop restart, then check that the configuration bytes and
archive checkpoint did not change during read-only recovery.

```bash
python -m tools.qa.desktop_exit_lifecycle .cache/qa/deb-profile \
  --bundled '/path/to/read-only/Debian copy/gentactix-dsh' --read-only-install --verify-renderer-exit
python -m tools.qa.desktop_exit_lifecycle .cache/qa/portable-profile \
  --bundled '/path/to/writable/Portable copy/gentactix-dsh' --verify-portable-default-project
```

For the saved-library warning check on a user-installed AppImage, use
`python -m tools.qa.desktop_exit_lifecycle <evidence> --appimage-launcher <private-launch.sh> --verify-library-startup-warnings`.
This starts the native app with a private profile, moves two damaged fixtures
out of the library, then verifies keyboard refresh and opening the healthy
archive without stale workspace alerts. It records the payload hashes from the
running package before closing the app normally.

For the U05 backup-format check, run
`python -m tools.qa.desktop_exit_lifecycle <evidence> --appimage-launcher <private-launch.sh> --backup-format-mode verify`.
It selects JSON files from disk through the installed window's file-input
buttons. The packaged API must reject local checkpoints and unknown versions
even with a matching companion, and reject a damaged saved position before
accepting a clean archive. Pass `--backup-format-documentary-source <private-checkpoint>`
to also verify that a backup with a blank-looking public documentary
commentary cannot be confirmed. The check exercises one
confirmed write, a normal exit, and a read-only cold reopen. Use
`--backup-format-mode baseline` only with a previous AppImage to reproduce the
misleading error and incorrectly enabled confirmation without committing it.

```bash
python tools/qa/linux_reader_payload.py /path/to/linux-unpacked/resources \
  /path/to/squashfs-root/resources /path/to/candidate.deb /path/to/candidate.tar.gz
```

Use two distinct AppImage artifacts to test reinstallation with a saved
checkpoint and encrypted model settings. The installer starts from a private
user profile, binds a temporary project with `--project-root`, then updates
the same launcher without passing the flag again. It checks the package
identity, stored settings and key, and read-only recovery before explicitly
advancing one entry. It uses a synthetic credential and starts no model.

```bash
python -m tools.qa.desktop_appimage_upgrade --old /path/to/previous.AppImage \
  --new /path/to/current.AppImage --out .cache/qa/appimage-upgrade
```

Add `--truncated-update` to try a 1 MiB prefix of the real replacement first.
The installer must reject it without changing the executable, launcher, icon,
menu or desktop shortcut. The old version must still reopen the same archive
without writing. Then the complete update must install and reopen normally.

Use `--corrupt-update` with a current AppImage and its generated
`.AppImage.sha256` sidecar to check damage with no change to file length. The
probe changes part of the private copy inside SquashFS and never runs that
copy. The installer must reject the copy using a host `unsquashfs` that
supports `-pf`, and again after attaching the digest of the intact image.
Both failures must leave all five installed files unchanged. Then the old
reader must still open, and the intact candidate must upgrade successfully.

Use `--interrupt-replacement image` or `--interrupt-replacement launcher`
to interrupt the isolated installer immediately after the selected rename.
The installed application must boot the complete new image, with the previous
project still selected at the image boundary and the requested project at the
launcher boundary. The fixed reader must reopen entry 2 without writes. A
complete installer rerun and explicit advance must reach entry 3. These are
process interruption checks, not power-loss tests.

### Cold reopen with delayed launcher requests

Use a fresh loopback backend and the built frontend preview on port 15174.
With the project Python environment active, seed an invalid checkpoint before
the backend starts. Do not reuse a personal checkpoint directory.

```bash
qa_dir=$(mktemp -d /tmp/gentactix-startup-qa.XXXXXX)
qa_python=$(command -v python)
mkdir -p "$qa_dir/sessions"
printf '%s\n' 'intentionally invalid isolated checkpoint for startup QA' > "$qa_dir/sessions/daa000000bad.json"
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$qa_dir" LANG=C.UTF-8 \
    GENTACTIX_SESSION_DIR="$qa_dir/sessions" GENTACTIX_TRACE_DIR="$qa_dir/traces" \
    GENTACTIX_ROLE_INDEX="$qa_dir/roles.json" GENTACTIX_LLM_CONFIG="$qa_dir/model.enc" \
    GENTACTIX_VAULT_KEY_FILE="$qa_dir/vault.key" GENTACTIX_NATIVE_RUNTIME=0 \
    GENTACTIX_LLM_BASE_URL=http://127.0.0.1:18998/v1 GENTACTIX_LLM_MODEL=offline-qa \
    GENTACTIX_LLM_API_KEY= GENTACTIX_DSH_HOME="$qa_dir/dsh-home" \
    GENTACTIX_DSH_WORKSPACE="$qa_dir/dsh-workspace" \
    "$qa_python" -m uvicorn backend.main:app --host 127.0.0.1 --port 18750
```

In a separate terminal from the repo root:

```bash
playwright-cli -s=gentactix-startup-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18750'
playwright-cli -s=gentactix-startup-qa --raw run-code --filename=tools/qa/startup_read_browser.js
playwright-cli -s=gentactix-startup-qa close
```

The browser holds real catalog, list and individual checkpoint responses. The
test verifies that cold reopen remains read-only, a manually chosen checkpoint
wins, a confirmed deletion survives arrival of an older list, and unreadable
and absent checkpoints have distinct outcomes. It also verifies catalog and
list retry independently. The script deletes one checkpoint it created.

### Cancel or retry opening a fixed archive from the saved list

Run an isolated API on loopback port 18776 with native runtime disabled,
and serve the built UI on port 15174.

```bash
playwright-cli -s=gentactix-manual-open open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18776'
playwright-cli -s=gentactix-manual-open --raw run-code --filename=tools/qa/archive_manual_open_browser.js
playwright-cli -s=gentactix-manual-open close
```

The probe holds a real snapshot response and checks keyboard cancellation,
late response isolation, the real 15-second timeout, and explicit retry.
It also checks a replaced archive under the same ID, a temporary 503,
and a confirmed 404, without any browser write to the API. Append
`&capture=/absolute/path/cancel.png` to capture the narrow cancel state.

### Recover an unavailable checkpoint directory without restarting the app

Use a fresh isolated API on 18801 with native runtime disabled and keep the
built preview on 15174. The first phase creates a two-entry reader and
persists its selection in the disposable browser.

```bash
playwright-cli -s=archive-storage-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18801&stage=seed'
playwright-cli -s=archive-storage-qa --raw run-code --filename=tools/qa/archive_storage_reconnect_browser.js
```

Stop only this QA backend. Move its isolated checkpoint directory aside
and put a regular test file at the original directory path. Restart the
same QA backend, then run the script in the same browser session after
navigating to `&stage=blocked`. Expect the list and direct read to return
typed 503s while the catalog remains reachable and the selection is
retained. Move the test file aside and return the checkpoint directory.
Run the script once more without navigating or restarting the backend.
It should reopen entry 2 with zero browser writes. For the equivalent
source desktop check with its managed backend, run
`python -m tools.qa.desktop_exit_lifecycle /path/to/private-evidence --verify-storage-reconnect`.

For a directory outage while the backend stays running, use a fresh isolated
API on port 18804. Do not restart the backend or reload the browser between
the three phases.

```bash
playwright-cli -s=archive-warm-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18804'
playwright-cli -s=archive-warm-qa --raw run-code --filename=tools/qa/archive_warm_storage_browser.js
```

After the script reports `detach`, move only this fixture's session directory
aside and rerun the script. After `restore`, move that directory back and
rerun. It should report `complete` at entry 2 with the same archive
registration and backend PID, without browser writes or navigation. The
existing reading remains visible during the outage, but fresh list, snapshot,
and receipt requests cannot confirm stale data. Compare the checkpoint before
and after to verify that retry did not change it.

### Isolate and recover one unreadable checkpoint while the server runs

Serve the built preview on port 15174 and use a fresh isolated API on port
18805 with native runtime disabled. Retain the same browser and API through
all three calls.

```bash
playwright-cli -s=archive-file-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18805'
playwright-cli -s=archive-file-qa --raw run-code --filename=tools/qa/archive_checkpoint_issue_browser.js
```

At `damage`, copy the checkpoint for the returned `id` to a private file
outside the QA session directory, then replace only that checkpoint's content
with an incomplete JSON document. Rerun the browser script. It opens the
previous row, verifies the per-file message, and reads the healthy archive at
entry 2. At `restore`, put back the original fixture exactly and rerun.
Expect `complete` with the original registration at entry 2, no page reloads
or browser writes, and no remaining warning for that file. Compare both
files before and after each phase to verify that opening or refreshing wrote
nothing.

### Reading when operation status is unavailable

Use the isolated API environment above, but omit the invalid checkpoint and
start `tools.qa.archive_cancel_fixture:app` on loopback port 18752. The
development fixture pauses only a fixed-source checkpoint that the test owns.

```bash
playwright-cli -s=gentactix-progress-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18752'
playwright-cli -s=gentactix-progress-qa --raw run-code --filename=tools/qa/archive_progress_recovery_browser.js
playwright-cli -s=gentactix-progress-qa close
```

The test injects both an HTTP 503 and a response that never arrives for the
progress route. It leaves archive reads and writes on the real API. It checks
that a stale reader resynchronizes instead of double-advancing, and that a
confirmed active operation continues to block advance until reconnection and
receipt recovery. No model or simulation executor is called.

### Recover an unacknowledged fixed-source advance

Start the same isolated fixture backend on loopback port 18754. Run against
the built preview on port 15174.

```bash
playwright-cli -s=gentactix-receipt-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18754'
playwright-cli -s=gentactix-receipt-qa --raw run-code --filename=tools/qa/archive_advance_receipt_browser.js
playwright-cli -s=gentactix-receipt-qa close
```

This verifies the real browser deadline with a held success receipt, an
undelivered request, and a still-active commit. It also injects failed and
mismatched reads after an untyped proxy 404 following a durable write. Tests
count browser writes and compare the stored cursor before and after recovery.

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --advance-response-binding --out /path/to/private-evidence`
to check a successful-looking reply with a stale or missing request identifier.
The probe must keep the original saved entry until a real commit, and recover
a genuine legacy response by reading the checkpoint without resending the turn.

### Leave a fixed archive while waiting for a confirmed background advance

Use `tools.qa.archive_cancel_fixture:app` on 18797 with the isolated
environment and the built preview on 15174.

```bash
playwright-cli -s=archive-receipt-detach open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18797'
playwright-cli -s=archive-receipt-detach --raw run-code --filename=tools/qa/archive_receipt_detach_browser.js
playwright-cli -s=archive-receipt-detach close
```

Use a fresh browser session with `&deadline=1` for the automatic release
case at 390 pixels. The fixture holds a real checkpoint. The test then
verifies that the reader can switch archives without advancing the
original again, that reopening the same registration still requires
read-only reconciliation, and that a proxy 404 is not treated as removal.
Expect the originally requested advance to commit once, with no
additional browser writes. To reproduce the original lock, serve the
pre-fix frontend and use `&baseline=1`.

### Fixed-source controls, date roles, and saved-list refresh

Use the fixed-reader cancellation fixture and isolated configuration from
the earlier recovery probes, with `tools.qa.archive_cancel_fixture:app` bound
to 127.0.0.1:18758 and the built preview on 127.0.0.1:15174.

```bash
for qa_case in fixed_reader_toolbar_browser archive_saved_date_browser saved_list_external_browser; do
  playwright-cli -s="gtx-$qa_case" open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18758'
  playwright-cli -s="gtx-$qa_case" --raw run-code --filename="tools/qa/$qa_case.js"
  playwright-cli -s="gtx-$qa_case" close
done
```

Use a fresh named browser session per script when running them together, so a
simulated desktop bridge or routing fault cannot persist into another case.
The scripts compare the two advance controls, check that previewing a document
does not change the saved date or position, and use a second HTTP client to
verify that new and deleted records are visible after a list refresh.

### Archive preview cancellation and latest saved position

Start the isolated fixed-source `backend.main:app` on 127.0.0.1:18760
using the same API setup below, and serve the built preview on port 15174.

```bash
playwright-cli -s=gentactix-preview-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18760'
playwright-cli -s=gentactix-preview-qa --raw run-code --filename=tools/qa/archive_preview_lifecycle_browser.js
playwright-cli -s=gentactix-preview-qa close
```

The probe uses a second API client to update an isolated checkpoint while a
preview is open, observes cursor-only and full-snapshot returns, and intercepts
real replies for search dismissal, drawer dismissal, cancellation and timeout.
It also checks the local-only return option when the position cannot be
verified. The browser issues no writes during the lifecycle checks.

### Source-version degradation without losing service health

Use the API setup below with `qa_dir=$(mktemp -d /tmp/gtx-build-health-XXXXXXXX)`,
`GENTACTIX_NATIVE_RUNTIME=0`, and
`tools.qa.build_revision_fault_fixture:app --host 127.0.0.1 --port 18762`
instead of the normal app after `-m uvicorn`. This fixture changes only a
temporary mock source tree. It must not be used as the normal app.

```bash
python -m unittest verify_runtime_identity
playwright-cli -s=build-health-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18762'
playwright-cli -s=build-health-qa --raw run-code --filename=tools/qa/build_revision_browser.js
playwright-cli -s=build-health-qa close
```

Expect four checks and no uncaught page errors. A real health response stays
HTTP 200 while the revision is unverified, and fixed-source initialization
and recovery still work. Only the initial launch writes, not the restore.
A confirmed revision mismatch is a distinct alert. Deployment consumers
that still check `restart_required` deny both changed and unknown revisions.

### Fixed-source reader and failure recovery with the real API

Run from the repo root with the DSH Python dependencies and the frontend
dependencies already installed. In the API terminal, isolate the checkpoint
directory and model configuration. The model endpoint below is not a provider.

```bash
qa_dir=$(mktemp -d /tmp/gentactix-reading-qa.XXXXXX)
env GENTACTIX_SESSION_DIR="$qa_dir/sessions" \
    GENTACTIX_TRACE_DIR="$qa_dir/traces" GENTACTIX_ROLE_INDEX="$qa_dir/roles.json" \
    GENTACTIX_LLM_CONFIG="$qa_dir/model.enc" GENTACTIX_VAULT_KEY_FILE="$qa_dir/vault.key" \
    GENTACTIX_LLM_BASE_URL=http://127.0.0.1:18998/v1 GENTACTIX_LLM_MODEL=offline-qa \
    GENTACTIX_LLM_API_KEY= GENTACTIX_DSH_HOME="$qa_dir/dsh-home" \
    GENTACTIX_DSH_WORKSPACE="$qa_dir/dsh-workspace" \
    .packaging-venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 18700
```

In a frontend terminal, run `npm --prefix frontend run build`, then
`cd frontend && ./node_modules/.bin/vite preview --host 127.0.0.1 --port 15174 --strictPort`.
From the repo root in a third terminal, use a dedicated browser session.

```bash
playwright-cli -s=gentactix-reader-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18700'
playwright-cli -s=gentactix-reader-qa --raw run-code --filename=tools/qa/commercial_reading_browser.js
```

Expect a JSON object with 10 check groups and empty `pageErrors`. Catalog,
archival playback, and storage use the real isolated API. The scenario
assistant and connection-test errors are injected in the browser. The probe
creates and deletes only its own fixture session, then leaves its imported
copy in the temporary store. It does not launch a model or AFSIM.

### Saved model configuration and native connection

For U08 disk-space recovery, run the real back end and three browsers against
an isolated full tmpfs. The fixture checks first-time save and update of a
persisted vault, retries the original draft after freeing space, then starts a
new back end and verifies the saved config. It never contacts a model service.

```bash
unshare --user --map-root-user --mount --propagation private -- \
  python -m tools.qa.model_settings_disk_full --out .cache/qa/model-settings-disk-full
```

Supply the browser cache explicitly if it is not the default for your
Playwright installation. Use `--legacy-empty` for an empty key left by an older
first save. Add `--frozen <backend-binary>` to test a trusted local build.

Use a new isolated API on port 18701 with the native DSH runtime enabled.
Seed its encrypted configuration with the listed `qwen3.8-flash-next-iq3_s`
model and a 45-second timeout. Use a test-only vault and session directory.
The browser test does not enter or display a service key.

```bash
playwright-cli -s=llm-settings-live-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18701'
playwright-cli -s=llm-settings-live-qa --raw run-code --filename=tools/qa/model_settings_lifecycle_browser.js
```

The script rejects a contradictory replace/clear key request, verifies that
the password stays masked, saves a 70-second timeout after an injected
storage error, and performs one real connection test. Restart the API with the same isolated
vault and use the restore phase. It checks the saved value and makes one
more real DSH connection test.

```bash
playwright-cli -s=llm-settings-live-qa goto 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18701&phase=restore'
playwright-cli -s=llm-settings-live-qa --raw run-code --filename=tools/qa/model_settings_lifecycle_browser.js
```

### Fixed-source cancellation at a controlled checkpoint

Reuse the isolated environment above with a fresh temporary session directory,
set `GENTACTIX_NATIVE_RUNTIME=0`, and substitute
`tools.qa.archive_cancel_fixture:app --host 127.0.0.1 --port 18734` after
`-m uvicorn`. This test-only app holds fixed archive commits at a checkpoint.
Do not use it as the normal app.

```bash
playwright-cli -s=archive-cancel-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18734'
playwright-cli -s=archive-cancel-qa --raw run-code --filename=tools/qa/archive_cancel_browser.js
```

Expect `cancelledCursor: 0`, `retryCursor: 1`, `reloadCursor: 1`, all
boolean checks true, and empty `pageErrors`. The numbered UI entries are
one-based. The backend regression additionally holds a flushed temporary
checkpoint, then checks that cancellation leaves the previous bytes intact.

### Two clients reading the same fixed archive

Start the isolated API using the earlier storage recipe on port 18736,
with `GENTACTIX_NATIVE_RUNTIME=0`. The browser uses the real API for a
second client's checkpoint write and controls the foreground progress poll
so the write can complete between polls.

```bash
playwright-cli -s=archive-external-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18736&width=1440'
playwright-cli -s=archive-external-qa --raw run-code --filename=tools/qa/archive_external_cursor_browser.js
```

Use `width=390` to repeat in a narrow viewport. The stale next request
must report 409 without a second write. The refreshed view reaches the
fourth entry only on an explicit retry. Expect empty `pageErrors`.

### Fixed archive creation and deletion under storage faults

Use a fresh directory from `mktemp -d /tmp/gtx-save-management-XXXXXXXX`
as the parent of `GENTACTIX_SESSION_DIR`. Apply the other isolated reader
settings above, set `GENTACTIX_NATIVE_RUNTIME=0`, and start
`tools.qa.archive_storage_fault_fixture:app --host 127.0.0.1 --port 18738`.
This test-only app temporarily blocks its own checkpoint directory.

```bash
playwright-cli -s=save-management-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18738'
playwright-cli -s=save-management-qa --raw run-code --filename=tools/qa/archive_storage_fault_browser.js
```

Replace the fixture by restarting the process with `backend.main:app` and the
same isolated checkpoint directory. Navigate the same browser session to the
Vue preview URL above with `&removed=<removed>&survivor=<survivor>` using the
returned IDs and run the same script. It checks that only the survivor
reopens at entry 2. The fault and cold-start phases both expect empty
`pageErrors`.

### Fixed reader advance on an out-of-space checkpoint volume

Use the API runtime environment on Linux with user and mount namespaces
available. This test creates and fills its own 8 MiB tmpfs, attempts a
keyboard advance in the browser and frees only the QA filler file. It checks
that the browser reports insufficient space, preserves the checkpoint, and
never advances automatically. Pressing Enter again after space is restored
must save exactly one entry and survive a backend restart.

```bash
unshare --user --map-root-user --mount --propagation private -- \
  python -m tools.qa.fixed_archive_disk_full --engine chromium --out .cache/qa/fixed-reader-disk-full
```

Use a new output directory for Firefox and WebKit. This test does not fill
the host filesystem or exercise the separate native save dialog.

To test the installed package, install the candidate with
`tools/install_linux.py` in an isolated user directory as above. Then use
that installation's launcher under the same Linux namespaces.

```bash
unshare --user --map-root-user --mount --propagation private -- \
  python -m tools.qa.desktop_exit_lifecycle .cache/qa/appimage-checkpoint-disk-full \
    --appimage-launcher /path/to/isolated/launch.sh --verify-checkpoint-disk-full
```

The desktop recovers the original entry while the checkpoint volume is
still full, then saves a single advance only after the QA filler is removed
and the reader explicitly retries. This mounts the checkpoint directory
only. The host and the rest of the desktop profile are unaffected.

### Switching import files and recovering a lost response

Start the isolated reader API on port 18740 with native runtime off and an
empty session directory. The browser builds two small fixed-source
fixtures, holds one preview while the selection changes, and then drops
the response from a real successful write.

```bash
playwright-cli -s=import-recovery-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18740'
playwright-cli -s=import-recovery-qa --raw run-code --filename=tools/qa/archive_import_recovery_browser.js
```

When the result reports `readyForProcessRestart`, fully stop and restart
the API with the same session directory. Do not reload the browser page.
Run the same `run-code` command in the same session. Expect
`originalReceiptReadOnly`, `createdOnce`, entry 2, no import POST after
restart and empty `pageErrors`.

### Stop waiting for an imported archive without retransmitting its file

Use the normal isolated API on 18799 with native runtime off and the
built preview on 15174.

```bash
playwright-cli -s=import-receipt-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18799'
playwright-cli -s=import-receipt-qa --raw run-code --filename=tools/qa/archive_import_receipt_check_browser.js
playwright-cli -s=import-receipt-qa close
```

Append `&width=390` in a fresh session for a narrow viewport. The script
holds an already-committed import response, checks that closing and
reopening the dialog preserves read-only reconciliation, and injects a
proxy 404. It also drops a separate POST before delivery and verifies that
explicit retry reuses the request ticket. Use `&replacement=1` to verify
that reimporting the same file under its original ID invalidates the old
receipt. For the old UI only, use
`&baseline=1` to reproduce the blocked dialog.

For a full browser reload, use an isolated API on 18806 and run
`tools/qa/fixed_import_reopen_browser.js` against the same preview. After
one preview and one confirmation, the browser reloads before the reply
arrives. Reopen the import dialog to verify that the original registration
opens at entry 2 through a read-only receipt lookup, without retaining the
file. Separate runs with `&missing=1` and `&replacement=1` verify manual
file selection when the POST did not arrive and rejection of a changed
registration. The standard run also verifies that a new tab does not
inherit the old tab's pending receipt.

For a real Linux desktop force-stop and cold reopen run
`python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-import-reopen --verify-fixed-import-reopen`.
It checks that stored metadata has no file contents, the old selection
survives until receipt verification, no write occurs after restarting, and
the receipt marker clears after the original import opens.

### Open only the archive identified by its import receipt

Use `python -m tools.qa.archive_import_request_binding --out <fresh-evidence>`
inside `unshare --user --map-root-user --mount --propagation private` for the
same-ID confirmation check. One case exhausts a private import volume, frees
space, and returns the earlier rejection while the next attempt actually
succeeds. Another case returns the genuine success for a removed registration
of the same file. Neither delayed response may clear the pending lookup or open
an unverified registration. Reload and explicitly find the correct import,
without reuploading. Add `--frozen` to test a trusted build. With a trusted
older binary, `--legacy-backend --frozen <binary>` checks recovery when the
direct response omits the request ID but the read-only envelope still binds it.

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --import-preview-binding --out /path/to/private-evidence`
to test the preview boundary before a receipt exists. The probe substitutes a
complete preview from another file, then changes the uploaded text after a
correct preview. Neither may create a checkpoint. It must be possible to
recheck the same chosen file and restore it exactly once.

Use `python -m tools.qa.fixed_import_rejection --encoding --frontend <build> --out <evidence>`
to check file decoding and saved reading positions. Both file inputs reject
invalid UTF-8 before upload. A valid JSON file with a boolean in the saved
cursor field is uploaded but rejected in preview and cannot be confirmed.
The clean backup with a UTF-8 BOM restores the original position. A new
backend resumes the reader and advances to the terminal entry.

For the installed Linux AppImage, run the desktop lifecycle probe with
`--appimage-launcher <isolated launch.sh> --verify-import-encoding`. It uses
on-disk backup files, checks rejection before upload, then holds the valid
import response after the frozen backend commits it. The desktop is killed
and restarted. The probe recovers the receipt without another upload or
checkpoint write, and checks the original Chinese title and reading position.

`python -m tools.qa.documentary_body_output --frontend <build> --out <evidence>`
checks public-document output separately. Successful-looking fixture
completions containing only formatting characters must not create a first
entry, advance an archive, or save a question or review. Each explicit retry
receives normal prose. The probe verifies the notices, retained question,
unchanged prior reading data and cold reopen in every requested browser.

Use an isolated API on port 18786 with native runtime disabled and the
built preview on 15174.

```bash
playwright-cli -s=gentactix-import-identity open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18786'
playwright-cli -s=gentactix-import-identity --raw run-code --filename=tools/qa/archive_import_open_identity_browser.js
playwright-cli -s=gentactix-import-identity close
```

The probe holds a real successful import receipt while the target is deleted
or replaced. It checks both edition changes and same-file reimports, including
a proxy that strips identity parameters and returns the wrong snapshot.
A transient error on the snapshot request must still allow a read-only retry
using the original receipt.

### Fixed archive map under slow and failed tile requests

Start the isolated reader API on port 18742 with native runtime disabled.
The probe uses its own fixed archive fixtures and intercepts the external
tile requests. No credentials or live tile responses are needed.

```bash
playwright-cli -s=archive-map-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18742&width=1440'
playwright-cli -s=archive-map-qa --raw run-code --filename=tools/qa/archive_map_base_browser.js
```

Repeat with `width=390`. Expect the offline selection to survive reload
with no new tile requests, the exact saved online layer to restore,
and an unlocated archive to open at overview zoom. The attribution
must stay clear of the offline control in both widths.

On the same isolated API, use `tools/qa/archive_fullscreen_browser.js` to
enter fullscreen with Enter and leave with Space. The offline switch and
source limitation notice must be inside the fullscreen element. The
probe also checks a rejected request, a request that never settles,
persistence of the offline choice, and zero archive writes. Add
`&archive=<id>` to read an existing fixed checkpoint in the isolated
store, or omit it to let the test create one. The desktop equivalent is
`python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-archive-fullscreen --verify-archive-fullscreen`.

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --map-base-keyboard --out /path/to/private-evidence`
for keyboard-only switching between simulated online tiles and the offline
outline. The probe checks the same control can immediately restore the online
map and that focus returns to the map when the notice is removed. It also
checks the loading notice while real browser requests are held, switches
offline before those responses arrive, and tests a wide read-only preview
and a narrow saved view without changing the checkpoint.

The full fixed-reader acceptance matrix also runs `--map-base-fallback fixed`.
It simulates a completely failed provider, a provider that never responds,
and one that only delivers part of its tiles. The probe checks that only the
first two switch to the offline outline, with no archived-position change
or lasting preference change. It hit-tests the retry button with a wide
preview open and verifies that the covered native layer picker is skipped
and becomes available again when the drawer closes. It switches the terrain
provider with the documented workbench toolbar and verifies the actual
tile request. Reopening the archive preview must retain the same position.
Late tiles cannot override the fallback. No real tile provider is contacted.

Use the viewport-specific probe after building the frontend. It uses
Chromium, Firefox, and WebKit by default and checks the real map element
and the saved archive against an isolated loopback backend.

```bash
python -m tools.qa.map_viewport_fallback --out /path/to/private-evidence/viewport-fallback
python -m tools.qa.map_viewport_fallback --offscreen-errors --out /path/to/private-evidence/viewport-notice
```

The first case pans until successfully loaded tiles are outside the viewport,
rejects the new requests, and verifies temporary offline mode, no tile
retries while offline, and an explicit keyboard recovery. The second case
keeps online mode when only part of the visible area fails, then pans back
and checks that cached failures outside the view do not keep the notice open.
Both cases verify zero writes and an unchanged checkpoint across a backend
restart. External tile traffic is intercepted. Use `--frozen` with a locally
built backend to repeat against the frozen executable. Use `--baseline`
with `--frontend` pointing to an old build to reproduce the original failures.

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --narrow-map-focus fixed --out /path/to/private-evidence`
to verify the keyboard order when narrow fixed-reader drawers cover the map.
The browser tabs from the preview into the next available controls, resizes
with focus in the map and in a drawer, and checks Escape and the deliberate
return to map controls. This case is also in the full acceptance matrix.

To exercise the actual packaged Linux window, pass
`--verify-narrow-archive-focus` to `tools.qa.desktop_exit_lifecycle` with an
isolated `--appimage-launcher` or `--bundled` path. This probe requires Xvfb,
`xwininfo`, `xprop`, and libX11. It checks ownership of the application
window, resizes the same native window from 1440 to 960 and back to 1440,
and verifies the renderer width, keyboard focus, and read-only state.
It does not simulate a mobile display. [X.Org window geometry reference](https://xorg.freedesktop.org/archive/X11R7.5/doc/man/man3/XMoveWindow.3.html)

To verify the keyboard handoff in user guide U01, U06, and U07 on an isolated
AppImage installation, run each width with a new evidence directory.

```bash
python -m tools.qa.desktop_exit_lifecycle .cache/qa/open-focus-native-960 \
  --appimage-launcher /path/to/isolated/launch.sh --verify-archive-open-focus 960
python -m tools.qa.desktop_exit_lifecycle .cache/qa/open-focus-native-1440 \
  --appimage-launcher /path/to/isolated/launch.sh --verify-archive-open-focus 1440
```

This checks the owned Electron window at its measured native width. It
opens a private fixed archive, checks first-open, saved-open and return focus,
reads the summary's accessibility role and name, presses Tab to advance and
checks that opening a dialog during the read preserves the dialog focus.
The cold launch must keep entry 2 without another write to the checkpoint.
For the known older package without the fix, add
`--archive-open-focus-baseline`, which instead expects focus on the body.
This is a renderer accessibility check, not a test of OS screen-reader speech.

The browser `archive-open-focus` case also checks the launcher before the
first archive exists. Run `python -m tools.qa.archive_open_focus --frontend frontend/dist --out <new-evidence>`.
At 390 pixels the keyboard skips the covered launch map, can enter its
controls after a deliberate collapse, and returns to the title when the
manager is reopened. At 1440 pixels the map stays reachable. When resizing
from wide to narrow while it holds focus, focus returns to the visible title.
The test then uses page-level keyboard events to find the archive, choose a
different readable edition, go back, return to configuration, and submit
that exact edition. The browser injects the Chinese search text into the
focused field. It does not exercise a system IME or ask the model to run.

The `launch-map-notices` case checks the launch map before an archive is
selected. Run `python -m tools.qa.launch_map_notices --frontend frontend/dist --out <new-evidence>`.
It intercepts tile requests with failed and successful responses and records
the legend, status, attribution, and scenario-window layout at 390, 1024 and
1440 pixels. In tighter windows it checks that the status is hidden while the
scenario window covers it, then fully available after the window is collapsed.
On the wide view it also resizes while the action owns focus and checks that
focus moves to the scenario title. Offline selection and online recovery use
the same button. Recovery must leave focus on the map with no archive writes.

To replay a click interrupted by catalog loading, run
`python -m tools.qa.saved_tab_startup --frontend frontend/dist --out <new-evidence>`.
The test holds the real catalog response, presses down on the Saved Archives
tab, releases the response and then releases the pointer at the same screen
position. It verifies one trusted click with no tab movement, then actually
opens the seeded fixed archive. A retry or click delivered to the enclosing
window does not count. The saved checkpoint must stay unchanged.

On Linux, run `python -m tools.qa.desktop_exit_lifecycle <new-evidence> --verify-launcher-shortcuts`
for the native menu regression. It sends only Ctrl+, and Ctrl+N through
XTest to the app's window on its private Xvfb display. It verifies that
repeating Ctrl+, in settings leaves the focused input enabled and does
not issue another configuration read. Ctrl+, must also leave the import
dialog focused without opening a second dialog. Ctrl+N must not bypass
an open settings dialog. After the dialog closes, a collapsed launcher
reopens with focus on its title and preserves an unsubmitted edition.
The original archive must survive returning to the manager and a cold
desktop reopen. The test does not send keyboard input to the user's
desktop or invoke a model.

Run `python -m tools.qa.model_save_receipt --frontend frontend/dist --out <new-evidence>`
to verify a lost model-configuration save acknowledgement on a real local
backend. It covers an actual encrypted update followed by a dropped or
malformed response, a save that never reaches the backend, and a committed
response held beyond the UI timeout. A failed read must keep the draft and
block another save until readback works. Readback must not submit another
write or claim to verify a replacement key from a masked response. The
test restarts the isolated backend, checks the encrypted file, and does not
use a model account.

Run `python -m tools.qa.archive_open_snapshot --storage-launch --frontend frontend/dist --out <new-evidence>`
to lose the original first-entry response after the isolated backend saves
it, while the browser rejects the request ticket in tab storage. Reload the
same page and check the original archive without posting again. The test
covers fixed history and a documentary fixture, preserves the existing
page fragment, removes the opaque recovery pointer after use, and checks
that existing archives remain accessible if neither recovery path works.

Use `--storage-import` on the same runner to check the import dialog. Both
a fixed backup and the public-document fixture must recover through a GET
after the actual import response is dropped, without re-selecting the file
or repeating the import POST. The import pointer is removed independently
of a pre-existing launch pointer. If recovery cannot be recorded at all,
the validated file remains selected and no import commit is sent.

Use `--storage-delete` to lose two actual guarded delete acknowledgements
while tab storage rejects the recovery record. Reopening the same page
must offer both read-only checks, keep a replacement archive with the same
ID, retain the other unresolved receipt across another refresh, and never
repeat either DELETE. If neither store can record recovery, the guarded
deletion is not sent and the existing archive remains intact.
To verify the native desktop independently, run the Linux
`desktop_exit_lifecycle` probe with `--verify-fixed-delete-reopen` and
`GENTACTIX_QA_DENY_DELETE_BROWSER_STORE=1` in its environment. That run
must cold-reopen using the desktop marker even though the renderer could
not record either browser marker.

Use `--storage-annotations` on the archive snapshot runner to check two
independent public-document results while tab storage is denied. Retrying
the same question and review after refresh must not submit either generation
again. The browser backup contains digests and request IDs only. If browser
recovery is unavailable, preserve the draft without dispatching new work.
The isolated source desktop can verify native-only recovery via
`GENTACTIX_QA_DENY_ANNOTATION_BROWSER_STORE=1` on the annotation reopen
probe (`--annotations --evidence-navigation`). This probe uses a fixture
and does not contact a real model.

### Startup with a failed model configuration and unavailable optional runtime

Start a new isolated API on port 18744 with the native runtime off, the
optional component root pointed at a nonexistent directory inside the
scratch workspace, and a test-only `GENTACTIX_LLM_CONFIG` file containing
unreadable fixture text. Never use the real model vault for this probe.

```bash
playwright-cli -s=runtime-status-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18744&width=1440'
playwright-cli -s=runtime-status-qa --raw run-code --filename=tools/qa/startup_runtime_status_browser.js
```

Repeat with `width=390`. The real local API covers the broken config,
missing files and fixed archive. Other health responses are simulated
in Chromium. The only creation request must be for the source-only
reader. This is not an execution check for either runtime.

### Force-stopping an independent browser

Build the frontend and run the probe with an installed Chrome or Chromium
binary and Playwright CLI. The test starts a fresh static preview, an isolated
backend and a disposable browser profile. It kills the browser process tree
only, keeps the backend serving, and reopens the same profile.

```bash
npm --prefix frontend run build
python -m tools.qa.browser_exit_lifecycle .cache/qa/browser-exit
```

Use `--chrome /path/to/chromium` to choose a different Chromium build. Expect
the same backend PID, unchanged archive bytes during recovery, automatic
restoration to the second entry with no write, and exactly one explicitly
requested advance to the third entry. Model and simulator execution are
not part of this test.

### Reimporting a fixed-source archive under its existing ID

Start a normal isolated API with an empty session directory and native runtime
disabled on port 18770. Serve the frontend preview on port 15174.

```bash
playwright-cli -s=archive-replaced open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18770'
playwright-cli -s=archive-replaced --raw run-code --filename=tools/qa/archive_replaced_other_window_browser.js
playwright-cli -s=archive-replaced close
```

The probe temporarily holds the old window's status view to verify a stale
confirmation is rejected before the server writes. It also verifies a
same-edition reimport is detected by polling and that explicit reopening
allows exactly one successful advance.

### Cold restore after replacing a fixed archive under the same ID

Use the normal isolated API on loopback port 18778 with native runtime
disabled and the built preview on 15174.

```bash
playwright-cli -s=gentactix-cold-identity open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18778'
playwright-cli -s=gentactix-cold-identity --raw run-code --filename=tools/qa/archive_cold_identity_browser.js
playwright-cli -s=gentactix-cold-identity close
```

The probe covers both a changed edition and a new local registration of
the same file. It also delivers a delayed deletion response after another
window records its choice of the new registration. Add `&fallback=1`
in a fresh browser session to check the same cases when IndexedDB is unavailable.

To verify the source desktop using a real shutdown and relaunch, run
`python -m tools.qa.desktop_exit_lifecycle /path/to/private-evidence --verify-replacement`
with the project Python environment active and the built frontend in place.

For a damaged browser selection, use the cross-browser reader with a private
backend and frontend preview spawned by the runner.

```bash
python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --resume-mirror --out /path/to/private-evidence
```

The scenario corrupts the scoped browser mirror, first with IndexedDB
available and then with it blocked. It checks that the old ID-only key does
not open a fresh registration of the same file. The recovery notice must
let a keyboard user open and focus the saved list, then disappear after
an explicit manual open. A genuinely legacy-only record still migrates.
The replacement checkpoint must stay unchanged across browser and backend restart.

For keyboard recovery after saved-list refresh fails or times out, run:

```bash
python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --saved-list-retry --out /path/to/private-evidence
```

The probe injects a 503 and an unanswered list request. Enter must keep
working on the same control after both failures, without starting a competing
request while it is busy. The next refresh uses the real backend. A superseded
response must not clear the recovered list or change the checkpoint.

To check a partial list that keeps returning successfully without advancing:

```bash
python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --saved-list-stall --out /path/to/private-evidence
```

The test feeds the real rows back with a shrinking pending count, then holds
the count steady. Each decrease must extend the idle window. Once it expires,
polling stops, verified rows remain usable and a keyboard retry loads the
complete response from the real backend.

### Pin preview, citation index and saved position reads to an open archive

Use an isolated API on port 18788 with native runtime disabled and the
built preview on port 15174.

```bash
playwright-cli -s=gentactix-citation-identity open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18788'
playwright-cli -s=gentactix-citation-identity --raw run-code --filename=tools/qa/archive_citation_identity_browser.js
playwright-cli -s=gentactix-citation-identity close
```

The probe replaces an open archive with the identical file under the same
ID, verifies that the stale preview is rejected, and checks the renderer
when a proxy drops the registration parameter from index and position
reads. A held roster citation response must time out while leaving the
original content usable and allowing a new read.

To test a successful preview response that actually belongs to a second
registration of the same sealed edition, run
`python -m tools.qa.archive_open_snapshot --preview-identity --frontend frontend/dist --out /path/to/private-evidence`.
Both the fixed reader and a public-document reader must keep their previous
preview, citations and saved position, even when the guarded position check
fails temporarily. A genuinely replaced registration is tested separately
against the real position endpoint. The probe uses isolated checkpoints,
offline commentary, and verifies cold positions and zero browser writes.

Use `--return-identity` on the same command to exercise the return action.
It injects one position reply for another registration and another fault on
the full-snapshot fallback. The preview, citations and review return control
must remain available. It also verifies that a legitimate replacement still
closes the old reader after a guarded read, and checks the newly opened
registration and the original checkpoints after a backend restart.

Use `--restore-identity` to exercise automatic reopening. It checks that
two wrong replies leave the original choice recoverable, a second guarded
read can recover a reply that omitted identity, and a late guarded reply
cannot undo a manual choice. It also tests a real same-ID replacement.

Use `--advance-readback` to exercise both ordinary and documentary reading.
It commits one page advance, then tests a lost reply followed by a
wrong-registration snapshot and a successful reply missing the frozen
history index. Each path must leave the prior view usable, keep keyboard
retry available, and accept only the real saved snapshot. It also tests a
real replacement while the result is unconfirmed. To verify the same
candidate build on all 67 entries, run `full_fixed_reader_browser` with
`--complete-reader --frontend <candidate-build>`.

### Keep saved reading selections separate between loopback backends

Use two normal APIs on ports 18780 and 18782, each with a different empty
checkpoint directory and native runtime disabled. Serve both through the same
frontend origin on port 15174.

```bash
playwright-cli -s=gentactix-resume-scope open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18780'
playwright-cli -s=gentactix-resume-scope --raw run-code --filename=tools/qa/archive_resume_backends_browser.js
playwright-cli -s=gentactix-resume-scope close
```

The probe registers a common archive ID under different editions, then
checks that the first visit to the second backend makes no automatic read
of that ID. Each backend restores its own selection, and removing one
selection has no effect on the other. Run in a fresh browser session with
`&case=fallback` to disable IndexedDB, or with `&case=legacy` to check
migration of an unscoped old record.

### Resume the latest selection when browser persistence recovers

Use an isolated normal API on port 18784 with native runtime disabled
and the built frontend on port 15174.

```bash
playwright-cli -s=gentactix-resume-storage open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18784'
playwright-cli -s=gentactix-resume-storage --raw run-code --filename=tools/qa/archive_resume_storage_recovery_browser.js
playwright-cli -s=gentactix-resume-storage close
```

This probe blocks IndexedDB writes while selecting and clearing an archive,
then reloads with IndexedDB available. It verifies that an earlier choice
cannot return and that the up-to-date choice is persisted. It also blocks
the fallback mirror while IndexedDB is available to verify recovery in
the opposite direction.

### Removing a fixed-source archive open in another window

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --progress-session-binding --out /path/to/private-evidence`
to distinguish a foreign progress reply from a genuine replacement. It
substitutes a real status from another fixed archive, tests the legacy reply
without a session ID, then actually re-registers the current fixed fixture
and checks that the reader requires an explicit reopen.

The deletion check also receives the wrong registration with the correct
archive number and must leave the original target unresolved and visible.
Use `python -m tools.qa.archive_open_snapshot --progress-registration --frontend frontend/dist --out /path/to/private-evidence`
for the same-number status fault in fixed and public-document workspaces.
It verifies that an unavailable guarded check preserves the preview and
that a real replacement still requires an explicit reopen.

Start a normal isolated API with an empty session directory and native runtime
disabled on port 18768. Serve the frontend preview on port 15174.

```bash
playwright-cli -s=archive-gone open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18768'
playwright-cli -s=archive-gone --raw run-code --filename=tools/qa/archive_deleted_other_window_browser.js
playwright-cli -s=archive-gone close
```

Append `&narrow=1` to the opening URL to exercise 390-pixel views. Expect
an unclassified 404 to leave the archive open, confirmed absence to retire
the workspace and stop polling, and the newer selection in the other window
to survive. The last part verifies that a stale browser mirror does not
reopen a definitively removed archive.

### Deleting an idle fixed-source archive during a held advance

Use an empty temporary session directory, native runtime disabled, and
`tools.qa.archive_cancel_fixture:app` on 18734. Serve Vue preview on 15174.

```bash
playwright-cli -s=archive-delete-parallel open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18734'
playwright-cli -s=archive-delete-parallel --raw run-code --filename=tools/qa/archive_delete_concurrent_browser.js
playwright-cli -s=archive-delete-parallel close
```

Expect a 409 for deletion of the archive that is advancing, a 200 for
deletion of the idle archive, and exactly one saved archive at entry two.
After stopping the fixture, restart the normal API with that directory to
verify only the survivor is restored.

### Confirming two fixed-source imports in parallel

Start a fresh API with the isolated storage recipe and native runtime disabled
on port 18766. Serve the frontend preview on port 15174.

```bash
playwright-cli -s=archive-import-parallel open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18766'
playwright-cli -s=archive-import-parallel --raw run-code --filename=tools/qa/archive_concurrent_import_browser.js
playwright-cli -s=archive-import-parallel close
```

Expect both confirmations to return HTTP 200, each tab to open its own
archived entry, and an attempt to preview an already committed archive to
disable confirmation. The probe leaves its two archives in the temporary
store so a restart can verify the committed reader positions.

### Closing or force-stopping the desktop application itself

With the frontend built, run the dedicated Linux lifecycle check in the
Python environment with the locked DSH dependencies. It starts a private
Xvfb server and does not use your normal app profile or execute a model.

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
python -m unittest verify_desktop_lifetime verify_desktop_launcher verify_deployment
python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-exit-source
python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-exit-bundle --bundled /path/to/linux-unpacked/gentactix-dsh
```

The last command is for an already-built Linux directory with its bundled
backend. The probe checks which executable owns the listening port. Both runs
must show desktop exit codes -9 and 0, a new managed backend on each reopening,
the identical archived position without reposting an operation, and exactly
one explicit reading advance afterward. Neither run is a machine-reboot
test, nor an installer exercise.

Add `--verify-renderer-exit` to also inject a crash into just the isolated
reader window. The Electron and managed API processes must stay alive, the
window must reopen the same archive at entry 2 without any write request, and
the resume marker and checkpoint must remain unchanged. The launcher unit
fixture separately checks that repeated crashes stop automatic reloading and
offer a retry or quit.

Add `--verify-import-receipt` to hold a real import reply in the desktop
renderer, then recover it by reading the original receipt. Expect one
preview and one confirmation, no repeat upload, and no POST when the
same imported archive opens after restarting the application. The
runner checks the registration and file bytes across the restart.

To test an AppImage actually launched through its menu wrapper, first run
`tools/install_linux.py` with a dedicated temporary `HOME`,
`XDG_CONFIG_HOME`, and `XDG_DATA_HOME`. Validate the generated desktop file,
then invoke this probe with
`--appimage-launcher "$XDG_DATA_HOME/GenTactix-DSH/launch.sh"`. The wrapper
can report a different exit code from the Electron process underneath it.
The probe signals the verified Electron owner rather than the wrapper,
checks that its backend releases the port, and refuses to pass if the
desktop ran with the sandbox disabled. It also starts a second launcher
and verifies that the already open window and its bundled resources survive.

To check import receipts from an earlier build against the installed
candidate, add `--verify-import-order --legacy-import-order-marker`. The
probe removes ordering metadata from an authentic receipt in its isolated
test profile before a cold start. It then restores a stale native copy and
reloads the renderer with a newer tab receipt. Both lookups must recover
the correct entry without uploading a backup again. This verifies the
previous marker format against the new package. It does not install or
upgrade a production copy of the application.

Add `--verify-cold-port-conflict` to the installed AppImage lifecycle probe
to save a reader, close the app, occupy its loopback port with a private test
service, and open the same profile again. The retry control must be keyboard
accessible. The separate service must receive only health probes. After the
port is freed, the same window must restore the checkpoint without writing
until the user explicitly advances.

For the packaged documentary concurrency check, point the existing live reader
probe at the extracted AppImage executable and add `--stop-question-retry
--parallel-conflict` plus the clean public-document checkpoint. A separate HTTP
client owns the live question before the desktop submits. The desktop must show
the refusal without offering to cancel the other request, then reuse its own
request ID after an explicit retry. The usual forced-exit and read-only recovery
checks then run with the frozen backend. This probe uses the configured local
Qwen service on the designated public document only.

### Restarting the Electron-owned backend after a crash

To exercise an incomplete post-reconnect snapshot against a managed source
desktop, run the offline documentary probe. It terminates only its own backend
after the first advance commits, then checks the read-only retry and the next
explicit advance in the same Electron window.

```bash
python -m tools.qa.desktop_documentary_launch_reopen --backend-reconnect --frontend frontend/dist --out .cache/qa/desktop-reconnect-snapshot
```

Add `--reconnect-identity` to the command above to verify a real Linux
desktop backend restart when the recovery requests return the wrong
archive registration. The first reconnect must preserve the prior view,
and the explicit retry must find the actual saved entry without repeating
the advance. The probe verifies the saved selection and both checkpoints.

Run the built Electron source application in an isolated desktop profile,
with the native runtime disabled, a fresh session directory,
`GENTACTIX_PYTHON` pointing to the dedicated Python environment, and
`GENTACTIX_PORT=18746`. For browser automation, run it on an isolated display
with loopback DevTools on port 19254. Do not disable renderer sandboxing.

```bash
playwright-cli -s=desktop-recovery-qa attach --cdp http://127.0.0.1:19254
playwright-cli -s=desktop-recovery-qa --raw run-code --filename=tools/qa/desktop_recovery_browser.js
```

Stop only the reported test backend PID and wait for port 18746 to clear.
Run `python tools/qa/desktop_recovery_port_fixture.py` and repeat the
`run-code` call in the same window. The competing listener must receive
health probes only, and the window must show the port conflict. Stop that
fixture, then run the same command a third time. Expect the saved entry 2,
no automatic advance, and entry 3 only after the explicit click. Closing
the app must release the owned backend's port.

### Keep stale windows from overwriting or testing changed model settings

To reproduce launch-readiness recovery in the same window, run
`python -m tools.qa.documentary_launch_readiness --frontend frontend/dist --out <new-evidence>`.
The probe repairs a private configuration from a second backend, parks and
restores its test key, and opens fixed source material while the key is
unavailable. `--frozen <backend-executable>` uses a trusted local build for
both backends. It does not open model settings or start DSH.

For two independent Linux backends sharing a private vault, run
`python -m tools.qa.model_config_peer --out <new-evidence>`.
This exercises a stale save, a stale connection-test request, an explicitly
held writer lock, simultaneous saves, and a new process reading the result.
Add `--frontend frontend/dist --browser-cache <playwright-cache>` to follow
the Chromium settings dialogs from conflict through draft reconciliation.
No real model service or user credential is used.
With `--multiprocess`, the acceptance runner also delays one connection
test while a second backend publishes to the shared vault. It checks that
old success and failure results are rejected, the live configuration stays
unchanged by the probe, and the browser can reload and test the new settings.
Run that case alone with `python -m tools.qa.model_connection_stamp --frontend frontend/dist --out <new-evidence>`.
The related `model-conflict-focus` case checks the same conflict at 320×420,
then reads and retests by pressing Enter without manually moving focus.
It also checks that an intentional move to the dialog footer is preserved.
Run it with `python -m tools.qa.model_conflict_focus --frontend frontend/dist --out <new-evidence>`.

To check the same revision race with the real local Qwen connection, run
`python -m tools.qa.live_model_config_conflict --out <new-evidence>`.
The connection-only relay reads the existing local CC Switch profile
without modifying it. The two backends share only a temporary vault.
The relay holds a confirmed provider response during the peer save and
allows one explicit retest afterward. No sessions or scenario tasks run.
Use `--frozen <backend-executable>` to compare a trusted older and newer
local package with the same two-backend check. For the installed AppImage,
run `python -m tools.qa.desktop_exit_lifecycle <new-evidence> --appimage-launcher <private-launch.sh> --verify-model-config-peer`.
The native probe verifies that both backends run the packaged executable,
rejects an invalid port and a stale save, and reopens the repaired settings
without writing the encrypted file again.

The independent key-draft check uses a private local vault and never calls a
model. Run `python -m tools.qa.model_key_draft --frontend frontend/dist --out <new-evidence>`.
It checks manual endpoint edits, cosmetic trailing slash changes, reopening
the settings dialog and persistence after restarting the backend. It records
only whether the synthetic field was attached, never the credential itself.
Add `--layout` to use the same private configuration fixture for 320, 390 and
1440 pixel layout checks, followed by keyboard navigation and a saved-settings
round trip at the narrowest width. Screenshots show the settings form only
with synthetic data.

For the corresponding native check, use
`python -m tools.qa.desktop_exit_lifecycle <evidence> --appimage-launcher <private-launch.sh> --verify-model-key-draft`.
It checks the running window's form layout and discard behavior, then restarts
the installed AppImage and verifies the synthetic configuration without
displaying the credential or connecting to a model service. The result also
records the outer dialog and form-body scroll ranges, footer visibility, and
keyboard focus after closing. The browser layout probe additionally exercises
these behaviors at 320 by 420 pixels.

Use an isolated API on port 18794 with native runtime disabled, a private
test vault, and the built UI on 15174.

```bash
playwright-cli -s=gentactix-model-revision open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18794'
playwright-cli -s=gentactix-model-revision --raw run-code --filename=tools/qa/model_settings_conflict_browser.js
playwright-cli -s=gentactix-model-revision close
```

Two windows load the same configuration. The stale window must retain
its draft after a conflict, merge only its own changes after reloading,
and flag fields edited in both windows. The probe confirms that an
unsaved test key cannot migrate to a new endpoint and that a stale test
is rejected before contacting any provider.

### Recover model settings when a request does not respond

Use an isolated normal API on port 18792 with native runtime disabled,
an empty private vault, and the built UI on 15174. Do not use a personal
model profile.

```bash
playwright-cli -s=gentactix-settings-wait open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18792'
playwright-cli -s=gentactix-settings-wait --raw run-code --filename=tools/qa/model_settings_wait_browser.js
playwright-cli -s=gentactix-settings-wait close
```

The probe holds real configuration GET and PUT responses. A timed-out PUT
has already committed, so the expected UI reports an unconfirmed result
and preserves the draft for explicit retry. All connection responses are
injected in the browser. The probe checks timeout, manual stop, closing
the dialog, a negative HTTP 200 result, and stale response isolation
without calling any model.

Run `python -m tools.qa.model_receipt_binding --frontend frontend/dist
--out <new-evidence-directory>` for the isolated two-backend gateway and
connection receipt cases. For an already installed QA AppImage, add
`--verify-model-gateway-receipt` to `tools.qa.desktop_exit_lifecycle`
with `--appimage-launcher`. That probe lets the real packaged backend
commit one settings save, then presents a 503 to the renderer. Reading
back the saved configuration and reopening the desktop must issue no
additional writes or model requests.

### Documentary commentary and interrupted output

For the failure check, use a dedicated temporary store whose parent
starts with `gtx-doc-commentary-`, disable the native runtime and run
`tools.qa.document_commentary_fault_fixture:app` on loopback port 18749.
The fixture holds an interrupted-output result until the browser reloads.
It never calls a provider.

```bash
playwright-cli -s=doc-commentary-fault-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18749'
playwright-cli -s=doc-commentary-fault-qa --raw run-code --filename=tools/qa/document_commentary_browser.js
```

For the real documentary probe use a second, isolated API on 18748 and a
configured local Qwen profile. Prepare the saved narrative reader at
entry 2 of the fixed `1.4.0` reception archive before generating any text.
Pass its ID as `&session=<id>` and run the same browser script. The only
model request advances to the archived public broadcast at entry 3.
Restart the API against the same checkpoint with the native runtime off
and no provider credentials. Add `&cold=1` to the same URL before rerunning
the script. That phase only displays the saved commentary at 390 pixels.

For question and review receipt recovery on the actual Linux package,
extract a verified package into scratch space and use its executable with
a separate test copy of the entry-3 public broadcast checkpoint before
questions or reviews have been added. Keep its original
`<12-character-session-id>.json` filename.

```bash
python -m tools.qa.live_documentary_desktop_reopen --bundled /path/to/extracted/gentactix-dsh \
  --archive /path/to/0123456789ab.json --out .cache/qa/qwen-packaged-documentary
```

The probe opens the configured local CC Switch profile read only. The
desktop uses an isolated user directory and a loopback relay that forwards
only the designated public document test. It verifies that both launches
run the frozen backend, and rejects any model calls after the crash.
Use `--frontend frontend/dist` in place of `--bundled` for the source desktop.
Use `--appimage-launcher /path/to/isolated-install/launch.sh` in place of
`--bundled` to test the actual user-installed AppImage. The probe checks that
both launches own the backend from the private AppImage extraction directory.
To follow the user guide from an empty archive library, replace `--archive`
and its file with `--first-launch`. This separate path presses the live
connection-test button, opens entry 1 of the sealed `受降总览` version `1.4.0`
in documentary analysis, and checks the first saved commentary after a
process kill and cold reopen. It uses no seed archive and does not advance
the timeline. Add `--check-first-focus` with `--first-launch` to verify
keyboard focus and the accessibility name of the entry 1 summary before
opening the commentary drawer. Use a new output directory for each attempt.
With an isolated `受降总览` 1.4.0 checkpoint at entry 2, add
`--cancel-advance` to exercise entry 3, the public broadcast of the imperial
rescript. The relay holds a real, incomplete body. Only the renderer's
progress GET returns 503. The owned cancellation must return a cancellation
receipt and restore keyboard focus, with no reading changes except its audit.
One explicit retry saves entry 3. After killing and reopening the desktop,
the saved commentary must remain readable without another write or model call.
Add `--drop-cancel-ack` with `--cancel-advance` to drop the real accepted
cancel response in the desktop. The original advance's terminal response
must replace the provisional warning. Use the following command to check
both accepted-without-acknowledgement and undelivered cancellations across all browsers.

```bash
python -m tools.qa.documentary_advance_wait --cancel-receipt verify --frontend frontend/dist --out <new-evidence>
```

Add `--evidence-navigation` on a current build to follow both recovered
citations and return to their original buttons. The cold phase must keep the
same saved entry and send no write requests or model calls.
Add `--interrupt-question` to close the relay after sending real answer text
but before completion. The probe rejects runtime attempts to retry during
the configured fault, checks that only the failure audit was written, and
releases the fault for one explicit retry from the same desktop window.
Use `--stop-question-retry` to cancel from the desktop during observed native
backoff instead of waiting for the retry budget to expire. The browser-only
reproduction is `tools.qa.documentary_question_retry --cancel-question --retry-stop`.
Use `--stop-question-retry --lose-question-progress` to also fail the renderer's
status reads while leaving the actual cancel endpoint available. The browser
variant is `tools.qa.documentary_question_retry --cancel-question --progress-loss-cancel`.
It checks both before and after the operation ID has been confirmed.

### Independent readers and long-archive stability

Start another isolated API using the same temporary storage recipe above,
set `GENTACTIX_NATIVE_RUNTIME=0`, and bind the API on loopback port 18732.
Run `python tools/qa/reader_load_smoke.py --steps 66` from the repository
root for four independent readers, a same-reader duplicate, and one full
long archive. The tool prints per-entry timings and checks the final cursor.
It leaves its fixture checkpoints in the temporary store for restart tests.

With the static preview on port 15174, run:

```bash
playwright-cli -s=gentactix-reader-concurrency open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18732'
playwright-cli -s=gentactix-reader-concurrency --raw run-code --filename=tools/qa/parallel_archives_browser.js
```

The browser probe uses four independent 390-pixel contexts and verifies that
each progresses to the second entry of its own fixed archive.

To verify every entry through the actual UI, build the frontend and run
`python -m tools.qa.full_fixed_reader_browser --out .cache/qa/full-fixed-reader-browser`.
It uses an isolated API and one Chromium window. It checks all 66 requests
and visible positions at 390 pixels, consecutive keyboard advances, and
that a held response does not take focus away from another control. It
then restarts the API, reopens the terminal entry at 1440 pixels while
holding the status poll, and checks that it remains finished without a
write. The runner records per-entry timings and terminal screenshots,
verifies the unchanged checkpoint, and confirms a compact export after
restart. Native execution and model calls are disabled.

### Cold startup with several long fixed archives

Pass the completed private checkpoint from the browser probe to
`python -m tools.qa.fixed_reader_library_cold --source /path/to/test-checkpoint.json --out .cache/qa/fixed-library-cold --count 8`.
It creates separate registrations only in its own temporary directory and
measures readiness, opening one chosen archive, incremental list responses,
and resident memory after validation. It checks that the source of every
listed row has passed validation and that the original files are unchanged.

For the browser probe, copy that disposable session directory and start a
fresh isolated API on 18809. Open a dedicated browser session at
`about:blank` and invoke `tools/qa/fixed_library_cold_browser.js` with the
fixture object `{id: "<a later-sorted checkpoint ID>", count: 8}` as its
second argument. The probe holds a later list response, opens the most recent
archive and then a different already-validated row, and checks that finishing
the list does not change the subsequent selection.

### Normal completion and abrupt process exit

Run from the repository root with the locked backend dependencies installed.
The runner starts its own loopback process and creates an isolated checkpoint
directory. It finishes all 67 fixed-source entries, then kills only its own
process just before a separate archive can publish its next checkpoint.

```bash
python -m tools.qa.fixed_reader_process_lifecycle --out .cache/qa/fixed-reader-process-lifecycle
```

The runner checks that both checkpoints survive byte-for-byte, the completed
archive still exports, and a deliberate retry advances the interrupted
archive once. It does not start DSH or AFSIM and does not verify motion.

### Reject stale fixed-source writes across two Linux backends

```bash
python -m tools.qa.archive_cross_process --out .cache/qa/archive-cross-process
```

The test shares one temporary storage directory between two owned loopback
backends. It advances an archive with one process and submits the other
process's old cursor. It also holds a real checkpoint and verifies that a
second process cannot write the same archive while a different archive can
still advance. Both readers reconcile from the saved file. A known deletion
or same-ID replacement must not be undone or removed by the stale process.
Use `--baseline` with the pre-fix source to record the original rollback.

For the Chromium check on port 15174, start the writer backend on 18803 and
seed one initialized fixed archive at entry 1. Start the reader backend on
18802 with the same isolated checkpoint directory. Open the Vue preview
with `?backend=http://127.0.0.1:18802` and run
`tools/qa/archive_cross_process_browser.js`. Expect a read-only synchronization
to entry 3 and entry 4 only after one more explicit click.

### Discover a new fixed archive without restarting the other backend

```bash
python -m tools.qa.archive_cross_process --discover --out .cache/qa/archive-live-discovery
```

Both servers start before any fixtures exist. After the first server writes
a fixed archive, the other must be able to list it, open it and look up its
original creation or import receipt. A newly encountered editable checkpoint
must not be adopted by this live discovery. The optional `--baseline` records
the original failure on pre-fix source.

For the browser case, start two isolated backends on 18802 and 18803 sharing
a fresh empty checkpoint directory. Open the built preview on 15174 with
`?backend=http://127.0.0.1:18802` and run
`tools/qa/archive_live_discovery_browser.js`. The script creates and imports
fixtures through 18803 after the page loads, expecting successful opens
through 18802 without reloading the page or issuing a browser write.

### Prevent stale fixed readers from writing during global checkpoint or shutdown

```bash
python -m tools.qa.archive_passive_checkpoint --out .cache/qa/archive-passive-checkpoint
```

The runner starts two isolated backends using the same temporary checkpoint
directory. One process advances an archive, deletes a second, and replaces
a third with a different edition. The other still holds the original
copies. It invokes the global checkpoint or shuts down in separate runs,
then a fresh reader checks the newer position, missing archive, replacement
and exact file bytes. Use `--baseline` with the pre-fix source to record the
original regression. This is a passive-write check, not a test of competing
front-end advances through separate backend processes.

### Full-size archive migration in a browser

Use an empty isolated API on port 18732 and the built preview on 15174. The
fixture is an actual compact V2 export of a completed fixed archive with at
least 40 entries. The probe imports it into the temporary store, reloads the
workspace, and checks that a second upload cannot overwrite it.

```bash
playwright-cli -s=gentactix-long-transfer open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18732&fixture=/tmp/reader-transfer-v2.json'
playwright-cli -s=gentactix-long-transfer --raw run-code --filename=tools/qa/long_archive_transfer_browser.js
```

Append `&recover=1` to hold the successful response and exercise read-only
recovery without retransmitting the file. Use an empty isolated store for
each run.

### Cancel an export, recover a body stall, and download a long archive

Use the isolated API variables above and start `tools.qa.archive_export_fault_fixture:app`
on loopback port 18756 with native runtime disabled. This fixture can pause only
the response body of an explicitly selected fixed-source checkpoint.

```bash
playwright-cli -s=gentactix-export-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18756'
playwright-cli -s=gentactix-export-qa --raw run-code --filename=tools/qa/archive_export_recovery_browser.js
playwright-cli -s=gentactix-export-qa close
```

Add `&case=idle` to the URL to run the real 60-second body-stall check instead.
For a full-size round trip, pass a disposable fixed-source portable file in
`&fixture=/absolute/path/reader-transfer-v2.json` and run
`tools/qa/archive_export_large_browser.js`. The long probe imports that fixture,
downloads it with a mid-body pause, verifies that duplicate import is blocked,
deletes only its isolated checkpoint, and imports the downloaded file. Optional
`&capture=/absolute/path/downloaded.json` retains a copy for byte comparison.

### Slow checksum verification after receiving a complete download

Use `python -m tools.qa.archive_export_verification_phase --checkpoint <private-67-entry-checkpoint> --out <evidence>`
to hold the local checksum calculation after the browser has actually received
all bytes. It verifies that the body-idle watchdog is disarmed while checking,
but still applies to a stalled body. The original digest must match the saved
file. Cancel and archive switch during verification must not create a second
download. Use `--wall-clock --engines chromium` to wait for the real 60-second
interval. `--baseline` tests the older frontend. A trusted `--frozen` backend
can run the verification cases without the held-body fixture.

### Verify archive bytes and reject malformed exports

Use a normal isolated API on port 18790 with native runtime disabled and
the built UI on 15174.

```bash
playwright-cli -s=gentactix-export-integrity open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18790'
playwright-cli -s=gentactix-export-integrity --raw run-code --filename=tools/qa/archive_export_integrity_browser.js
playwright-cli -s=gentactix-export-integrity close
```

The probe rejects a malformed or incomplete JSON file even with a valid
looking envelope, and rejects changed bytes with an unchanged advertised
digest. It checks valid downloads with and without the digest, and a valid
download when SubtleCrypto is unavailable in the renderer.

Use `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --export-identity --out /path/to/private-evidence`
to verify response identity independently from byte integrity. The probe
returns complete checksummed files from another archive, exercises the
legacy response that has no identity header, and checks a mismatch in the
local registration and in the source edition. Only the two explicit, correct
retries may download a file, and both must preserve the checkpoint.

Run `python -m tools.qa.desktop_exit_lifecycle /path/to/private-evidence --verify-export`
with the project Python environment to test the byte-for-byte renderer
handoff in the source desktop. This check does not automate the native
save dialog.

### Export from an archive that another window replaced or deleted

Start the normal API with an empty isolated checkpoint directory and native
runtime disabled on loopback port 18772. Use the built UI on port 15174.

```bash
playwright-cli -s=gentactix-export-replaced open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18772'
playwright-cli -s=gentactix-export-replaced --raw run-code --filename=tools/qa/archive_replaced_export_browser.js
playwright-cli -s=gentactix-export-replaced close
```

The probe keeps one archive open while replacing its local registration
through the API. It checks that a stale export is rejected, a delayed
successful response is ignored, and explicitly reopening the replacement
downloads the correct unchanged file. It also checks confirmed deletion
while the original window is still open.

### Verify delete storage rejections against the current request

For U06, run `python -m tools.qa.archive_delete_rejection_binding --out <fresh-evidence>`
as an unprivileged user with the built frontend. The probe makes a private
checkpoint directory read-only, captures the actual rejection, and checks
that a legacy unbound rejection needs a read-only lookup. After a real retry
deletes the archive, it delivers the earlier rejection for the same archive
instead of the newer success response. A reload must retain enough information
to reconcile the deletion by a read without repeating it. Add `--frozen` for
a locally built backend. Use `--baseline` only with the former frontend and
backend together.

### Reject stale delete confirmations and recover from a startup proxy 404

Use the normal isolated API with native runtime disabled on port 18774
and the built preview on 15174. The fixed archives are created by the probe.

```bash
playwright-cli -s=gentactix-delete-identity open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18774'
playwright-cli -s=gentactix-delete-identity --raw run-code --filename=tools/qa/archive_delete_identity_browser.js
playwright-cli -s=gentactix-delete-identity close
```

The default case keeps a delete dialog open while its archive is replaced
under the same ID. Only a fresh confirmation after checking the updated
row can delete the replacement. Run with `&case=cold` in a fresh browser
session to check that a proxy 404 leaves the saved selection available for
manual retry, and that a confirmed deletion clears it.

### Reconcile a delete when the response does not arrive

Start the normal isolated API on 18796 with a fresh checkpoint directory and
native runtime disabled. Use the built preview on 15174.

```bash
playwright-cli -s=archive-delete-wait open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18796'
playwright-cli -s=archive-delete-wait --raw run-code --filename=tools/qa/archive_delete_wait_browser.js
playwright-cli -s=archive-delete-wait close
```

Append `&width=390` in a fresh browser session to repeat on a narrow
viewport. The fixture holds the real DELETE response after the server has
removed an archive, holds another request before it reaches the server,
injects a proxy 404, and holds the read-only check itself. It also checks
the result after a replacement is registered with the same ID. The
browser must keep the other saved selection and issue exactly the four
explicitly requested DELETEs. The read-only checks must not create any
extra writes. To reproduce the old lockup, serve the pre-fix frontend
and append `&baseline=1`. That mode only exercises the first held reply.

To verify a success reply identifies the fixed archive and this deletion
attempt, run `python -m tools.qa.full_fixed_reader_browser --engines chromium firefox webkit --delete-receipt-binding --out /path/to/private-evidence`.
The probe injects stale, wrong-registration, and legacy success replies. All
must leave the original visible and allow a read-only check. Only the final
explicit deletion may remove the test checkpoint.

The companion `--missing-session-identity` run delivers a genuine 404 for a
different archive to the startup, preview and deletion paths. The selected
archive must remain on disk and selected, and a read-only retry must recover
without sending another DELETE.

For full browser reload use the isolated API on 18807 and run
`tools/qa/fixed_delete_reopen_browser.js` against the built preview. A
pending result must remain in the saved-archive tab even after the
original row is gone. Use `&missing=1` for a DELETE that was not
delivered, or `&replacement=1` for a new registration with the same ID.
Each run should issue one attempted browser DELETE before reload and none
during reconciliation. The isolated Linux desktop equivalent is
`python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-delete-reopen --verify-fixed-delete-reopen`.
It checks the other selected archive and its bytes across the cold restart.

### Start a fixed archive when the receipt does not arrive

Run the regular isolated API with native runtime disabled on 18798 and
the built preview on 15174.

```bash
playwright-cli -s=fixed-launch-qa open 'http://127.0.0.1:15174/?backend=http://127.0.0.1:18798'
playwright-cli -s=fixed-launch-qa --raw run-code --filename=tools/qa/fixed_source_launch_browser.js
playwright-cli -s=fixed-launch-qa close
```

This holds the real HTTP receipt after the first entry was committed.
Use a fresh browser session and append `&width=390` to exercise the browser
deadline or `&retry=1` to drop the initial POST before delivery and re-use
its ticket on explicit retry. An untyped proxy 404 must not be treated as
definitive. For cold recovery, restart the same isolated API store, use
`&restore=<launch_id>` from either successful held-receipt result, and
expect entry 1 with no write. The pre-fix build can be checked with
`&baseline=1`.

To reopen the actual window with its receipt still held, run
`tools/qa/fixed_launch_reopen_browser.js` against the same isolated browser
setup. Expect one total creation request, no creation request after refresh,
and a read-only lookup of the original registration at entry 1. A new
browser tab must have no pending receipt from the first tab. For Linux
desktop force-stop and cold reopen, use
`python -m tools.qa.desktop_exit_lifecycle .cache/qa/desktop-launch-reopen --verify-fixed-launch-reopen`.
It keeps the old selection before reconciliation, checks that the new
checkpoint was not written again, and confirms that the pending marker
clears after recording the matched selection.

For `campaign_scope_browser.mjs`, set `PLAYWRIGHT_PACKAGE` and, when the
Playwright-managed browser is not installed, `PLAYWRIGHT_EXECUTABLE` to an
existing Chromium/Chrome binary. The runner waits for `/api/health` before
opening the page. If the fixture deliberately disables native AFSIM, it records
`executor_mode=narrative` and checks the same scope-admission UI through DSH;
native AFSIM execution remains covered by the separate native runners.

## Real model and packaged desktop

```bash
conda run -n wargame python tools/live_release_smoke.py --live
conda run -n wargame python tools/live_campaign_soak.py --live --turns 20 \
  --out .cache/qa/live-soak
conda run -n wargame python tools/qa/audit_campaign.py \
  --export .cache/qa/live-soak/export.json --dsh-home .cache/qa/live-soak/dsh \
  --out .cache/qa/live-soak/audit.json
conda run -n wargame python tools/qa/live_cancel.py --live \
  --session-export .cache/qa/live-release/export.json
```

These commands use the existing encrypted LLM settings and incur real API usage.
They isolate battles, traces and DSH homes. `--resume` on the first command resumes
its isolated two-turn checkpoint after a later-stage failure; retain the original
failed result separately. A pass does not certify every historical scenario.
The soak runner also supports `--resume`: it continues from the last committed
checkpoint and retains earlier attempts. It restarts the native runtime after
turn 10. The export audit checks every snapshot, including turns committed before
a failed verification; optional loss records and guard warnings remain visible.
Use `--scenario-file <UTF-8-file>` for explicit test conditions. In the summary,
`completed` means the target turn was reached; `passed` additionally requires
every recorded request to have succeeded, including attempts before a resume.
`failed_requests` is retained. Neither flag certifies model narrative quality.

For the 8-unit, 15-minute teaching scenario, `audit_outputs.py --live-dir <dir>
--out <report.json>` checks personnel/equipment accounting, ranges, display
sectors, route discrepancies, clocks and raw-output completeness. It also reports
warnings that require interpretation; zero supply is an index, not an ammunition
count. See the [50-turn audit](../../docs/50步推演与输出审计-2026-10-22.md)
for manual narrative checks and the distinction between structural and semantic
acceptance. These scenario-specific checks are not generic historical validation.

For Linux packages, use a separate Xvfb display and `GENTACTIX_PORT`,
`GENTACTIX_DESKTOP_DATA`, and CDP port. `desktop_key.py` exercises native menus.
Keep the sandbox enabled. Verify file downloads, restart persistence and owned
backend shutdown. Compare published SHA256 digests with the local artifacts.
# 补给与输出一致性回放

`python tools/qa/replay_consistency.py --export <战局导出.json> --out <新目录>` 使用当前规则只读重算全部轨迹，检查地图/内核路径一致、射击几何及正文已知错误。旧越界事件标为rejected，不自动旋转射界；原文件SHA256与失败分类写入summary.json。此工具不进行真实模型续推，也不证明保留下来的自然语言均正确。

## Visual commands and native unit Agents

`verify_commands.py` exercises the pure command domain across all 20 fixed missions;
`verify_command_backend.py` checks permissions, idempotence, atomic checkpoint failure,
crash traces, current-state versions, draft provenance and native/missing-runtime behavior.
The full `verify_all.py` isolates SDK homes and the role index as well as model settings.

`verify_command_recovery.py` adds complete-turn unavailable/retired task cleanup,
unknown-position holds, read-only import preview, disk-only collision protection
and explicit control-scope cleanup. Preview and confirm share the same validator.

For the recovery/fault browser suite, start a separate fixture and Vite on the
ports below. Use a fresh output directory for each run:

```bash
GENTACTIX_QA_PORT=18880 GENTACTIX_QA_OUT="$PWD/.cache/qa/command-recovery-runtime" \
  python tools/qa/command_fixture.py
# In frontend/: npx vite --host 127.0.0.1 --port 18884
playwright-cli -s=recovery open about:blank
playwright-cli -s=recovery run-code --filename=tools/qa/command_recovery_browser.js
```

The seven cases cover stale/late drafts, known 409 rejection, a committed response
lost in transit, scoped comparisons, confirmed permission transitions, and import
preview/cancel/invalid/duplicate/restore. A retry after a lost response must retain
the original batch even if the user refreshes command observations.
`command_desktop.js` runs against that same isolated API in an attached Electron
file renderer; it checks same-turn import refresh, a subsequent turn, and unit
receipt coverage. Native menu shortcuts are exercised with `desktop_key.py` on
an isolated Xvfb display; never use the user's normal desktop profile.

For browser acceptance, run `python tools/qa/command_fixture.py` (18870), serve
`frontend/` using Vite at 18874, then use a separate browser session:

```bash
playwright-cli -s=commands open about:blank
playwright-cli -s=commands run-code --filename=tools/qa/command_browser.js
```

The fixture cannot call a real model. It checks map targeting, Escape/focus return,
continuous tasks, unit/global draft confirmation, cancellation, version conflicts,
and wide/narrow layouts. Inspect `passed:true` and screenshots in
`.cache/qa/commands-browser/`; CLI exit code alone is insufficient.

```bash
python tools/qa/command_live.py --live
```

This explicitly calls the locally configured model through DSH. It reads the root
encrypted configuration and user Vault key without changing them. Isolated games,
DSH journals and summaries go to `.cache/qa/commands-live/`. The run exercises two
native unit identities, observation tools, restart/resume, live cancellation and
retry, explicit memory reset, four-turn deterministic replay and an ordinary open
position-command test. Earlier attempts
are retained. A synthetic teaching pass does not validate historical casualties.

Worker dependency updates also require `npm audit`, `npm run typecheck`, the
Wrangler dry-run with `--containers-rollout none`, and `node tools/qa/worker_runtime.mjs`.
The last check sends a real local HTTP request through Miniflare and is included
in `verify_all.py --with-worker`. The scoped Miniflare→Undici override should be
removed once upstream includes the patched dependency, followed by these checks.

For release packages, start the frozen backend in disposable data/runtime
directories on 18731, then run `python tools/qa/packaged_commands.py --url
http://127.0.0.1:18731 --out .cache/qa/package-checks`. Add `--live` to test DSH
parsing and one native unit with its observation tool. This runner uses HTTP and
does not import the source backend. `packaged_ui.js` expects an actual AppImage
on isolated API port 18732 and an attached CDP browser; it checks commands,
receipts, imports and settings through the bundled renderer/backend. Never point
these runners at the user's live game directory.

### Session creation and disconnects

Use a loopback Vite development server for this test. The probe reads Vue's development state and replaces the session transport and desktop connection callbacks. All writes stay inside the browser fixture. An actual 30-second timeout is included.

```bash
(cd frontend && node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 38591 --strictPort)
```

In a second terminal at the repository root, repeat with the desired browser installed. Expect five cases with `passed` set to true, a true overall result and an empty error list.

```bash
playwright-cli -s=qa-create --raw open about:blank --browser=chrome
playwright-cli -s=qa-create --raw run-code "async page => ($(cat tools/qa/session_disconnect_browser.js))(page,'http://127.0.0.1:38591')"
playwright-cli -s=qa-create --raw close
```

The [incremental defect monitor](../../docs/qa-monitor/README.md) records this separately from live desktop backend restarts.

### Panel isolation and documentary notes

Use an isolated Vite development server on loopback. The tests mount individual Vue components, without the normal navigation shell. In one terminal run `cd frontend && node node_modules/vite/bin/vite.js --port 38593 --strictPort`.

Run from the repository root with Playwright CLI, Chrome, Firefox, Linux WebKit and the backend Python environment available.

```bash
export GENTACTIX_NATIVE_RUNTIME=0
out=$(mktemp -d .cache/qa/monitor-panels-XXXXXXXX)
for browser in chrome firefox webkit; do
  mkdir -p "$out/$browser"
  playwright-cli -s="panels-$browser" --raw open about:blank --browser="$browser"
  playwright-cli -s="panels-$browser" --raw run-code "async page => ($(cat tools/qa/panel_isolation_browser.js))(page,'http://127.0.0.1:38593')" > "$out/$browser/result.json"
  playwright-cli -s="panels-$browser" --raw close
  python -c 'import json,sys; r=json.load(open(sys.argv[1])); assert r["passed"] and len(r["results"])==23 and not r["errors"]' "$out/$browser/result.json"
done
python -m unittest -v tools.qa.test_documentary_notes
python -m tools.qa.documentary_notes_browser --front http://127.0.0.1:38593 --out "$out/paired"
```

The first suite uses delayed promises to force session changes and out-of-order replies. The paired suite serves a temporary empty mount page from the actual Vite host and exercises real API calls to two backend processes using a shared temporary directory. With a stale edit the expected HTTP sequence is 200, 409, 200. The last revision and public source are checked independently after both tabs have refreshed. This fixture uses fixed commentary and does not run a model or simulator.

### Citation and desktop checks

Use Node 22, frontend dependencies, playwright-cli with Chrome, Firefox and
WebKit, and Python with Folium. The legacy check uses the local Leaflet
package and /usr/share/javascript/jquery/jquery.min.js. Start Vite in a
separate terminal with `(cd frontend && ./node_modules/.bin/vite --host 127.0.0.1 --port 38594 --strictPort)`.
Use a fresh output directory per run.

```bash
q=".cache/qa/monitor-links-$(date +%Y%m%d-%H%M%S)"
node tools/qa/desktop_link_boundary.mjs --with-os-refusal
python -m tools.qa.legacy_text_browser --out "$q/legacy"
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
    python -m tools.qa.source_link_browser --front http://127.0.0.1:38594 --out "$q/citations"
/usr/bin/python3 -m unittest -v tools.qa.test_defect_monitor
```

The link checks use a local IPv6 listener and the current page policy. Check
`crossPortLiteral` separately. A passing guidance test still permits
`unavailable` when a browser blocks the direct connection and displays the
recovery instructions. Desktop external launches are stubbed. No public
site is opened. The proxy override only affects this local test process.

### Shared library import and disconnection

Run on Linux with the API Python environment, frontend dependencies and
playwright-cli with Chrome, Firefox and WebKit. The two fixture processes
use a temporary session directory and fixed public commentary. No user
library, model keys or external provider are needed.

```bash
export GENTACTIX_NATIVE_RUNTIME=0
q=".cache/qa/monitor-peer-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$q"
python -m unittest -v tools.qa.test_archive_import_peer
python -m unittest -v verify_documentary_concurrency
npm --prefix frontend run typecheck
npm --prefix frontend run build -- --outDir "$PWD/$q/web"
python -m tools.qa.archive_peer_browser --frontend "$q/web" --out "$q/browsers"
```

The six cases cover two kinds of public reader in three browsers. Each
checks the conflict at 1280×720 and 390×844, rechecks without selecting
the file again, observes a competing restore, then confirms once the
target is free. Inspect each result.json and the desktop and narrow
screenshots. Directory disconnection is simulated by moving a temporary
directory and returning it. Never move a real archive library for this test.

### Process and log checks

Use the backend Python environment from the repository root on Linux.
The clock check requires the already installed local compatibility bundle.
It uses a private temporary Wine prefix with an empty one-second clock.
All three timeout tests use a sleeping Python child process in place of
the runtime. The long check takes just over two minutes.

```bash
export GENTACTIX_NATIVE_RUNTIME=0
q=".cache/qa/monitor-storage-$(date +%Y%m%d-%H%M%S)"
python -m tools.qa.empty_clock_logs --out "$q/clock"
python -m tools.qa.process_limits --out "$q/short"
python -m tools.qa.process_limits --long --out "$q/long"
python -m unittest -v tools.qa.test_job_logging verify_afsim_timeout verify_afsim_components verify_afsim_execution_errors verify_audit_backend_fixes.AuditBackendFixesTests.test_h17_afsim_timeout_env_propagates_and_stderr_is_captured
node tools/qa/plugin_cleanup.mjs
/usr/bin/python3 -m unittest -v tools.qa.test_defect_monitor
```

The default process limit is 120 seconds. The CLI run option takes precedence
over GENTACTIX_AFSIM_TIMEOUT_SECONDS. Values must be finite, positive and at
most 604800 seconds. A timeout returns 124. An invalid setting prevents launch.
GENTACTIX_AFSIM_EVENT_LOG=1 explicitly requests an extra events.evt file.
Normal mission logs and existing evidence are retained. The checks do not
measure a populated scenario or long-running engine load.

### IPv6 workbench recovery

Use an IPv6-capable Linux host, the backend Python environment and Playwright
CLI with Chrome, Firefox and WebKit. Build from this checkout. The new route
uses the existing API process and an explicit marker in the browser bundle.

```bash
npm --prefix frontend run typecheck
npm --prefix frontend run build
python -m unittest -v tools.qa.test_web_workbench
q=".cache/qa/monitor-workbench-$(date +%Y%m%d-%H%M%S)"
env -u HTTP_PROXY -u HTTPS_PROXY -u ALL_PROXY -u http_proxy -u https_proxy -u all_proxy \
    python -m tools.qa.ipv6_workbench_browser --frontend frontend/dist --out "$q"
```

The runner uses disposable public archives and local IPv4 and IPv6 ports.
It opens the real denial notice, checks the link and old tab, then clicks
through to event 3. The same browser profile reconnects to a fresh process
on the same port. It must accept no API origin override, send no writes on
restore, enable the event button and reach event 4 after exactly one Enter
press. Inspect both screenshots and result.json per browser. This run does
not exercise external proxies or verify cross-origin IPv6 literal access.

### Draft cancellation

Use the backend Python environment, Node 22, Playwright CLI and the three
local browser engines. Start Vite in another terminal with
`cd frontend && node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 38629 --strictPort`.
Run from the project root.

```bash
export GENTACTIX_NATIVE_RUNTIME=0
q=".cache/qa/monitor-draft-$(date +%Y%m%d-%H%M%S)"
python -m unittest -v tools.qa.test_draft_lifecycle
python -m tools.qa.draft_cancel_browser --front http://127.0.0.1:38629 --out "$q"
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

The API suite holds metadata reads in each of seven request handlers,
tests cancellation before and after an atomic file replacement and checks
the retained partial receipt using temporary JSON. The browser suite
mounts the Vue launch screen with an empty draft and a real local backend.
The metadata read stops before any model call. Inspect each result.json
and the waiting and stopped screenshots. The late-success case supplies
a synthetic preparation reply and observes the launch event only. It
does not create a real session or validate runtime cancellation.

## Campus shuttle

该专项限 Linux，使用项目安装的 DSH、AFSIM 2.9、Wine 和具备桌面依赖的 Python。全程只使用固定的民用接驳车。脚本会暂停和中断专项创建的子进程，须使用独立的空目录，禁止与其他作业共用。长暂停测试至少耗时 122 秒。第三条命令会重查前两次的终态。

```bash
set -eu
umask 077
out=$(mktemp -d "$PWD/.cache/qa/monitor-shuttle-XXXXXXXX")
export GENTACTIX_PROJECT_ROOT="$PWD" GENTACTIX_AFSIM_ROOT="$out/afsim"
export GENTACTIX_NATIVE_RUNTIME=1 GENTACTIX_DSH_PATCHES='[]'
export GENTACTIX_DSH_HOME="$out/dsh-home" GENTACTIX_DSH_WORKSPACE="$out/dsh-workspace"
export GENTACTIX_SESSION_DIR="$out/sessions" GENTACTIX_TRACE_DIR="$out/traces"
export GENTACTIX_ROLE_INDEX="$out/roles.json" GENTACTIX_LLM_CONFIG="$out/config"
export GENTACTIX_LLM_API_KEY=EMPTY GENTACTIX_LLM_BASE_URL=http://127.0.0.1:8000/v1
mkdir "$out/afsim"
ln -s "$PWD/vendor/afsim/local/afsim/runtime" "$out/afsim/runtime"
ln -s "$PWD/vendor/afsim/local/afsim/compat" "$out/afsim/compat"
python tools/afsim/launch.py --prepare
python -m tools.qa.campus_shuttle --out "$out" --long-pause
python -m tools.qa.campus_shuttle --out "$out"
python -m tools.qa.campus_readback --out "$out"
python -m unittest -v tools.qa.test_campus_shuttle
```

前三次执行的摘要分别位于 `long/result.json`、`lifecycle/result.json` 和 `readback/result.json`。需要复测真实模型时，在运行第三条专项命令前，通过进程环境提供已授权的内网 `GENTACTIX_LLM_BASE_URL`、`GENTACTIX_LLM_MODEL` 与 `GENTACTIX_LLM_API_KEY`，为 `campus_readback` 添加 `--local-model`。模型结果另存为 `readback/model.json`。不要把密钥或 DSH 会话发布到报告中。
