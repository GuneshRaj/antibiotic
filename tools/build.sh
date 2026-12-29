#!/bin/sh
# Builds the abx command into ./bin/abx.
set -eu
cd "$(dirname "$0")/.."
blood run tools/embed.blood
mkdir -p bin
blood build abx_cli.main -o bin/abx
