# Help with Argus

Start with [two offline examples](docs/REPRODUCE.md) and the [audit contract](docs/AUDIT-CONTRACT.md).

| Observation | What to do |
|---|---|
| Exit 0 from audit | Read the approved scope. Confirm that the input collector and plan digest were trusted. |
| Exit 1 | Inspect the failed stage and reproduce the failed check in its own environment. |
| Exit 2 with a report | Find NOT_RUN or BLOCKED. Check missing observations and evidence integrity. |
| Exit 2 without a report | Check stderr, input paths, independent plan digest, supported format and a fresh output name. |
| Exit 4 or lost confirmation | Reconcile the existing attempt before considering another run. Keep both attempts separate. |

For a non-sensitive question, [search existing issues](https://github.com/Animus-OSC/argus-connection/issues). Use a blank issue for a new question, or choose the [form](https://github.com/Animus-OSC/argus-connection/issues/new/choose) for an incorrect result, a feature or an independent reproduction. Give the version, platform, a minimal public example and a short description of the difference. Omit paths, credentials, private inputs, complete reports and logs.

Follow [SECURITY.md](SECURITY.md) for vulnerabilities and [the code of conduct](CODE_OF_CONDUCT.md) for abuse. No guaranteed response time or verified private project contact is advertised here.

Feedback is optional. A download, an independent repeat, adoption in a project and a contribution are separate observations. The example runs locally without an account or usage reporting.
