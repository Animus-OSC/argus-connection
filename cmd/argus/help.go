package main

import "strings"

// A release build sets both values with -ldflags. An unversioned local
// build must never impersonate a GitHub release.
var version = "dev"
var commit = "unknown"

const codes = "Exit codes: 0 PASS, 1 FAIL, 2 BLOCKED or invalid input, 4 UNCERTAIN (reconcile before retry)."
const paths = "Use absolute local paths, stable directories, no links and fresh output names."
const overview = `Argus | offline QA for Linux x86-64
Usage: argus --version | --help | COMMAND --help

  audit        match a pinned plan against observations and local files
  verify       check receipt integrity (0 VERIFIED even for a completed FAIL, 2 invalid)
  demo         run two fixed isolated Python tests
  run-profile  run the approved DataLab SDK unit profile

` + paths + `
verify also accepts a relative local receipt path. Execution requires Linux isolation.
Example: argus audit --help
` + codes + "\n"

var help = map[string]string{
	"audit": `Compare all required groups with trusted observations. No project code runs.
Usage: argus audit --plan FILE --plan-sha256 DIGEST --results FILE --artifacts DIR --out FILE
` + paths + `
Retain the SHA-256 of the approved plan bytes independently of the results.
Example: argus audit --plan /qa/plan.json --plan-sha256 "$approved" --results /qa/results.json --artifacts /qa/evidence --out /qa/audit.md
` + codes,
	"verify": `Check a regular local receipt file against a separately retained typed receipt digest.
Usage: argus verify --receipt FILE --sha256 DIGEST
Example: argus verify --receipt receipt.json --sha256 "$trusted_receipt_digest"
Absolute or relative path. Hash the typed receipt, not the envelope file.
Exit codes: 0 VERIFIED for a consistent PASS or FAIL, 2 invalid or unavailable.`,
	"demo": `Run fixed tests with a private ledger. Requires Git, Bubblewrap, prlimit, Python 3.12 and non-root Linux namespaces.
Usage: argus demo --state-dir DIR --out FILE [--tenant ID] [--project ID] [--task-id ID] [--idempotency-key ID]
` + paths + `
Example: argus demo --state-dir /qa/ledger --out /qa/new-receipt.json
` + codes,
	"run-profile": `Run only the reviewed DataLab SDK Python 3.12 unit tests on non-root Linux with Git, Bubblewrap, prlimit and namespaces.
Usage: argus run-profile --profile ID --repo DIR --source-sha SHA --run-id ID --out-dir DIR
` + paths + `
Use a standalone Git clone with local objects and an output directory outside it.
Example: argus run-profile --profile datalab-sdk-unit/v1 --repo /qa/sdk --source-sha 836c8dabf1899aec173ad2c240dfaa8b4968a297 --run-id trial-1 --out-dir /qa/trial-1
` + codes,
}

// Every v1 option is a string. Reject ambiguous repeats and positional
// arguments before flag.Parse can overwrite a trusted option or print input.
func validFlags(args []string) bool {
	seen := make(map[string]bool)
	for i := 0; i < len(args); i++ {
		name, v, inline := strings.Cut(args[i], "=")
		if !strings.HasPrefix(name, "-") {
			return false
		}
		name = strings.TrimPrefix(strings.TrimPrefix(name, "-"), "-")
		if name == "" || seen[name] {
			return false
		}
		seen[name] = true
		if !inline {
			i++
			if i == len(args) || strings.HasPrefix(args[i], "-") {
				return false
			}
			v = args[i]
		}
		if v == "" {
			return false
		}
	}
	return true
}
