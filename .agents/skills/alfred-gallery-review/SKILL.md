---
name: alfred-gallery-review
description: Audit a Whisper Alfred distribution against Alfred Gallery submission guidelines and rank the remaining improvements.
disable-model-invocation: true
---

# Alfred Gallery review

## Establish the target

1. Read Alfred’s [submission guidelines](https://alfred.app/submit/), [Style Guide](https://alfred.app/submit/styleguide/), [screenshot guide](https://alfred.app/submit/screenshots/), and [dependency guidance](https://www.alfredapp.com/help/kb/dependencies/). The live guidance takes precedence over this rubric. If a page is unavailable, use the corresponding copy in `.scratch/reference-docs/` if present, or use this rubric for a provisional review. Report which guidance was available and flag requirements you could not confirm.
2. Review the requested `.alfredworkflow` file, or the repo-root `Whisper Alfred.alfredworkflow` by default. Record its path, packaged version, and SHA-256. Inspect the ZIP without importing or running it. For a candidate built from this checkout, compare its member list and payload to `scripts/package.sh` and `workflow/`, accounting for the generated plist `version` and `readme` and reset history data. A candidate that differs from source can still be reviewed; state which findings would change for the checkout if the difference is relevant. If the artifact is missing or a source review was requested, review `workflow/` and mark package-only results **Unverified**.
3. Keep the review read-only. `scripts/package.sh` rewrites the plist, history data, and archive; `test/test_workflow.sh` rebuilds the archive and uses fixed temporary paths. Use their assertions as inspection pointers. Existing test results count only for the candidate they cover.

## Hard checks

| Check | Evidence to collect |
| --- | --- |
| Distribution integrity (project check) | Test ZIP integrity and parse the packaged `info.plist`. Check that runtime files referenced by Alfred objects and scripts are present, and that shipped history starts empty. Validate the intended version against release evidence or `VERSION` for this checkout. |
| Main icon | Measure the packaged `icon.png`; both dimensions must be at least 256 px. |
| Executable delivery and updates | Read the shipped code, including inline plist commands, UI actions, and any helper invoked at runtime. Trace matches for installers, downloads, and update logic to distinguish behavior from docs, comments, and legitimate transcription or cleanup API calls. Confirm all shipped executable code is auditable, and that the workflow neither installs or downloads executable software nor updates itself. |
| macOS security | Inventory the payload by file type, including compiled helpers and libraries without executable extensions. Verify signing and notarisation evidence for each compiled binary. Check runtime paths for Gatekeeper bypasses such as quarantine removal. Mark the binary-specific requirement **N/A** only after verifying that no compiled binaries ship. |
| Dependencies | Trace external tools and servers by feature and provider. Confirm required Homebrew dependencies such as `ffmpeg` are handled through Alfred’s Gallery dependency process; a local install or a `brew install` instruction is not evidence of Gallery handling. Identify missing or optional dependencies and verify the artifact or release evidence that supports each classification. |
| Privacy and safety | Trace what the workflow records, stores, deletes, and sends to local or cloud endpoints, including defaults and optional cleanup. Check that the distribution contains no personal data or credentials, that secret defaults are empty and excluded from export, and that data handling matches the user-facing instructions. Redact secrets and personal data in the report. |
| Instruction images | Review the submission instructions (falling back to the packaged plist’s `readme` when no separate submission copy is supplied). Verify they include illustrative images and that every referenced image resolves in the intended Gallery submission context. A repository image need not be inside the ZIP if it is available to the Gallery. Mark delivery **Unverified** when only local resolution is known. |

## Soft checks

| Check | Evidence to collect |
| --- | --- |
| README style | Compare the submission instructions to the Style Guide: a short `## Usage` lead with invocation wording, `## Setup` above it only for extra manual steps, and conventions for Hotkeys, modifiers, and alternative invocations where applicable. Keep installation and API-key setup in the Gallery’s separate fields. Read the instructions in context; heading assertions alone do not establish style compliance. |
| Screenshot quality | View the actual images. Check that they illustrate the adjacent instruction, focus on the workflow, use plausible non-sensitive data, and omit unrelated UI and wallpaper. |
| Keywords | Resolve defaults for keyword variables in `info.plist`, then check keyword, script filter, and file filter triggers for clear defaults of at least three characters and a way to avoid conflicts. Treat shorter defaults as a recommendation gap unless the live guidance says otherwise. |
| User configuration | Compare shipped configuration to the supported paths. Check whether users can discover and configure providers, endpoints, credentials, triggers, and retention in Alfred, and whether the defaults and setup instructions match. |
| Forum and stability | Look for a published Alfred forum thread and evidence of usage, feedback, and stability. A draft is not a published post. Treat this as release readiness evidence and report any Gallery invitation separately as **Confirmed**, **Not received** (if known), or **Unverified**. An invitation cannot be inferred from the package or a readiness rating. |

## Rate and report

- Give each check **Pass**, **Fail**, **Unverified**, or **N/A**, with a file/member path, command result, or source URL and a short explanation. If a check has both a confirmed failure and missing evidence, report both. Use **N/A** only when the check does not apply; unavailable or untested evidence is **Unverified**.
- Lead with **Blocked** if any hard check fails. Otherwise use **Provisional** if any hard check is unverified or if the artifact or current guidance was unavailable. Use **Hard checks passed** when all applicable hard checks are verified. For soft checks, report **passes / applicable checks** and the number unverified. This is a review rating, not Alfred approval.
- Rank remaining actions: **P0** confirmed hard failures; **P1** evidence needed to clear hard checks and substantive soft gaps; **P2** polish. Within each priority, put prerequisite work first. Give each action a concrete change or evidence to obtain and a criterion for marking it done.
- Finish when every check and the invitation status are accounted for. Label anything requiring a clean Alfred installation, Gallery evidence, or another manual check. Return the report without changing the distribution or submitting it.
