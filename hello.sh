#!/bin/sh
echo "Hello from my first Docker image!"
echo "Alpine version: $(cat /etc/alpine-release)"
echo "Architecture:   $(uname -m)"
