"""SPDX 2.3, scoped to the statically linked CLI and its source checkout."""

# Reviewed vendor/<module>/LICENSE declarations, with one generated package
# covered by third_party/notices/nexus-proto-annotations-LICENSE.txt.
# Any change of dependency identity or version requires a fresh review.
MODULES = {
    "github.com/davecgh/go-spew": ("v1.1.1", "ISC"),
    "github.com/facebookgo/clock": ("v0.0.0-20150410010913-600d898af40a", "MIT"),
    "github.com/gogo/protobuf": ("v1.3.2", "BSD-3-Clause"),
    "github.com/golang/mock": ("v1.6.0", "Apache-2.0"),
    "github.com/google/uuid": ("v1.6.0", "BSD-3-Clause"),
    "github.com/grpc-ecosystem/go-grpc-middleware/v2": ("v2.3.2", "Apache-2.0"),
    "github.com/grpc-ecosystem/grpc-gateway/v2": ("v2.22.0", "BSD-3-Clause"),
    "github.com/nexus-rpc/nexus-proto-annotations": ("v0.1.0", "MIT"),
    "github.com/nexus-rpc/sdk-go": ("v0.7.0", "MIT"),
    "github.com/pmezard/go-difflib": ("v1.0.0", "BSD-2-Clause"),
    "github.com/robfig/cron": ("v1.2.0", "MIT"),
    "github.com/stretchr/objx": ("v0.5.2", "MIT"),
    "github.com/stretchr/testify": ("v1.10.0", "MIT"),
    "go.temporal.io/api": ("v1.63.5", "MIT AND BSD-3-Clause"),
    "go.temporal.io/sdk": ("v1.50.0", "MIT"),
    "golang.org/x/net": ("v0.64.0", "BSD-3-Clause"),
    "golang.org/x/sync": ("v0.25.0", "BSD-3-Clause"),
    "golang.org/x/sys": ("v0.50.0", "BSD-3-Clause"),
    "golang.org/x/text": ("v0.44.0", "BSD-3-Clause"),
    "golang.org/x/time": ("v0.3.0", "BSD-3-Clause"),
    "google.golang.org/genproto/googleapis/api": ("v0.0.0-20260526163538-3dc84a4a5aaa", "Apache-2.0"),
    "google.golang.org/genproto/googleapis/rpc": ("v0.0.0-20260526163538-3dc84a4a5aaa", "Apache-2.0"),
    "google.golang.org/grpc": ("v1.83.2", "Apache-2.0"),
    "google.golang.org/protobuf": ("v1.36.11", "BSD-3-Clause"),
    "gopkg.in/yaml.v3": ("v3.0.1", "MIT AND Apache-2.0"),
}


def check_modules(modules_txt):
    lines = [line[2:] for line in modules_txt.splitlines() if line.startswith("# ")]
    if sorted(lines) != sorted(f"{m} {v}" for m, (v, _) in MODULES.items()):
        raise ValueError("vendor inventory changed; review source licenses")


def document(info):
    packages = []
    links = []

    def add(key, name, version, license_id):
        pkg = dict(SPDXID="SPDXRef-" + key, name=name, versionInfo=version,
                   downloadLocation="NOASSERTION", copyrightText="NOASSERTION",
                   filesAnalyzed=False, licenseDeclared=license_id, licenseConcluded="NOASSERTION")
        packages.append(pkg)
        return pkg

    def link(a, relation, b):
        links.append(dict(spdxElementId="SPDXRef-" + a, relationshipType=relation,
                          relatedSpdxElement="SPDXRef-" + b))

    digest = info["binary_sha256"]
    binary = add("Binary", "argus", info["version"], "Apache-2.0 AND BSD-3-Clause")
    binary["checksums"] = [dict(algorithm="SHA256", checksumValue=digest)]
    binary["packageFileName"] = "argus"
    binary["primaryPackagePurpose"] = "APPLICATION"
    add("Go", "Go runtime and standard library", info["go"], "BSD-3-Clause")
    source = add("Source", "argus-connection", info["commit"], "Apache-2.0")
    source["primaryPackagePurpose"] = "SOURCE"
    if not info["preview"] and info.get("run_id"):
        source["downloadLocation"] = (
            "https://github.com/Animus-OSC/argus-connection/archive/" + info["commit"] + ".tar.gz")
    link("DOCUMENT", "DESCRIBES", "Binary")
    link("Binary", "STATIC_LINK", "Go")
    link("Binary", "GENERATED_FROM", "Source")
    for i, (module, (version, license_id)) in enumerate(sorted(MODULES.items())):
        key = "Vendor-" + str(i)
        add(key, module, version, license_id)
        link("Source", "DEPENDS_ON", key)
    return dict(
        spdxVersion="SPDX-2.3", dataLicense="CC0-1.0", SPDXID="SPDXRef-DOCUMENT",
        name="argus-" + info["version"] + "-linux-amd64",
        documentNamespace="https://github.com/Animus-OSC/argus-connection/spdx/" + digest,
        creationInfo=dict(created=info["source_time"], creators=["Tool: argus-release-0.1.0"],
                          comment="UTC source commit time for deterministic regeneration."),
        comment=("Module declarations describe the source, including optional adapters and tests. "
                 "No third-party Go modules may be linked into the CLI. Go runtime and standard "
                 "library are aggregated. No file-level license analysis or vulnerability scan."),
        packages=packages, relationships=links)
