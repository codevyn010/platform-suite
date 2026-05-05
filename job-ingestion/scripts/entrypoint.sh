#!/bin/sh
# Cloud Run Job: runs once and exits (no internal scheduling)
set -e

echo "Python: $(python --version)"
echo "Chrome: $(google-chrome --version 2>/dev/null || chromium --version 2>/dev/null || echo 'not found')"
echo "TARGET_COUNTRY: ${TARGET_COUNTRY:-all}"

exec python main.py
