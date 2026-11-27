#!/usr/bin/env bash
# Monta build/layer.zip com as dependências da Lambda (python3.12 x86_64).
set -euo pipefail
cd "$(dirname "$0")"

rm -rf build/python build/layer.zip
mkdir -p build/python

pip install -r ../requirements-lambda.txt \
  --target build/python \
  --platform manylinux2014_x86_64 \
  --python-version 3.12 \
  --implementation cp \
  --only-binary=:all: --upgrade

(cd build && zip -qr layer.zip python)

size_mb=$(( $(stat -c %s build/layer.zip) / 1024 / 1024 ))
echo "build/layer.zip: ${size_mb} MB (limite descompactado do layer: 250 MB)"
if [ "$size_mb" -gt 50 ]; then
  echo "ATENÇÃO: layer acima de 50 MB comprimido — perto do limite de upload direto." >&2
fi
