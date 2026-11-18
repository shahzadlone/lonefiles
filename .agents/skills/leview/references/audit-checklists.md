# Leview audit checklists

Select the relevant sections and add them to the identical first-pass reviewer brief. These prompts
guide attention; they are not substitutes for reading the whole change.

## Access control and security

- Trace every read, write, sync, admin, and error path to its authoritative permission gate.
- Distinguish a receiver-side best-effort self-check from the authoritative access gate; acceptance
  alone does not prove that an attacker can read protected data.
- Separate caller-supplied labels/IDs from authenticated or content-bound identity.
- Check object ownership, handle registries, registration lifecycle, replay, squatting, and stale IDs.
- Check existence leaks, error/status differences, logs, secrets, and unsafe defaults.
- Verify deny tests fail on the buggy path and pass on the intended path.

## Concurrency, lifecycle, and resources

- Run race/sanitizer tools where supported; prove races are reachable from real entry points.
- Trace allocation, ownership transfer, partial construction, success, error, cancellation, and close.
- Check double-close, close-after-failure, retryability, finalization, stale handles, and ABA guards.
- Check goroutine/thread/subscription shutdown and blocked-operation cancellation.
- Evaluate expiry in both tick-count and wall-clock terms, including phase quantization.
- Check unbounded queues/maps/retries, count caps rather than age/TTL alone, and shutdown order.
- Exercise concurrent same-key operations and shutdown rather than inferring safety from serial tests.

## Correctness and data fidelity

- Compare every option field, presence bit, zero value, numeric width, enum, default, sentinel error,
  and concrete dynamic type across adapters/serialization boundaries.
- Check exact object/version/transaction binding rather than name-based re-resolution.
- Check ordering, atomicity, partial success, cleanup, rollback, and index/secondary-structure updates.
- Check mutation-before-validation when a caller controls the transaction or commit boundary.
- When the issue asks for similar cases, audit analogous paths rather than stopping at the named one.
- Exercise empty, nil/None, zero, max/min, large integer, Unicode, duplicate, missing, inactive, and
  multiple-version cases.

## API, FFI, ABI, and platform boundaries

- Compare public API surface to registered/exported symbols and actual tests.
- Validate signatures, descriptors, calling convention, ownership, null/exception paths, and string
  encodings in both directions.
- Check constructor/allocation failures and local/global reference cleanup.
- Build/link a standalone consumer rather than relying only on a unity/transitive build.
- Check Linux/macOS/Windows loader rules, paths, architectures, toolchains, and dependency search.

## Build, dependency, and CI

- Run documented commands from a clean checkout; check executable modes and license headers. For a
  self-contained bundle, verify every referenced license text ships with the executable or asset.
- Treat provider branch/ref/URL metadata as untrusted: validate it and pass remote/refspec values as
  distinct arguments to shell-free subprocesses; reject option injection and shell interpolation.
- Pin remote code/dependencies and verify names, paths, checksums, and offline/reproducible behavior.
- Verify every new build tag/client/platform has a CI job that actually compiles and runs it.
- Inspect compatibility allowlists and skipped tests for false coverage or process-wide leakage.
- Check package linkage, transitive dependencies, generated files, and release artifacts.

## Tests and assertions

- Confirm tests call the public behavior users rely on, not a lower-level implementation shortcut.
- Check relaxed comparators for false positives and boundary errors.
- Ensure the test fails on the pre-fix/mutated path.
- Cover error, cancellation, authorization-deny, concurrent, cleanup, and platform-specific paths.
- Distinguish compile-only, structural fake-runtime, and real-runtime coverage honestly.

## Refactors and performance

- Prove control-flow equivalence: ordering, progress, termination, exact errors, and side effects.
- Check metrics/telemetry and externally observable timing or retry semantics.
- Compare against current base for redundancy or already-landed behavior, and verify stale
  title/issue linkage against what the diff actually does.
- Measure claimed performance changes with representative inputs and preserve correctness boundaries.

## Frontend and user experience

- Verify semantics, keyboard navigation, focus, labels, contrast, reduced motion, overflow, and mobile.
- Reject raw HTML/comments outside code and unmatched backticks before rendering. Verify that the
  shared parser validates and renders adjacent inline links, exact single-line full/collapsed/shortcut
  references, and HTTP(S) angle autolinks identically; code/escaped syntax stays literal. Reject
  empty/whitespace/relative/non-HTTP(S), malformed/unconsumed, and next-line destinations.
- Exercise empty/loading/error/success and slow/failure states.
- Check network errors, stale responses, optimistic rollback, cancellation, and racey interactions.
- Inspect bundle/image/font costs and ensure visual changes do not remove behavior.
