// Argus provides a synthetic demo, receipt verification, offline audits and a pinned SDK unit profile.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"time"

	v1 "github.com/Animus-OSC/argus-open/api/v1"
	"github.com/Animus-OSC/argus-open/internal/isolate"
	"github.com/Animus-OSC/argus-open/internal/localio"
	"github.com/Animus-OSC/argus-open/internal/policy"
	"github.com/Animus-OSC/argus-open/internal/source"
	"github.com/Animus-OSC/argus-open/internal/store"
	"github.com/Animus-OSC/argus-open/internal/synthetic"
	"github.com/Animus-OSC/argus-open/internal/worker"
	"github.com/Animus-OSC/argus-open/pkg/core"
	"github.com/Animus-OSC/argus-open/pkg/evidence"
)

func main() { os.Exit(run(os.Args[1:], os.Stdout, os.Stderr)) }

func run(args []string, stdout, stderr io.Writer) int {
	if len(args) == 1 && args[0] == "--version" {
		fmt.Fprintln(stdout, "argus", version, commit, runtime.GOOS+"/"+runtime.GOARCH)
		return 0
	}
	if len(args) == 1 && args[0] == "--help" {
		fmt.Fprint(stdout, overview)
		return 0
	}
	if len(args) == 2 && args[1] == "--help" {
		if usage, ok := help[args[0]]; ok {
			fmt.Fprintln(stdout, usage)
			return 0
		}
	}
	if len(args) == 0 || !validFlags(args[1:]) {
		fmt.Fprintln(stderr, "Expected a command and unique named options with values. See argus --help.")
		return 2
	}
	switch args[0] {
	case "run-profile":
		return profileCommand(args[1:], stdout, stderr)
	case "audit":
		return auditCommand(args[1:], stdout, stderr)
	case "demo":
		f := flag.NewFlagSet("demo", flag.ContinueOnError)
		f.SetOutput(io.Discard)
		stateDir, outPath := f.String("state-dir", "", "private local task ledger"), f.String("out", "", "new receipt file")
		tenant := f.String("tenant", "synthetic-tenant", "synthetic tenant ID")
		project := f.String("project", "synthetic-project", "synthetic project ID")
		taskID := f.String("task-id", "synthetic-task-1", "unique task ID")
		key := f.String("idempotency-key", "synthetic-key-1", "tenant/project scoped key")
		if f.Parse(args[1:]) != nil || f.NArg() != 0 || !filepath.IsAbs(*stateDir) || !filepath.IsAbs(*outPath) {
			fmt.Fprintln(stderr, "absolute --state-dir and --out are required")
			return 2
		}
		return demo(*stateDir, *outPath, *tenant, *project, *taskID, *key, stdout, stderr, localio.Publish)
	case "verify":
		f := flag.NewFlagSet("verify", flag.ContinueOnError)
		f.SetOutput(io.Discard)
		path, expected := f.String("receipt", "", "receipt file"), f.String("sha256", "", "independently retained digest")
		if f.Parse(args[1:]) != nil || f.NArg() != 0 || *path == "" || *expected == "" {
			fmt.Fprintln(stderr, "--receipt and --sha256 are required")
			return 2
		}
		if err := verifyFile(*path, *expected); err != nil {
			fmt.Fprintln(stderr, "BLOCKED: check the receipt format and the independently retained receipt digest")
			return 2
		}
		fmt.Fprintln(stdout, "VERIFIED: receipt integrity and verdict consistency")
		return 0
	default:
		fmt.Fprintln(stderr, "unknown command. See argus --help.")
		return 2
	}
}

// Require disjoint paths even before the state directory exists. A receipt
// named "active" in the ledger would permanently occupy the worker lock.
func containsPath(parent, child string) bool {
	rel, err := filepath.Rel(parent, child)
	return err != nil || rel == "." || filepath.IsLocal(rel)
}

func demo(stateDir, outPath, tenant, projectID, taskID, key string, stdout, stderr io.Writer, publish func(string, []byte) error) int {
	if filepath.Clean(stateDir) != stateDir || filepath.Clean(outPath) != outPath || !localio.PlainDir(filepath.Dir(outPath)) {
		fmt.Fprintln(stderr, "BLOCKED: use canonical paths and an existing receipt parent without links")
		return 2
	}
	if containsPath(stateDir, outPath) || containsPath(outPath, stateDir) {
		fmt.Fprintln(stderr, "BLOCKED: receipt and ledger paths overlap")
		return 2
	}
	if _, err := os.Lstat(outPath); !errors.Is(err, os.ErrNotExist) {
		fmt.Fprintln(stderr, "BLOCKED: receipt destination must not already exist")
		return 2
	}

	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if err := isolate.Check(ctx); err != nil {
		fmt.Fprintln(stderr, "BLOCKED:", err)
		return 2
	}
	root, err := os.MkdirTemp("", "argus-demo-")
	if err != nil {
		fmt.Fprintln(stderr, "BLOCKED: synthetic workspace unavailable")
		return 2
	}
	defer os.RemoveAll(root)
	project, task, err := synthetic.CreateFixture(ctx, root, tenant, projectID)
	if err != nil {
		fmt.Fprintln(stderr, "BLOCKED: synthetic source unavailable")
		return 2
	}
	task.TaskID, task.IdempotencyKey = taskID, key
	task.Signature = synthetic.Sign(task)
	if !policy.ValidTask(task) {
		fmt.Fprintln(stderr, "BLOCKED: invalid synthetic identity")
		return 2
	}
	staging := filepath.Join(root, "snapshots")
	if err := os.Mkdir(staging, 0700); err != nil {
		fmt.Fprintln(stderr, "BLOCKED: private staging unavailable")
		return 2
	}
	ledger, err := store.NewLocal(stateDir)
	if err != nil {
		fmt.Fprintln(stderr, "BLOCKED: private ledger unavailable")
		return 2
	}
	engine := core.Engine{Events: synthetic.EventVerifier{}, Projects: synthetic.Registry{Projects: []v1.Project{project}},
		Model: synthetic.FakeModel{}, Snapshots: source.GitArchive{Root: staging}, Worker: worker.Bwrap{WorkspaceRoot: staging}, Store: ledger}
	result := engine.Run(ctx, task)
	if result.Receipt != nil {
		b, err := json.MarshalIndent(result.Receipt, "", "  ")
		if err != nil || publish(outPath, append(b, '\n')) != nil {
			fmt.Fprintln(stderr, "UNCERTAIN: receipt export failed; inspect the completed ledger record before retry")
			return 4
		}
	}
	if err := json.NewEncoder(stdout).Encode(result); err != nil {
		fmt.Fprintln(stderr, "UNCERTAIN: result output failed, inspect the ledger before retry")
		return 4
	}
	switch result.State {
	case v1.Pass:
		return 0
	case v1.Fail:
		return 1
	case v1.Uncertain:
		return 4
	default:
		return 2
	}
}

func verifyFile(path, expected string) error {
	if strings.HasPrefix(path, "."+string(filepath.Separator)) {
		if len(path) <= 2 || os.IsPathSeparator(path[2]) || filepath.IsAbs(path[2:]) || filepath.VolumeName(path[2:]) != "" {
			return errors.New("ambiguous relative path")
		}
		path = path[2:]
	}
	data, err := localio.Read(path, 64<<10)
	if err != nil {
		return err
	}
	e, err := evidence.Decode(data)
	if err != nil {
		return err
	}
	return evidence.Verify(e, expected)
}
