package localio

import (
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"sync"
	"sync/atomic"
	"testing"
)

func TestPublishOneWinner(t *testing.T) {
	d := t.TempDir()
	dest := filepath.Join(d, "report")
	var winners atomic.Int32
	var w sync.WaitGroup
	for i := 0; i < 12; i++ {
		w.Go(func() {
			if Publish(dest, []byte(fmt.Sprintf("complete-%02d", i))) == nil {
				winners.Add(1)
			}
		})
	}
	w.Wait()
	b, e := Read(dest, 11)
	if e != nil || len(b) != 11 || winners.Load() != 1 {
		t.Fatalf("winners=%d read=%v", winners.Load(), e)
	}
	if _, e := Read(dest, 10); e == nil {
		t.Fatal("limit ignored")
	}
	info, e := os.Stat(dest)
	if e != nil || runtime.GOOS == "linux" && info.Mode().Perm() != 0600 {
		t.Fatal("file mode")
	}
	entries, _ := os.ReadDir(d)
	if len(entries) != 1 {
		t.Fatal("orphan temporary file")
	}
}
func TestNoFollowingLinks(t *testing.T) {
	if runtime.GOOS != "linux" {
		t.Skip("Linux link behavior")
	}
	d := t.TempDir()
	link := filepath.Join(d, "alias")
	if err := os.Symlink(d, link); err != nil {
		t.Fatal(err)
	}
	p := filepath.Join(link, "report")
	if Publish(p, []byte("text")) == nil {
		t.Fatal("published through link")
	}
	if err := Publish(filepath.Join(d, "report"), []byte("text")); err != nil {
		t.Fatal(err)
	}
	if _, err := Read(p, 4); err == nil {
		t.Fatal("read through link")
	}
}
