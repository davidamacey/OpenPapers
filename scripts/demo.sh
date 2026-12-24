#!/bin/bash
# A demo stack with the public GovDocs1 sample, to see what OpenPapers does with real documents.
#
#   scripts/demo.sh up       build and start it (web http://127.0.0.1:5878; to open it from other
#                            computers, OPENPAPERS_DEMO_LISTEN=0.0.0.0 OPENPAPERS_DEMO_HOST=<LAN address>)
#   scripts/demo.sh load     upload the corpus files (tests/corpus/govdocs1.tsv) as a loader account
#                            and check each ends ready or with a typed refusal (scripts/corpus_e2e.sh)
#   scripts/demo.sh person LOGIN "Shown name"   make your own account (asks for the password)
#   scripts/demo.sh token hearth|opensuite [DIR [FILE]]   a service token, written once to
#                            DIR/FILE (default .claude/work/demo/tokens/<name>; owner-only, never
#                            printed); hearth's is granted every demo person
#   scripts/demo.sh down     stop it and delete its data, store and secrets
#
# docker-compose.yaml + docker-compose.demo.yaml, project openpapers-demo. Layout and old Office
# formats go to Hearth's Docling (on the GPU) and Tika over its network (OPENPAPERS_HEARTH_NETWORK,
# default run_openwebui_oi_net), as in the household's install. Its secrets and store live in .claude/work/demo
# (git-ignored); the household's .env, secrets and data are not read or touched. Ask needs a Claude
# key and is off here: search, the viewer, duplicates, tags and shares work.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Only what is set below reaches the demo stack.
for name in $(compgen -e | grep '^OPENPAPERS_' || true); do
    case "$name" in
        OPENPAPERS_MODELS_DIR | OPENPAPERS_CORPUS_DIR | OPENPAPERS_DEMO_LISTEN | OPENPAPERS_DEMO_HOST | OPENPAPERS_HEARTH_NETWORK) ;;
        *) unset "$name" ;;
    esac
done
unset ORIGIN

work="$root/.claude/work/demo"
export OPENPAPERS_SECRETS_DIR="$work/secrets"
export OPENPAPERS_STORE_DIR="$work/store"
OPENPAPERS_UID="$(id -u)"
OPENPAPERS_GID="$(id -g)"
export OPENPAPERS_UID OPENPAPERS_GID
api=http://127.0.0.1:5879

stack=(docker compose --env-file /dev/null -f docker-compose.yaml -f docker-compose.demo.yaml)

case "${1:-}" in
    up)
        models="${OPENPAPERS_MODELS_DIR:-/mnt/nas/ai/models/opensuite}"
        if [[ ! -d "$models/bge-small-en-v1.5" ]]; then
            echo "demo: no embedding weights in $models: run scripts/fetch_embed_model.sh" >&2
            exit 1
        fi
        if ! docker network inspect "${OPENPAPERS_HEARTH_NETWORK:-run_openwebui_oi_net}" > /dev/null 2>&1; then
            echo "demo: Hearth's network is not up (its Docling and Tika are used)" >&2
            exit 1
        fi
        mkdir -p "$OPENPAPERS_STORE_DIR/staging" "$work/backups"
        [[ -d "$OPENPAPERS_SECRETS_DIR" ]] || scripts/make_secrets.sh > /dev/null
        timeout 3600 "${stack[@]}" build
        timeout 900 "${stack[@]}" up -d --wait --wait-timeout 600
        echo "demo: up at http://${OPENPAPERS_DEMO_HOST:-127.0.0.1}:5878"
        ;;
    load)
        # The loader account's password is made once and kept owner-only beside the demo's
        # secrets (public sample data only), so a later load signs in again; it is never shown.
        keep="$work/loader_password"
        if [[ ! -f "$keep" ]]; then
            (umask 077 && head -c 24 /dev/urandom | base64 | tr -d '/+=' > "$keep")
            if ! printf '%s\n%s\n' "$(< "$keep")" "$(< "$keep")" \
                | timeout 60 "${stack[@]}" exec -T api python scripts/add_person.py loader \
                    --name "Sample loader" --role admin > /dev/null 2>&1; then
                rm -f "$keep"
                echo "demo: the loader account could not be made" >&2
                exit 1
            fi
        fi
        token="$(python3 -c 'import json, sys; print(json.dumps({"login": "loader", "password": open(sys.argv[1]).read().strip()}))' "$keep" \
            | timeout 30 curl -fsS "$api/v1/session" -H 'content-type: application/json' -d @- \
            | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])')"
        # Shared with the household, so every account made with `person` sees them.
        OPENPAPERS_CORPUS_API_URL="$api" OPENPAPERS_CORPUS_TOKEN="$token" \
            OPENPAPERS_CORPUS_VISIBILITY=household scripts/corpus_e2e.sh -v -s
        ;;
    person)
        [[ $# -eq 3 ]] || {
            echo "usage: scripts/demo.sh person LOGIN \"Shown name\"" >&2; exit 2
        }
        "${stack[@]}" exec api python scripts/add_person.py "$2" --name "$3" --role admin
        ;;
    token)
        [[ $# -ge 2 && $# -le 4 ]] || {
            echo "usage: scripts/demo.sh token hearth|opensuite [DIR [FILE]]" >&2; exit 2
        }
        folder="${3:-$work/tokens}" file="${4:-$2}"
        [[ -d "$folder" ]] || install -d -m 700 "$folder"
        # A file left from an earlier demo holds a token that died with that demo's database.
        rm -f "${folder:?}/$file"
        timeout 120 "${stack[@]}" run --rm --no-deps -T \
            -v "$folder:/tokens" api python scripts/make_service_token.py create "$2" \
            --out "/tokens/$file"
        if [[ "$2" == hearth ]]; then
            # The demo's documents are public: the tool may read for every person.
            for person in $(timeout 60 "${stack[@]}" exec -T api python scripts/make_service_token.py \
                people | awk '{print $1}'); do
                timeout 60 "${stack[@]}" exec -T api python scripts/make_service_token.py grant \
                    hearth "$person" > /dev/null
            done
        fi
        echo "demo: token for $2 in $folder/$file"
        ;;
    down)
        timeout 600 "${stack[@]}" down -v --remove-orphans
        rm -rf "$work"
        ;;
    *)
        echo "usage: scripts/demo.sh up|load|person LOGIN NAME|token NAME|down" >&2
        exit 2
        ;;
esac
