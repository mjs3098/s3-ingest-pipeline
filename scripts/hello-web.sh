#!/bin/sh
# Writes the hello-web landing page to stdout. Runs at image build time.
set -eu

echo "Hello from hello-web"
echo "Alpine version: $(cat /etc/alpine-release)"
echo "Architecture:   $(uname -m)"
