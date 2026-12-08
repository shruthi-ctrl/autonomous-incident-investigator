#!/bin/sh
# Build the sandbox image used by validate_patch / run_tests (needs Docker + internet once).
docker build -t acii-sandbox:py "$(dirname "$0")/../sandbox"
