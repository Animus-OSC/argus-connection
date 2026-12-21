// Package policy validates data before the model or worker can affect execution.
package policy

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"regexp"

	v1 "github.com/Animus-OSC/argus-open/api/v1"
	"github.com/Animus-OSC/argus-open/internal/wire"
)

var idPattern = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$`)
var shaPattern = regexp.MustCompile(`^[a-f0-9]{40}$`)
var digestPattern = regexp.MustCompile(`^sha256:[a-f0-9]{64}$`)

func ValidDigest(s string) bool { return digestPattern.MatchString(s) }

func ValidIdentifier(s string) bool { return idPattern.MatchString(s) }

func ValidTask(t v1.Task) bool {
	return t.Version == v1.TaskVersion && idPattern.MatchString(t.TaskID) &&
		idPattern.MatchString(t.TenantID) && idPattern.MatchString(t.ProjectID) &&
		idPattern.MatchString(t.IdempotencyKey) && shaPattern.MatchString(t.SourceSHA) &&
		ValidDigest("sha256:"+t.Signature)
}

// ParsePlan rejects unknown fields, extra JSON, excess output, duplicate and
// omitted operations. The policy, not the model, supplies the required check.
func ParsePlan(raw []byte, required string) (v1.Operation, error) {
	var p v1.Plan
	if len(raw) == 0 || len(raw) > 8192 || required != v1.UnitOperation {
		return v1.Operation{}, errors.New("invalid plan")
	}
	if !UniqueJSON(raw) {
		return v1.Operation{}, errors.New("ambiguous plan")
	}
	if !ExactKeys(raw, "version", "operations") {
		return v1.Operation{}, errors.New("invalid plan keys")
	}
	var object map[string]json.RawMessage
	var operations []json.RawMessage
	if json.Unmarshal(raw, &object) != nil || json.Unmarshal(object["operations"], &operations) != nil || len(operations) != 1 || !ExactKeys(operations[0], "id") {
		return v1.Operation{}, errors.New("invalid operation keys")
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.DisallowUnknownFields()
	if err := d.Decode(&p); err != nil {
		return v1.Operation{}, errors.New("invalid plan")
	}
	if err := d.Decode(&struct{}{}); err != io.EOF {
		return v1.Operation{}, errors.New("invalid plan")
	}
	if p.Version != v1.PlanVersion || len(p.Operations) != 1 || p.Operations[0].ID != required {
		return v1.Operation{}, errors.New("operation denied")
	}
	return p.Operations[0], nil
}

// encoding/json accepts duplicate object names by default. Reject them before
// decoding so two consumers cannot interpret an attacker-controlled plan differently.
func UniqueJSON(raw []byte) bool { return wire.Unique(raw, 16) }

// ExactKeys prevents encoding/json's case-insensitive field matching from
// accepting names that the versioned JSON schema does not recognize.
func ExactKeys(raw []byte, keys ...string) bool {
	var object map[string]json.RawMessage
	if json.Unmarshal(raw, &object) != nil || len(object) != len(keys) {
		return false
	}
	for _, key := range keys {
		if _, ok := object[key]; !ok {
			return false
		}
	}
	return true
}
