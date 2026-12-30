# drip.blood

A local, durable task worker written in Blood. Start a task, close the client and reconnect after the worker restarts. Drip owns the journal. Braki will own workflow decisions. Any client can use the same private socket.

**Offline prototype.** The only runner counts the UTF-8 bytes in a string. Each submission writes a receipt in a second database. The simulated provider allows duplicate bills, so the tests can catch a second submission. No shell commands, agents, network calls or credentials are involved in task execution.

[Architecture and flow diagrams](docs/diagrams/README.md)

<details>
<summary>View the architecture in Braki</summary>

[![Architecture and data flow](docs/diagrams/architecture.braki.svg)](docs/diagrams/architecture.braki)

</details>

## Try it in Docker

Build on x86-64 Linux with [Blood 0.0.28](https://github.com/anomalyco/blood/releases/tag/v0.0.28), Make and Docker Compose. The image packages the locally compiled executable. Tested on Ubuntu 26.04 under WSL.

```sh
make image
docker compose run --rm drip init      # once per new volume
docker compose up -d --wait
docker compose exec drip drip start demo "hello"
docker compose restart
docker compose exec drip drip status demo
docker compose exec drip drip events demo
```

Look for `done`, receipt `sim-1` and result `5` on a fresh volume. Repeat the same start to retrieve the original task. Changing the text under that ID returns `conflict`. Stop with `docker compose down`. The volume persists.

For a harder test run `make test-container`. In a separate throwaway Compose project this kills the first container after provider acceptance, creates a fresh worker, retries the original request and verifies the next new task gets `sim-2`. Only that test project's volume is removed.

## Development releases

The [release workflow](.github/workflows/ci.yml) tests the next development version on pull requests and pushes to `main`. Only a successful Linux build of the current `main` tip can commit the version and push its annotated tag. The two updates land together. Reruns skip a superseded commit.

`package.blood` supplies the SemVer base. For example, `0.1.1-dev` becomes `0.1.2-dev` with tag `v0.1.2-dev`. Major and minor changes require an explicit change to the base. Use `drip --version` to see the installed version without starting a worker.

Each day the workflow checks the Blood compiler and standard packages for patches on the current major, minor and release channel. You can also run **Linux** manually on `main`. A read-only job resolves exact versions and checksums. The Linux and container recovery tests must pass before the same changes and the next development tag land together. An empty check leaves the version alone.

[Release diagram](docs/diagrams/dev-release.braki.svg) · Run `bash tools/test-dev-release.sh` to rehearse with a temporary local Git remote.

## Run directly

```sh
make test
.blood/drip init
.blood/drip serve
```

In another terminal in the same directory, try a delayed task and cancel it.

```sh
.blood/drip start later "hello" 30000
.blood/drip status later
.blood/drip cancel later
.blood/drip events later
```

Press Ctrl+C in the server terminal to shut down. Run `.blood/drip serve` again to resume. Native and Compose installs have independent data directories. The server refuses to recreate a missing database. Use `init` only for a new installation.

## Client contract

One UTF-8 JSON line per connection to `.drip/control.sock`. The private directory and same-user check limit access to the local account. Requests are capped at 8 KiB and must arrive within 250 ms of acceptance. The service processes one client at a time. A lost reply can mean the request committed. Reuse the original ID and payload.

```json
{"v":"task/v1","op":"start","id":"demo","input":"hello","delay_ms":0}
```

| CLI | Behavior |
| --- | --- |
| `ping` | Returns the version and whether dispatch is enabled. |
| `start ID TEXT [DELAY_MS]` | Enqueue once. The ID names immutable input and delay. Delay is 0–60000 ms. Text is at most 1024 UTF-8 bytes. |
| `status ID` | Read the task. Only `done` has a valid receipt and byte count. |
| `events ID [AFTER]` | Read up to 64 events after the given sequence. Use `after` on the wire. Sequence numbers span the installation. |
| `cancel ID` | Cancel queued work. Once dispatch starts the service refuses cancellation. |

Use the corresponding operation name as `op`. IDs are 1–96 ASCII letters, digits, dots, underscores, hyphens or slashes. JSON replies include `ok`. CLI failures exit nonzero. Deadlines and event times are Unix milliseconds.

## Recovery boundary

1. One exclusive owner writes `worker.db`. An immediate transaction commits the state and event together. An independent `confirmed` file records the event sequence before acknowledging client mutations.
2. The runner commits `pending` before writing the external receipt in `provider.db`. It records the receipt, advances the acknowledged bill number and appends `done` together. Only one task can be between these commits.
3. At startup, adopt one matching outstanding receipt. If a pending submission cannot be confirmed, show `unknown` and pause all dispatch. A restart retries lookup. Without evidence this installation remains paused. No retry button can safely guess what happened.
4. Reject a journal behind its confirmation record, a provider with the wrong installation ID or a receipt ahead of the journal without a matching intent. Keep the entire installation together on a local filesystem. **Restoring backups is unsupported.** Rewinding every record together cannot be detected locally.

The [process tests](tests/worker.py) exercise SIGKILL at three boundaries, concurrent clients, a stalled socket, interrupted lookup, cancellation, delayed work and partial rollback. Test-only `DRIP_TEST_FAULT` values `queued`, `intent` and `accepted` pause for up to a minute. `unavailable` simulates an inconclusive lookup.

This proves process restart behavior for one local owner. Power loss, disk faults, live agent cancellation, remote leases and production billing guarantees remain untested. Data is stored in plaintext. Keep real secrets out of this prototype.

## Next milestone

Give Braki a versioned checkpoint and test a four-way review. Stop the worker after two reports arrive, reconcile the unfinished attempts and let Braki apply all four results in plan order. Neoblood should reconnect by run and event cursor.

[Architecture](https://github.com/kbrock84/neoblood/pull/49) · [Initial transaction experiment](https://github.com/kbrock84/neoblood/pull/51)
