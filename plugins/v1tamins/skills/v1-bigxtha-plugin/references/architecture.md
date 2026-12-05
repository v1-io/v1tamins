# Architecture decisions

Use these judgments on the inspected workflow. They are design guidance, not
universal formatting tests. Discover the target's conventions rather than
imposing v1tamins names, metadata, release process, or rejected directions.

## Capability boundaries

A separate skill earns an entry point through a distinct user goal or trigger,
different inputs or success criteria, or independent reuse. Keep branches of
one job together when they share a completion owner. Supporting knowledge can
be a reference; a deterministic operation can be a script. A helper skill is
not a storage location for shared prose.

Compare discovery descriptions and actual workflows separately. Check both
overlap (two owners competing for one request) and gaps (every owner assumes
another does a required step). An architecture request concerns relationships
between components; an isolated authoring edit stays with the authoring owner
unless its actual effects cross that boundary.

## Code over prose

Unstructured agent-facing text is a liability unless it earns its context
window. Extra prose competes for attention, drifts from code, and can degrade
model performance. Prefer making invariants obvious and enforced in executable
code—types, schemas, linters, validators, deterministic generators and mutators,
self-describing CLIs (`--help`, `--describe-schema`), and tests—so no prose is
needed.

When auditing or pruning a plugin's instruction surface, run
[plugin_inventory.py](../scripts/plugin_inventory.py)
(`<plugin-root> [--repo-root <dir>] --json`) to record exact byte sizes by load
tier, shared consumers, and static read-write parity candidates, then classify
material claims into four buckets:

| Bucket | Signal | Action |
|---|---|---|
| Restates code, types, or schemas | Repeats flags, fields, enums, layouts, or behavior already visible in code or CLI output | Delete the prose; point to the canonical code or CLI (`--help`, `--describe-schema`) |
| Mechanically enforceable validation | Format rules, required keys, enum constraints, path boundaries, version/catalog parity, or cross-file invariants | Move into a linter, typed schema, validator, or test first, then delete the prose |
| Deterministic generation & mutation | Explains how to scaffold an artifact, splice a structured file or table, preserve sort order, compute keys or hashes, manage locks, or keep paired files in sync | Build a deterministic scaffolder or mutator CLI (`init`, `build`, `rebind`, `record`/`upsert`, `--draft-*`) where the agent supplies only the judgment payload and code owns formatting, locking, ordering, and atomic writes; then delete the prose |
| Irreducible judgment call | Ambiguous routing, tradeoff criteria, domain heuristics, stop/approval boundaries, or human taste checks cannot verify | Candidate to keep—only if concise and tied to an observable decision or failure mode |

Apply five operational rules when replacing prose with code:

- **Enforce first, prune second.** Land and verify the validator, generator or
  mutator, typed interface, or test before deleting the prose it replaces. When
  a failure mode recurs, add a deterministic writer, test, lint, or sharper
  validator error (naming exact missing keys, allowed values, and received
  input) instead of layering on new prose.
- **Read-write parity.** Before pruning prose for a strictly validated
  artifact, verify a matching generator or mutator exists. Flag "validator
  without writer" as an architectural gap: strict checks without a write-path
  helper push agents into mechanical retry loops or throwaway inline scripts.
- **Write-path contract.** Mutating CLIs expose write-mode invariants in
  `--describe-schema` (such as optimistic concurrency revision or digest fields
  and paired-file parity rules), accept inline JSON or `stdin` (`-`) alongside
  file paths, support `--dry-run` and idempotent upserts where appropriate, and
  return structured receipts (`changed_paths`, keys, digests) so downstream
  steps do not re-scrape files. See
  [executable resources](../../v1-skilling-it/references/executable-resources.md)
  for the full execution and safety contract.
- **Separate always-loaded from on-demand context.** Root instructions,
  mandatory opening bundles, and catalog metadata charge every run—shrink them
  first. Push conditional or environment-specific rules (for example,
  unattended/CI/cloud-runner branches) behind explicit load conditions or
  automatic runtime gating rather than shipping them on every run.
- **Do not treat untested as dead.** An on-demand skill or verification workflow
  not opened by a small task sample is untested, not proven unused. Never delete
  an on-demand capability solely because a benchmark did not invoke it; require
  consumer or trigger evidence.

## Content and loading

| Content | Preferred owner | Check |
|---|---|---|
| Operation, essential gates, completion | Entry point | Obligations are visible before optional loads |
| Substantial conditional method | Direct reference | Required load precedes its governed action |
| Shared meaning or procedure | Existing canonical owner | Consumers need the same meaning and should change together |
| Schema, format, or invariant rule | Executable code, types, linter, CLI schema, or test | Rule is enforced automatically and errors name the exact fix |
| Deterministic scaffolding, splicing, or paired writes | Self-describing generator/mutator CLI | Agent passes judgment payload; code owns formatting, ordering, concurrency, atomic writes, and structured receipts |
| Repeatable computation | Existing tool/helper | Determinism solves a demonstrated problem |
| Material copied into output | Asset/template | Consumer knows its format and purpose |
| Release/contributor process | Repository guidance | Installed workflows do not depend on absent maintainer files |

Moving an essential rule creates a loading dependency. Keep its gate in the
entry point or require the reference immediately before the governed action.
Do not copy a whole policy into every consumer for visibility. Line/word
budgets can guide authoring, but do not prove a structure reliable or defective.

## Shared resources and reachability

For each material shared resource identify its owner/purpose, actual consumers,
their load stage/condition, version assumptions, missing-resource behavior,
and affected checks. Similar prose does not establish identical contracts.
Preserve intentional domain or host variants that must evolve independently.

Prefer an existing skill's resource when its ownership remains clear. A
plugin-level shared location is justified only when no single skill owns it
and centralization removes actual ambiguity or coupled maintenance.

Keep these checks distinct:

1. **Source existence:** the exact required file exists and was read.
2. **Package inclusion:** the distributed boundary includes it, or a declared,
   available dependency supplies it. Resolve symlinks as well as lexical paths.
3. **Runtime reachability:** the intended host loads that file from the intended
   package revision. A filename, cache search result, or matching version is
   insufficient identity evidence.

Do not assume plugin-root instructions become skill context automatically.
Check documented host behavior before depending on it. A helper that searches
several installations locates candidates; it does not prove same-package
identity. A checkout-only fallback can conceal a broken distributed path.

An absent manifest is not a defect by itself. Establish the target host,
supported package mode, and documented required metadata before recommending
packaging additions. If those facts are unresolved or unavailable, report that
part as unassessed rather than inventing a host requirement.

Review executable callers as well as helpers: inputs, result interpretation,
dependencies, filesystem scope, errors, cleanup, and the scope a successful
receipt actually certifies. Move every objective invariant into code, types,
linters, or tests, and reserve prose for irreducible judgment calls.

## Worked decisions

- **Healthy sharing:** `draft` produces an outline and `review` checks it; both
  load one packaged output contract before their action. Each owns its result.
  Keep the shared contract and distinct goals. No new shared folder is needed.
- **Conflicting output owners:** two workflows require incompatible fields in
  the same handoff artifact. Read both rules and the actual consumer. Choose
  one canonical contract or explicit variants; update producer, consumer, and
  checker together. Similar wording alone is not a conflict.
- **Package gap:** a skill loads a root-level maintainer README that is omitted
  from the plugin. Put required runtime guidance inside the existing package
  owner and update the link; keep maintainer-only process at repository root.
- **Prose-to-code replacement:** a skill or shared reference carries lengthy
  JSON field tables, enum lists, scaffolding templates, or file-splicing recipes
  for a governed artifact. Expose `--describe-schema` (including write-mode
  invariants) directly from live constants, ship both the validator (with sharp
  errors naming exact missing keys and allowed values) and a matching
  scaffolder/mutator CLI returning structured receipts, delete the duplicated
  prose, and verify in a fresh-agent run. Treat throwaway inline scripts written
  by the agent to assemble or splice governed artifacts—or repeated validator
  rejections on mechanical formatting—as a missing generator/mutator defect
  rather than a passing recovery run.
- **Evidence gap:** an unavailable reference may conceal a mandatory gate.
  Report that branch as unsupported and continue independent mapping. Do not
  manufacture the reference or infer a defect from its filename.
