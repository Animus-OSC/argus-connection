# Security checks

`scripts/verify-offline.sh` tests the implementation and gate logic. Mocked security tests do not query vulnerability databases.

Run `scripts/security.py` separately on a clean checkout with pinned tools. For a fully isolated scan obtain the official `https://vuln.go.dev/vulndb.zip` and OSV Go snapshot in advance. Verify the Go archive SHA-256 against your trusted acquisition record. Pass the expected digest in lowercase hexadecimal. Both local archive timestamps must be within 24 hours. Local timestamps cannot authenticate an archive or guarantee upstream freshness. The Go index records the most recent advisory update, which may precede the fetch by several days.

    python3 -B scripts/security.py --go "$GO" --tools "$TOOLS" \
      --osv-cache "$OSV_CACHE" --report-dir "$REPORT" \
      --go-db-snapshot "$SNAPSHOT" --go-db-sha256 "$EXPECTED_SHA256"

The gate checks archive bounds, paths, indexes and the scanner's database identity, then runs all scanners in isolated network namespaces. A live Go vulnerability database query requires separate operator authorization and `--allow-online-go-db` in place of both snapshot options. Missing or conflicting modes return BLOCKED. The gate also checks the exact rule, reason, path and following statement of each reviewed gosec suppression.

No fresh network vulnerability scan, upstream publisher attestation, full OS/container scan, hostile sandbox assurance or production security approval is implied by public repository creation.
