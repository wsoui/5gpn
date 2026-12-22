#!/usr/bin/env bash
# Sourced installer integration only. No generic command/executable parameter.
# The independent check client is a REQUIRED core contract, not shipped here.

fivegpn_config_check() { # <candidate-file> <pinned-core-file>
    local candidate="$1" core="$2" revision build receipt
    [[ -f "$candidate" && ! -L "$candidate" && -f "$core" && ! -L "$core" ]] || return 1
    revision="$(sha256sum -- "$candidate" | awk '{print $1}')" || return 1
    build="$(sha256sum -- "$core" | awk '{print $1}')" || return 1
    [[ "$revision" =~ ^[0-9a-f]{64}$ && "$build" =~ ^[0-9a-f]{64}$ ]] || return 1
    # Fixed program and identity, clean environment; candidate is data on stdin.
    # This client MUST use the independently sandboxed validator, never -t,
    # fork a caller-specified binary, apply, save or fetch providers.
    if ! receipt="$(/usr/sbin/runuser -u fivegpn -- /usr/bin/env -i \
        PATH=/usr/bin:/bin HOME=/nonexistent \
        /opt/5gpn/bin/5gpn-config-check validate \
        --revision "$revision" --core-sha256 "$build" 7>&- 8>&- 9>&- < "$candidate")"; then
        err "Independent config validation unavailable/rejected; no root parser fallback. Required: fixed 5gpn-config-check v1 client and isolated validator."
        return 1
    fi
    printf '%s' "$receipt" | jq -e --arg revision "$revision" --arg build "$build" '
        type == "object" and .version == 1 and .accepted == true
        and .revision == $revision and .core_sha256 == $build
        and .scope == "full"
        and .compatibility_complete == true' >/dev/null || {
        err "Independent config validation returned an unbound/incomplete receipt."; return 1;
    }
    [[ "$(sha256sum -- "$candidate" | awk '{print $1}')" == "$revision" \
       && "$(sha256sum -- "$core" | awk '{print $1}')" == "$build" ]] || {
        err "Config or pinned Core changed during validation."; return 1;
    }
}

fivegpn_nodes_client() {
    # Supported core CLI is fixed and typed. Do not invent socket/path or
    # executable overrides, and never fall back to the legacy root Store.
    [[ "$#" -ge 1 ]] || return 1
    case "$1" in
        list|delete) [[ "$#" -ge 1 ]] || return 1 ;;
        import) [[ "$#" -ge 1 ]] || return 1 ;;
        update)
            [[ "$#" -eq 5 && "$2" == --revision && "$3" =~ ^[0-9a-f]{64}$ \
               && "$4" == --name && -n "$5" ]] || {
                err "Managed update requires --revision NODE64 --name NAME and node YAML on stdin."; return 1;
            }
            ;;
        fallback-get) [[ "$#" -eq 1 ]] || { err "Fallback get accepts no arguments."; return 1; } ;;
        fallback-set)
            [[ "$#" -eq 5 && "$2" == --revision && "$3" =~ ^[0-9a-f]{32}$ \
               && "$4" == --group && -n "$5" ]] || {
                err "Managed fallback set requires --revision FALLBACK32 --group LEAF."; return 1;
            }
            ;;
        *) err "Unsupported managed node CLI operation."; return 1 ;;
    esac
    [[ "$MIHOMO_BIN" == /opt/5gpn/bin/5gpn-mihomo \
       && "$MIHOMO_DIR" == /etc/5gpn/mihomo ]] || {
        err "Node broker client requires the fixed managed installation."; return 1;
    }
    local argument
    for argument in "$@"; do
        case "$argument" in --config|--config=*) err "Managed CLI cannot select an operator path."; return 1 ;; esac
    done
    /usr/sbin/runuser -u fivegpn -- /usr/bin/env -i \
        PATH=/usr/bin:/bin HOME=/nonexistent \
        /opt/5gpn/bin/5gpn-mihomo 5gpn-nodes "$@" 7>&- 8>&- 9>&-
}

fivegpn_fallback_get() {
    [[ "$MIHOMO_BIN" == /opt/5gpn/bin/5gpn-mihomo \
       && "$MIHOMO_DIR" == /etc/5gpn/mihomo ]] || {
        err "Fallback broker client requires the fixed managed installation."; return 1;
    }
    [[ "$#" == 0 ]] || { err "Fallback get accepts no positional arguments."; return 1; }
    /usr/sbin/runuser -u fivegpn -- /usr/bin/env -i \
        PATH=/usr/bin:/bin HOME=/nonexistent \
        /opt/5gpn/bin/5gpn-mihomo 5gpn-nodes fallback-get 7>&- 8>&- 9>&-
}

fivegpn_fallback_set() {
    local revision="$1" group="$2"
    [[ "$MIHOMO_BIN" == /opt/5gpn/bin/5gpn-mihomo \
       && "$MIHOMO_DIR" == /etc/5gpn/mihomo ]] || {
        err "Fallback broker client requires the fixed managed installation."; return 1;
    }
    [[ "$#" == 2 && "$revision" =~ ^[0-9a-f]{32}$ && -n "$group" ]] || {
        err "Fallback set requires a 32-hex revision and one leaf name."; return 1;
    }
    /usr/sbin/runuser -u fivegpn -- /usr/bin/env -i \
        PATH=/usr/bin:/bin HOME=/nonexistent \
        /opt/5gpn/bin/5gpn-mihomo 5gpn-nodes fallback-set \
        --revision "$revision" --group "$group" 7>&- 8>&- 9>&-
}

fivegpn_fallback_receipt_is_saved() {
    printf '%s' "$1" | jq -e '
        type == "object" and .save == "saved"
        and (.saved_revision | type == "string" and test("^[0-9a-f]{64}$"))
        and .revision == (.saved_revision[0:32])' >/dev/null
}

fivegpn_node_receipt_is_saved() {
    printf '%s' "$1" | jq -e '
        type == "object" and .save == "saved"
        and (.saved_revision | type == "string" and test("^[0-9a-f]{64}$"))
        and .revision == .saved_revision' >/dev/null
}

fivegpn_node_save_unconfirmed() {
    # Deliberately no retry, reload, restart or rollback here, including when a
    # CLI exit is nonzero after a durable save but its projection read failed.
    if [[ -n "${1:-}" ]]; then
        # Only bounded public receipt metadata; never echo node content/errors.
        printf '%s' "$1" | jq -c '{save,request_id,baseline_revision,candidate_revision,saved_revision}
            | with_entries(select(.value | type == "string" and length <= 128))' >&2 || true
    fi
    err "Node save/live state is not confirmed. Read the current broker revision and reconcile the receipt before deliberate retry; no automatic replay/reload/restart."
}
