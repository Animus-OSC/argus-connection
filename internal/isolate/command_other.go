//go:build !linux

package isolate

import (
	"context"
	"errors"
)

func Check(context.Context) error {
	return errors.New("execution requires non-root Linux amd64 with Bubblewrap")
}
