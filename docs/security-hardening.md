
# PayVision — Container Security and Supply Chain

## 1. Overview

PayVision applies defence-in-depth principles to its container
architecture, software supply chain and CI pipeline.

The objective is to reduce unnecessary runtime dependencies,
identify known vulnerabilities, enforce security checks and
maintain traceable release evidence.

This document records the security hardening work completed
on 2 December 2026.

## 2. Threat Model

| Threat | Mitigation |
|---|---|
| Malicious image uploads | File type, size and pixel limits |
| Resource exhaustion | Bounded uploads, inference admission control and serialized inference |
| Model artifact tampering | SHA-256 adapter verification and pinned model revision |
| Vulnerable dependencies | Locked dependencies, dependency auditing and container scanning |
| Container privilege escalation | Non-root execution, dropped capabilities and no-new-privileges |
| Credential exposure | GitHub Actions secrets and restricted token permissions |
| Sensitive information in logs | Structured operational logging without receipt contents |
| Unverified financial predictions | Candidate/review-required decisions and human verification |

## 3. Container Hardening

The original Debian 12 slim runtime was migrated to
Debian 13.8 slim.

Implemented controls:

- Digest-pinned base and build-tool images.
- Python 3.12.16.
- Locked application dependencies managed by uv.
- Separate dependency build and runtime stages.
- Removal of uv, uvx and pip from application runtimes.
- Non-root execution using UID and GID 10001.
- CPU-only PyTorch inference environment.
- Separation of inference and frontend dependencies.
- Dropped Linux capabilities in local Compose and CI checks.
- No-new-privileges in local Compose and CI checks.
- Read-only model adapter mount in local Compose.
- Model artifact integrity verification.
- Separate API and frontend health checks.

The operating system package upgrade step uses the package
versions available at build time. Therefore, the complete
build is not guaranteed to be byte-for-byte reproducible.

## 4. Security Assessment Results

Scanner: Docker Scout 1.28.0.

Assessment date: 2 December 2026.

| Metric | Baseline | Hardened |
|---|---:|---:|
| Distinct vulnerability IDs per image | 99 | 29 |
| Package-level findings per image | 112 | 29 |
| Critical findings | 0 | 0 |
| High findings | 11 | 0 |
| Medium findings | 13 | 1 |
| Low findings | 46 | 27 |
| Unspecified findings | 42 | 1 |
| Affected package entries | 37 | 13 |

The reported reduction in distinct vulnerability IDs was
approximately 70.7%.

The baseline assessment used direct image scanning, while the
hardened assessment used exported SPDX SBOMs.

Consequently, these results represent observed scanner
findings rather than a strictly controlled comparison.

Expected application dependencies were verified in both
hardened SBOMs.

The local critical/high severity security gates returned
exit code zero for both images.

## 5. Container Size Improvements

| Image | Baseline disk usage | Hardened disk usage |
|---|---:|---:|
| API | 1.95 GB | 1.87 GB |
| Frontend | 903 MB | 831 MB |

| Image | Baseline content size | Hardened content size |
|---|---:|---:|
| API | 423 MB | 403 MB |
| Frontend | 213 MB | 193 MB |

## 6. SBOM and Security Evidence

Software Bills of Materials are generated in SPDX 2.3 format.

| Image | SPDX package entries |
|---|---:|
| API | 239 |
| Frontend | 228 |

The local security evidence collection script is:

    scripts/scan_images.sh

It records:

- Git commit and working tree status.
- Tracked source changes.
- Build configuration checksums.
- Container image identities and metadata.
- Installed operating system package versions.
- SPDX SBOMs.
- Vulnerability reports.
- Scanner version and execution timings.

Security evidence is stored locally under:

    outputs/security/

Evidence must be associated with the exact assessed image.
An existing SBOM must not be used to approve a different image.

Container SBOMs do not provide a complete inventory of
separately mounted or downloaded model artifacts.

## 7. Security Scanning Performance

| Operation | API | Frontend |
|---|---:|---:|
| SBOM generation | 174.778s | 66.403s |
| SBOM vulnerability lookup | 2.214s | 2.064s |

Total evidence collection duration: 248.457 seconds.

The primary bottleneck was image inventory generation.

Existing SBOMs can be reused for vulnerability reassessment
when the associated image has not changed.

This avoids unnecessary repeated image indexing.

## 8. Residual Risk Register

| Risk | Severity | Status |
|---|---|---|
| GNU tar: CVE-2025-45582 | Medium | Exposure assessment required |
| OpenSSL: CVE-2026-120666 | Unspecified | Further advisory assessment required |
| Remaining Debian findings | Low (27) | Monitor and periodically review |

No fixed versions were reported for these findings by the
scanner at the time of assessment.

PayVision accepts PNG and JPEG images rather than
user-supplied TAR archives. Direct exposure to the reported
tar extraction issue appears limited, but reachability has
not been conclusively established.

The impact of the unspecified OpenSSL finding has not been
independently established. Unspecified severity must not
be interpreted as low severity.

Residual risks have not been formally approved for public
production deployment.

## 9. Release Security Policy

| Condition | Required action |
|---|---|
| Critical vulnerability | Block release |
| High vulnerability | Block release |
| Medium vulnerability with available fix | Remediate or document approved deferral |
| Medium vulnerability without available fix | Assess exposure and document mitigations |
| Low vulnerability | Track and periodically review |
| Unspecified severity | Require manual assessment |
| Scanner execution failure | Fail security check |
| Missing or mismatched security evidence | Fail evidence validation |
| Model integrity verification failure | Block release |

Automated severity gates are not a substitute for manual
risk assessment.

## 10. Continuous Integration

The container CI workflow is located at:

    .github/workflows/container-ci.yml

The workflow includes:

- Docker Compose configuration validation.
- API and frontend image builds.
- Python runtime version validation.
- Non-root execution validation.
- PyTorch CPU compatibility checks.
- Runtime build-tool exclusion checks.
- Frontend ML dependency exclusion checks.
- Application import validation.
- Critical/high vulnerability security gates on trusted
  main-branch runs.

GitHub Actions references are pinned to commit SHAs.

Docker Hub credentials are stored as GitHub Actions secrets.
The access token uses read-only permissions and requires
rotation before expiration.

Remote execution of the updated security gates must be
verified before marking the workflow operational.

## 11. Known Limitations

- Vulnerability scanning cannot establish the absence of
  all security vulnerabilities.
- SBOM coverage checks do not prove inventory completeness.
- CI runtime checks do not currently execute full model
  inference.
- Deployment-specific authentication, authorization and
  network controls require separate validation.
- Release security evidence must correspond to the actual
  deployed image and model artifacts.
- Residual vulnerability assessment remains open.
- The project has not undergone independent penetration
  testing or formal compliance assessment.

PayVision is a portfolio and research implementation.
It must not be represented as PCI DSS certified or approved
for processing real payment card information.


## 12. Self-Contained Model Release Security

The PayVision v1 deployment image was assessed on
2 December 2026 after successful network-isolated
inference validation.

The release image reported zero critical and zero high
vulnerabilities. The critical/high security gate passed.

The remaining 29 findings consisted of one medium,
27 low and one unspecified-severity finding.

### Residual Risk Review

| Finding | Preliminary exposure assessment | Proposed treatment |
|---|---|---|
| CVE-2025-45582 (GNU Tar) | No direct archive extraction operations identified in first-party inference code. | Document and monitor upstream updates. |
| CVE-2026-120666 (OpenSSL) | No direct AES-SIV operations identified in first-party inference code. | Monitor vendor and Debian remediation. |
| Remaining low findings | No fixed package versions reported by the scanner at assessment time. | Track and reassess periodically. |

The first-party source inspection included searches for
tarfile, extractall, unpack_archive, AES-SIV and relevant
OpenSSL encryption/decryption operations.

No matching operations were identified in the
application or frontend source.

This inspection does not establish that transitive
dependencies are unaffected.

### Release Decision

The image passed the local critical/high vulnerability
gate and is eligible for further deployment preparation.

External deployment remains subject to residual risk
review, licensing review and cloud security validation.

The local image assessment does not automatically apply
to future rebuilt images.

See [Model Release Engineering](model-release.md)
for the release identity, deployment configuration,
validation results and remaining limitations.
