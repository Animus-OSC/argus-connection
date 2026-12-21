// Package wire checks the JSON properties lost by decoding to Go structs.
// Callers enforce a byte limit before parsing and an exact schema afterwards.
package wire

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"strings"
	"unicode"
	"unicode/utf8"
)

// Unique requires one value with bounded container depth and no duplicate
// names, including escaped and case-aliased keys.
func Unique(raw []byte, limit int) bool {
	if !utf8.Valid(raw) || !paired(raw) {
		return false
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	if uniqueValue(d, 0, limit) != nil {
		return false
	}
	_, err := d.Token()
	return err == io.EOF
}

// encoding/json silently replaces unmatched UTF-16 escapes with U+FFFD.
// Skip escaped backslashes. The decoder checks all other JSON syntax.
func paired(b []byte) bool {
	for i := 0; i < len(b); i++ {
		if b[i] != '\\' {
			continue
		}
		i++
		if i+4 >= len(b) || b[i] != 'u' || b[i+1]|32 != 'd' {
			continue
		}
		switch b[i+2] | 32 {
		case '8', '9', 'a', 'b':
			if i+10 >= len(b) || b[i+5] != '\\' || b[i+6] != 'u' || b[i+7]|32 != 'd' || b[i+8]|32 < 'c' || b[i+8]|32 > 'f' {
				return false
			}
			i += 10
		case 'c', 'd', 'e', 'f':
			return false
		}
	}
	return true
}

func Text(s string, limit int) bool {
	return len(s) <= limit && strings.TrimSpace(s) != "" && utf8.ValidString(s) && !strings.ContainsFunc(s, func(r rune) bool {
		return unicode.IsControl(r) || unicode.Is(unicode.Cf, r) || r == '\u2028' || r == '\u2029'
	})
}

func uniqueValue(d *json.Decoder, depth, limit int) error {
	token, err := d.Token()
	if err != nil {
		return err
	}
	delim, isDelim := token.(json.Delim)
	if !isDelim {
		return nil
	}
	if depth >= limit {
		return errors.New("JSON nesting limit")
	}
	switch delim {
	case '{':
		seen := map[string]bool{}
		for d.More() {
			key, err := d.Token()
			name, ok := key.(string)
			name = strings.ToLower(name)
			if err != nil || !ok || seen[name] {
				return errors.New("duplicate or invalid key")
			}
			seen[name] = true
			if err := uniqueValue(d, depth+1, limit); err != nil {
				return err
			}
		}
		end, err := d.Token()
		if err != nil || end != json.Delim('}') {
			return errors.New("invalid object")
		}
	case '[':
		for d.More() {
			if err := uniqueValue(d, depth+1, limit); err != nil {
				return err
			}
		}
		end, err := d.Token()
		if err != nil || end != json.Delim(']') {
			return errors.New("invalid array")
		}
	default:
		return errors.New("unexpected delimiter")
	}
	return nil
}
