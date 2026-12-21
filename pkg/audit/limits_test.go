package audit_test

import (
	"bytes"
	"fmt"
	"github.com/Animus-OSC/argus-open/pkg/audit"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

func TestExactByteBudgets(t *testing.T) {
	f := newFixture(t)
	plan := encode(t, f.plan)
	plan = append(plan, bytes.Repeat([]byte(" "), audit.MaxPlanBytes-len(plan))...)
	f.results.PlanSHA256 = audit.Digest(plan)
	results := encode(t, f.results)
	results = append(results, bytes.Repeat([]byte(" "), audit.MaxResultsBytes-len(results))...)
	if r, e := audit.Finalize(plan, audit.Digest(plan), results, f.dir); e != nil || r.State != audit.Pass {
		t.Fatal("limit", e)
	}
	if _, e := audit.Finalize(plan, audit.Digest(plan), append(results, ' '), f.dir); e == nil {
		t.Fatal("results +1")
	}
	plan = append(plan, ' ')
	f.results.PlanSHA256 = audit.Digest(plan)
	if _, e := audit.Finalize(plan, f.results.PlanSHA256, encode(t, f.results), f.dir); e == nil {
		t.Fatal("plan +1")
	}
}

func TestStageAndTextBudgets(t *testing.T) {
	var ids []string
	for i := range 65 {
		ids = append(ids, fmt.Sprintf("group-%02d", i))
	}
	for _, n := range []int{64, 65} {
		f := newFixture(t, ids[:n]...)
		_, e := f.finalize(t)
		if (e == nil) != (n == 64) {
			t.Fatalf("stage limit %d: %v", n, e)
		}
	}
	f := newFixture(t)
	f.plan.Source.Repository = strings.Repeat("é", 256)
	f.results.PlanSHA256 = audit.Digest(encode(t, f.plan))
	obs := &f.results.Stages[0]
	obs.Summary = strings.Repeat("é", 512)
	obs.ChecksRun = 1000000000
	obs.Evidence[0].Path = strings.Repeat("é", 256)
	if r, e := f.finalize(t); e != nil || r.State != audit.Blocked {
		t.Fatal("valid length but missing file", e)
	}
	obs.Evidence[0].Path += "a"
	if _, e := f.finalize(t); e == nil {
		t.Fatal("path +1")
	}
	obs.Evidence[0].Path = "output.log"
	if r, e := f.finalize(t); e != nil || r.State != audit.Pass {
		t.Fatal("upper bound", e)
	}
	obs.ChecksRun++
	if _, e := f.finalize(t); e == nil {
		t.Fatal("count +1")
	}
	obs.ChecksRun = 1
	obs.Summary += "x"
	if _, e := f.finalize(t); e == nil {
		t.Fatal("summary +1")
	}
	obs.Summary = "ok"
	f.plan.Source.Repository += "x"
	f.results.PlanSHA256 = audit.Digest(encode(t, f.plan))
	if _, e := f.finalize(t); e == nil {
		t.Fatal("repository +1")
	}
}

func TestPerFileAndRepeatedBudget(t *testing.T) {
	f := newFixture(t, "first", "second")
	data := make([]byte, audit.MaxArtifactBytes)
	ref := audit.Artifact{Path: "large", SHA256: audit.Digest(data)}
	if e := os.WriteFile(filepath.Join(f.dir, ref.Path), data, 0600); e != nil {
		t.Fatal(e)
	}
	obs := &f.results.Stages[0]
	obs.Evidence = []audit.Artifact{ref}
	for i := 1; i <= 8; i++ {
		name := fmt.Sprintf("e%d", i)
		if e := os.WriteFile(filepath.Join(f.dir, name), nil, 0600); e != nil {
			t.Fatal(e)
		}
		obs.Evidence = append(obs.Evidence, audit.Artifact{Path: name, SHA256: audit.Digest(nil)})
		if i >= 7 {
			_, e := f.finalize(t)
			if (e == nil) != (i == 7) {
				t.Fatalf("references %d: %v", i+1, e)
			}
		}
	}
	if e := os.WriteFile(filepath.Join(f.dir, ref.Path), append(data, 0), 0600); e != nil {
		t.Fatal(e)
	}
	obs.Evidence = []audit.Artifact{{Path: ref.Path, SHA256: audit.Digest(append(data, 0))}}
	if r, e := f.finalize(t); e != nil || r.Stages[0].Integrity != "FAILED" {
		t.Fatal("file +1", e)
	}
	f = newFixture(t, "a", "b", "c", "d", "e", "f", "g", "h", "i")
	if e := os.WriteFile(filepath.Join(f.dir, ref.Path), data, 0600); e != nil {
		t.Fatal(e)
	}
	for i := range 8 {
		f.results.Stages[i].Evidence = []audit.Artifact{ref}
	}
	if e := os.WriteFile(filepath.Join(f.dir, "last"), []byte("X"), 0600); e != nil {
		t.Fatal(e)
	}
	f.results.Stages[8].Evidence = []audit.Artifact{{Path: "last", SHA256: audit.Digest([]byte("X"))}}
	if r, e := f.finalize(t); e != nil || r.State != audit.Blocked || r.Stages[7].State != audit.Pass || r.Stages[8].State != audit.Blocked {
		t.Fatal("64 MiB + 1", e)
	}
	f.results.Stages = f.results.Stages[:8]
	f.plan.Stages = f.plan.Stages[:8]
	f.results.PlanSHA256 = audit.Digest(encode(t, f.plan))
	if r, e := f.finalize(t); e != nil || r.State != audit.Pass {
		t.Fatal("64 MiB", e)
	}
}

func TestReasonPreservesObservationAndNamesOnlyBadFile(t *testing.T) {
	f := newFixture(t)
	obs := &f.results.Stages[0]
	obs.Evidence = append(obs.Evidence, audit.Artifact{Path: "missing.txt", SHA256: audit.Digest(nil)})
	r, e := f.finalize(t)
	if e != nil || r.State != audit.Blocked || r.Stages[0].Reported != audit.Pass {
		t.Fatal("integrity", e)
	}
	md := string(r.Markdown())
	for _, s := range []string{"Reason:", "Next:", "missing.txt", "missing or symlink artifact", "Observed two deterministic checks", "PASS | BLOCKED"} {
		if !strings.Contains(md, s) {
			t.Errorf("missing %s", s)
		}
	}
	if len(r.Stages[0].Problems) != 1 {
		t.Fatal("wrong per-file status")
	}
	f.results.Stages = []audit.Observation{}
	if r, e := f.finalize(t); e != nil || r.State != audit.Blocked || r.Stages[0].State != audit.NotRun {
		t.Fatal("no observations")
	}
	f.dir = filepath.Join(f.dir, "absent")
	if _, e = f.finalize(t); e == nil {
		t.Fatal("missing root")
	}
}

func TestLinkInRootPath(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("Linux link behavior")
	}
	f := newFixture(t)
	link := filepath.Join(t.TempDir(), "alias")
	if e := os.Symlink(f.dir, link); e != nil {
		t.Fatal(e)
	}
	f.dir = link
	if _, e := f.finalize(t); e == nil {
		t.Fatal("symlink root")
	}
}
