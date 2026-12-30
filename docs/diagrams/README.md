# drip.blood diagrams

Select a diagram to open its editable Braki source. Each full-size SVG is also available separately.

## One worker, two stores

A start can outlive its client. The result is a UTF-8 byte count, so the complete path works offline.

[![The CLI talks to one local worker. A second database records each simulated submission independently.](architecture.braki.svg)](architecture.braki)

[Full-size SVG](architecture.braki.svg)

## Recovery after a crash

A crash can happen after the provider commits and before the worker records the receipt. Startup checks whether the bill matches the pending task by ID, input and delay. A mismatch stops startup. Missing evidence pauses dispatch.

[![A matching bill completes a pending task. Uncertain work stays on hold. A journal behind its confirmation record prevents startup.](recovery.braki.svg)](recovery.braki)

[Full-size SVG](recovery.braki.svg)

## Updating diagrams

For each change, review the affected diagram. Update the source when ownership, data flow, behavior or recovery changes. Cover new paths here and link the relevant diagram in the pull request. Describe a proposed integration separately from a working one.

The **Braki diagrams** check publishes a downloadable SVG and its source for each push and pull request. This map counts changed files by directory. Renames count as a removal and an addition. It complements the manually maintained behavior diagrams above.

Regenerate from the repository root with the Blood build of [Braki](https://github.com/kbrock84/braki/blob/main/blood/README.md).

```sh
for f in docs/diagrams/*.braki; do
  braki - --safe -o - < "$f" > "$f.svg" || exit 1
done
```

## Development releases

[![Candidate builds test the next patch. Only a successful build of the current main commit can update the version and tag.](dev-release.braki.svg)](dev-release.braki)

[Full-size SVG](dev-release.braki.svg)
