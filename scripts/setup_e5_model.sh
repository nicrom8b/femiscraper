#!/usr/bin/env bash
set -euo pipefail

# Descarga intfloat/multilingual-e5-base vía curl y arma localmente el layout
# que espera sentence-transformers.
#
# Necesario porque huggingface_hub (requests/httpx) queda bloqueado por el
# proxy de red (403 con página de bloqueo tipo
# Netskope), mientras que curl sí pasa sin problema. Se usa para los tests
# marcados @pytest.mark.slow en tests/rag/test_integration.py.

MODEL_DIR="${1:-/tmp/multilingual-e5-base}"
BASE_URL="https://huggingface.co/intfloat/multilingual-e5-base/resolve/main"

FILES=(
    "config.json"
    "model.safetensors"
    "modules.json"
    "sentence_bert_config.json"
    "sentencepiece.bpe.model"
    "special_tokens_map.json"
    "tokenizer.json"
    "tokenizer_config.json"
    "1_Pooling/config.json"
)

mkdir -p "$MODEL_DIR/1_Pooling"

for f in "${FILES[@]}"; do
    dest="$MODEL_DIR/$f"
    if [[ -s "$dest" ]]; then
        echo "OK (ya existe): $f"
        continue
    fi
    echo "Descargando: $f"
    curl -sfL -o "$dest" "$BASE_URL/$f"
done

# El peso de model.safetensors debe rondar ~1.1GB; si quedó truncado, algo falló.
SIZE=$(stat -f%z "$MODEL_DIR/model.safetensors" 2>/dev/null || stat -c%s "$MODEL_DIR/model.safetensors")
if [[ "$SIZE" -lt 1000000000 ]]; then
    echo "ERROR: model.safetensors quedó incompleto (${SIZE} bytes). Borrá $MODEL_DIR y reintentá."
    exit 1
fi

echo "Modelo listo en: $MODEL_DIR"
