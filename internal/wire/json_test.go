package wire

import (
	"bytes"
	"strings"
	"testing"
)

func TestWireDepthAndEncoding(t *testing.T) {
	for _, n := range []int{31, 32, 33, 1024} {
		raw := []byte(strings.Repeat("[", n) + "0" + strings.Repeat("]", n))
		if Unique(raw, 32) != (n <= 32) {
			t.Errorf("depth %d", n)
		}
	}
	for _, good := range []string{"\"\\ud83c\\udf10\"", "\"\\\\udfff\"", "\"🌐\"", "\"\\uD800\\uDFFF\""} {
		if !Unique([]byte(good), 32) {
			t.Errorf("refused %s", good)
		}
	}
	for _, bad := range []string{"\"\\ud800\"", "\"\\udfff\"", "\"\\ud800\\u0000\"", "{\"id\":1,\"\\u0069d\":2}", "{\"inner\":{\"Key\":1,\"key\":2}}", "{}[]", "1.1.1"} {
		if Unique([]byte(bad), 32) {
			t.Errorf("accepted %s", bad)
		}
	}
	if Unique(bytes.Repeat([]byte{0xff}, 5), 32) {
		t.Fatal("accepted invalid encoding")
	}
}
