#!/bin/zsh
set -eu
cd "${0:A:h:h}"
./scripts/package.sh
exec python3 -m unittest discover -s test "$@"
