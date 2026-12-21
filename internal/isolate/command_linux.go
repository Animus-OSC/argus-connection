// Package isolate centralizes Linux runtime checks for the two fixed workers.
package isolate

import (
	"context"
	"errors"
	"os"
	"os/exec"
	"runtime"
	"syscall"
	"time"
)

// Command accepts options only from the two compiled-in execution profiles.
// Stop the whole launcher group on cancellation. Bubblewrap also kills the
// child namespace when the launcher exits.
func Command(ctx context.Context, args ...string) *exec.Cmd {
	// #nosec G204 -- fixed absolute bwrap path, compiled profiles supply argv directly without a shell.
	cmd := exec.CommandContext(ctx, "/usr/bin/bwrap", args...)
	cmd.Env = []string{"PATH=/usr/bin:/bin", "LANG=C"}
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true, Pdeathsig: syscall.SIGKILL}
	cmd.WaitDelay = 2 * time.Second
	cmd.Cancel = func() error {
		if cmd.Process == nil {
			return os.ErrProcessDone
		}
		err := syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL)
		if errors.Is(err, syscall.ESRCH) {
			return os.ErrProcessDone
		}
		return err
	}
	return cmd
}

func Base() []string {
	return []string{
		"--unshare-all", "--unshare-user", "--unshare-net", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
		"--dir", "/usr", "--dir", "/usr/bin", "--dir", "/usr/lib",
		"--ro-bind", "/usr/bin/python3.12", "/usr/bin/python3.12",
		"--ro-bind", "/usr/bin/prlimit", "/usr/bin/prlimit",
		"--ro-bind", "/usr/lib/python3.12", "/usr/lib/python3.12",
		"--ro-bind", "/usr/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu",
		"--ro-bind", "/usr/lib64", "/usr/lib64",
		"--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
		"--proc", "/proc", "--dev", "/dev", "--size", "16777216", "--tmpfs", "/tmp",
	}
}

// Check never mounts the project or executes tests. It distinguishes missing
// tools from a failed namespace launch before an attempt becomes uncertain.
func Check(parent context.Context) error {
	if runtime.GOARCH != "amd64" || os.Geteuid() == 0 {
		return errors.New("use a non-root Linux amd64 host")
	}
	for _, p := range []string{"/usr/bin/git", "/usr/bin/bwrap", "/usr/bin/prlimit", "/usr/bin/python3.12"} {
		if _, err := exec.LookPath(p); err != nil {
			return errors.New("required executable unavailable: " + p)
		}
	}
	for _, p := range []string{"/usr/lib/python3.12", "/usr/lib/x86_64-linux-gnu", "/usr/lib64"} {
		if fi, err := os.Stat(p); err != nil || !fi.IsDir() {
			return errors.New("required directory unavailable: " + p)
		}
	}
	ctx, cancel := context.WithTimeout(parent, 5*time.Second)
	defer cancel()
	// Require isolated network and user namespaces, even on a host where
	// Bubblewrap could otherwise fall back to a setuid installation.
	net, err := os.Readlink("/proc/self/ns/net")
	if err != nil {
		return errors.New("cannot identify host network namespace")
	}
	user, err := os.Readlink("/proc/self/ns/user")
	if err != nil {
		return errors.New("cannot identify host user namespace")
	}
	probe := "import sys, os; sys.exit(not (sys.version_info[:2]==(3,12) and os.geteuid()!=0 and os.readlink('/proc/self/ns/net')!=sys.argv[1] and os.readlink('/proc/self/ns/user')!=sys.argv[2] and 'NoNewPrivs:\\t1' in open('/proc/self/status').read()))"
	args := append(Base(), "--clearenv", "/usr/bin/prlimit", "--cpu=2", "--as=268435456", "--core=0", "--", "/usr/bin/python3.12", "-I", "-S", "-B", "-c", probe, net, user)
	if Command(ctx, args...).Run() != nil {
		return errors.New("isolation probe failed: check Bubblewrap, user/network namespace permissions and no_new_privs")
	}
	return nil
}
