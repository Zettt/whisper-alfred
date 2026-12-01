#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$SCRIPT_DIR")"
ACTION="${1:-start}"
TARGET="${2:-all}"
MODEL="${CLEANUP_MODEL:-gemma4:e2b}"
export LOCAL_AI_MODEL_ROOT="${LOCAL_AI_MODEL_ROOT:-$HOME/Library/Application Support/Whisper Alfred/Local AI}"

fail() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

[ "$#" -le 2 ] || fail 'Pass one command and an optional service. Use --help for usage.'
case "$ACTION" in
    start|update|stop) ;;
    help|-h|--help)
        printf 'Usage: %s [start|update|stop] [all|transcription|cleanup]\n' "$0"
        printf 'CLEANUP_MODEL selects gemma4:e2b (default) or qwen3.5:4b.\n'
        exit 0
        ;;
    *) fail "Unknown command '$ACTION'. Use --help for usage." ;;
esac
case "$TARGET" in
    all) services=(transcription ollama) ;;
    transcription) services=(transcription) ;;
    cleanup) services=(ollama) ;;
    *) fail "Unknown service '$TARGET'. Choose all, transcription, or cleanup." ;;
esac

command -v docker >/dev/null || fail 'Docker CLI is missing.'
if [ -n "${DOCKER_CONTEXT:-}" ] || [ -z "${DOCKER_HOST:-}" ]; then
    endpoint="$(docker context inspect --format '{{.Endpoints.docker.Host}}')"
else
    endpoint="$DOCKER_HOST"
fi
case "$endpoint" in
    unix://*) ;;
    *) fail "Select a local Docker context with a Unix socket. Current endpoint: $endpoint" ;;
esac
docker info >/dev/null 2>&1 || fail 'Start your local Docker engine and retry.'

compose() {
    docker compose -f "$SCRIPT_DIR/compose.yaml" "$@"
}

if [ "$ACTION" = stop ]; then
    compose stop "${services[@]}"
    exit 0
fi

case "$LOCAL_AI_MODEL_ROOT" in
    /*) ;;
    *) fail 'LOCAL_AI_MODEL_ROOT must be an absolute path.' ;;
esac
if [ "$TARGET" != transcription ]; then
    case "$MODEL" in
        gemma4:e2b|qwen3.5:4b) ;;
        *) fail 'Choose gemma4:e2b or qwen3.5:4b for CLEANUP_MODEL.' ;;
    esac
    command -v python3 >/dev/null || fail 'Python 3 is required to verify cleanup.'
    mkdir -p "$LOCAL_AI_MODEL_ROOT/ollama"
    if [ "$ACTION" = update ]; then
        printf 'Refreshing the Ollama cleanup image...\n'
        compose pull ollama
    fi
fi

if [ "$TARGET" != cleanup ]; then
    mkdir -p "$LOCAL_AI_MODEL_ROOT/parakeet-ultra"
    if [ "$ACTION" = update ]; then
        printf 'Rebuilding the Parakeet Ultra transcription image...\n'
        compose build --pull transcription
    fi
fi

case "$TARGET" in
    all) printf 'Starting transcription and cleanup services...\n' ;;
    *) printf 'Starting local %s...\n' "$TARGET" ;;
esac
if ! compose up --detach --wait --wait-timeout 900 "${services[@]}"; then
    compose logs --tail 25 "${services[@]}" >&2
    fail 'Local AI services did not become ready. Check the Docker output and service logs.'
fi

if [ "$TARGET" != transcription ]; then
    if [ "$ACTION" = update ] || ! compose exec -T ollama ollama show "$MODEL" >/dev/null 2>&1; then
        if [ "$ACTION" = update ]; then
            printf '\nRefreshing cleanup model %s...\n' "$MODEL"
        else
            printf '\nDownloading cleanup model %s...\n' "$MODEL"
        fi
        compose exec -T ollama ollama pull "$MODEL"
    fi

    printf '\nChecking cleanup with %s...\n' "$MODEL"
    if ! PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$ROOT/workflow/runtime" CLEANUP_PROVIDER=local CLEANUP_MODEL="$MODEL" \
        LOCAL_CLEANUP_ENDPOINT=http://127.0.0.1:11434/v1/chat/completions \
        CLEANUP_SYSTEM_PROMPT= python3 -c 'from providers import polish; polish("The meeting starts at nine.")'; then
        compose logs --tail 12 ollama >&2
        fail "Ollama did not return a cleaned transcript with $MODEL. Check the service logs above."
    fi
fi

printf '\nLocal AI is ready. Select Local in Alfred for each service below.\n'

if [ "$TARGET" != cleanup ]; then
    printf '\nTranscription\n'
    printf '  %-20s %s\n' \
        'Model' 'Parakeet Ultra (INT8)' \
        'Local Transcribe URL' 'http://127.0.0.1:8080/v1/audio/transcriptions' \
        'Model folder' "$LOCAL_AI_MODEL_ROOT/parakeet-ultra"
    if [ "$ACTION" = update ]; then
        revision="$(compose exec -T transcription python -c 'from transcription import MODEL_REVISION; print(MODEL_REVISION)')"
        image="$(compose images -q transcription)"
        printf '  %-20s %s\n' 'Model revision' "$revision" 'Docker image ID' "$image"
    fi
fi

if [ "$TARGET" != transcription ]; then
    printf '\nCleanup\n'
    printf '  %-20s %s\n' \
        'Cleanup Model' "$MODEL" \
        'Local Cleanup URL' 'http://127.0.0.1:11434/v1/chat/completions' \
        'Model folder' "$LOCAL_AI_MODEL_ROOT/ollama"
    if [ "$ACTION" = update ]; then
        version="$(compose exec -T ollama ollama --version)"
        image="$(compose images -q ollama)"
        printf '  %-20s %s\n' 'Server version' "$version" 'Docker image ID' "$image"
        printf '\nInstalled cleanup models\n'
        compose exec -T ollama ollama list
    fi
fi
