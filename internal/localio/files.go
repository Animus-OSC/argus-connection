// Package localio handles ordinary files on a stable, trusted local filesystem.
// Parent directories must remain under the operator's exclusive control.
package localio

import (
	"errors"
	"io"
	"os"
	"path/filepath"
	"runtime"
)

// PlainDir refuses links at every level, including the evidence root.
// A relative directory is anchored to the caller's working directory.
func PlainDir(dir string) bool {
	full, err := filepath.Abs(dir)
	if err != nil || dir == "" || filepath.Clean(dir) != dir {
		return false
	}
	for {
		info, err := os.Lstat(full)
		if err != nil || !info.IsDir() || info.Mode()&os.ModeSymlink != 0 {
			return false
		}
		parent := filepath.Dir(full)
		if parent == full {
			return true
		}
		full = parent
	}
}

// Read inspects the file type before opening: a FIFO could otherwise hang.
// Existing parents must be trusted and stable throughout the call.
func Read(name string, limit int64) ([]byte, error) {
	if !PlainDir(filepath.Dir(name)) || filepath.Clean(name) != name {
		return nil, errors.New("invalid input path")
	}
	before, err := os.Lstat(name)
	if err != nil || !before.Mode().IsRegular() || before.Size() > limit {
		return nil, errors.New("expected bounded regular file")
	}
	root, err := os.OpenRoot(filepath.Dir(name))
	if err != nil {
		return nil, err
	}
	defer root.Close()
	f, err := root.Open(filepath.Base(name))
	if err != nil {
		return nil, err
	}
	defer f.Close()
	after, err := f.Stat()
	if err != nil || !os.SameFile(before, after) || !after.Mode().IsRegular() || after.Size() > limit {
		return nil, errors.New("input changed")
	}
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) != after.Size() {
		return nil, errors.New("incomplete input")
	}
	return data, nil
}

// Publish links a complete, private inode into a previously unused name.
// Unlike rename, link cannot silently replace an existing destination.
// A crash may leave a private temporary file, never a partial final file.
func Publish(name string, data []byte) error {
	dir := filepath.Dir(name)
	if filepath.Clean(name) != name || !PlainDir(dir) {
		return errors.New("invalid output directory")
	}
	f, err := os.CreateTemp(dir, ".argus-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	if runtime.GOOS == "linux" {
		if err = f.Chmod(0600); err != nil {
			_ = f.Close()
			return err
		}
	}
	if _, err = f.Write(data); err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	if err = os.Link(f.Name(), name); err != nil {
		return err
	}
	if runtime.GOOS == "linux" {
		root, err := os.OpenRoot(dir)
		if err != nil {
			return err
		}
		defer root.Close()
		d, err := root.Open(".")
		if err != nil {
			return err
		}
		defer d.Close()
		return d.Sync()
	}
	return nil
}
