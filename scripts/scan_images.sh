
#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

REPORT_DIR="$PWD/outputs/security/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$REPORT_DIR"

TIMEFORMAT='Elapsed: %3R seconds'

echo "Security reports: $REPORT_DIR"

# Record source and build configuration.
git rev-parse HEAD > "$REPORT_DIR/git-commit.txt"
git status --short > "$REPORT_DIR/git-status.txt"
git diff --binary HEAD > "$REPORT_DIR/source-changes.patch"

sha256sum Dockerfile pyproject.toml uv.lock \
    > "$REPORT_DIR/build-inputs.sha256"

date -u +"%Y-%m-%dT%H:%M:%SZ" \
    > "$REPORT_DIR/scan-started.txt"

docker scout version > "$REPORT_DIR/scanner-version.txt"

for service in api frontend; do
    IMAGE="payvision-${service}:0.1.0"

    echo
    echo "========================================"
    echo "Scanning: $IMAGE"
    echo "========================================"

    IMAGE_ID="$(docker image inspect \
        --format '{{.Id}}' "$IMAGE")"

    echo "$IMAGE_ID" \
        > "$REPORT_DIR/${service}-image-id.txt"

    docker image inspect "$IMAGE" \
        > "$REPORT_DIR/${service}-metadata.json"

    # Record installed operating system packages.
    docker run --rm \
        --entrypoint dpkg-query \
        "$IMAGE" \
        -W '-f=${Package}\t${Version}\n' \
        > "$REPORT_DIR/${service}-os-packages.txt"

    echo
    echo "[1/2] Generating SBOM"

    {
        time docker scout sbom \
            --format spdx \
            --output "$REPORT_DIR/${service}-sbom.spdx.json" \
            "local://$IMAGE"
    } 2>&1 | tee "$REPORT_DIR/${service}-sbom-timing.log"

    echo
    echo "[2/2] Scanning existing SBOM"

    {
        time docker scout cves \
            --format packages \
            --output "$REPORT_DIR/${service}-cves.txt" \
            "sbom://$REPORT_DIR/${service}-sbom.spdx.json"
    } 2>&1 | tee "$REPORT_DIR/${service}-scan-timing.log"

    # Ensure the image tag did not change during scanning.
    CURRENT_ID="$(docker image inspect \
        --format '{{.Id}}' "$IMAGE")"

    if [[ "$IMAGE_ID" != "$CURRENT_ID" ]]; then
        echo "ERROR: Image changed during scanning."
        exit 1
    fi

    echo
    echo "Completed: $IMAGE"
done

date -u +"%Y-%m-%dT%H:%M:%SZ" \
    > "$REPORT_DIR/scan-completed.txt"

echo
echo "Security evidence collection completed."
echo "Reports: $REPORT_DIR"

ls -lh "$REPORT_DIR"
