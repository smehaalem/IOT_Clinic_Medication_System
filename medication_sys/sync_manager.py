"""
Connectivity check and offline-queue synchronization for the hybrid data layer.

Used by airtable_api.py:
    sync_manager.has_internet(force=False) -> bool
    sync_manager.sync_pending_changes(cloud_stock_table=..., cloud_history_table=...)
        -> (success_count, failed_or_pending_count)

The queue lives in local_db (table `sync_queue`). airtable_api.py enqueues:
    ADD_MEDICINE              record_id = local_... id,   payload {"fields": {...}}
    UPDATE_MEDICINE_QUANTITY  record_id = medicine id,    payload {"fields": {...}}
    UPDATE_MEDICINE_FIELDS    record_id = medicine id,    payload {"fields": {...}}
    DELETE_MEDICINE           record_id = medicine id,    payload {}
    LOG_TRANSACTION           record_id = local_history id, payload {"fields": {...}}

Operations are replayed oldest first. Operations for one medicine are applied
strictly in order: if one fails, later operations for that medicine wait for
the next sync so an older value can never overwrite a newer one in Airtable.
"""

import socket
import threading
import time

import local_db

try:
    import requests
except Exception:  # requests is a pyairtable dependency; keep this optional
    requests = None


# Airtable API endpoint used for the reachability check.
CHECK_HOST = "api.airtable.com"
CHECK_PORT = 443
CHECK_TIMEOUT_SECONDS = 2.0

# has_internet() is called before nearly every table operation, so the result
# is cached briefly. force=True always performs a fresh check.
ONLINE_CACHE_SECONDS = 15.0
OFFLINE_CACHE_SECONDS = 5.0

# Maximum queue entries processed per sync_pending_changes() call.
BATCH_LIMIT = 100

STOCK_OPERATIONS = {
    "ADD_MEDICINE",
    "UPDATE_MEDICINE_QUANTITY",
    "UPDATE_MEDICINE_FIELDS",
    "DELETE_MEDICINE",
}
HISTORY_OPERATIONS = {"LOG_TRANSACTION"}

_state_lock = threading.Lock()
_sync_lock = threading.Lock()
_last_result = None
_last_checked = 0.0


# =====================================================================
# Connectivity
# =====================================================================
def _probe():
    try:
        with socket.create_connection((CHECK_HOST, CHECK_PORT), timeout=CHECK_TIMEOUT_SECONDS):
            return True
    except OSError:
        return False


def _remember(online):
    global _last_result, _last_checked
    with _state_lock:
        _last_result = bool(online)
        _last_checked = time.monotonic()


def mark_offline():
    """Record that the cloud is unreachable (e.g. after a connection error)."""
    _remember(False)


def has_internet(force=False):
    """Return True when the Airtable API host is reachable."""
    if not force:
        with _state_lock:
            if _last_result is not None:
                ttl = ONLINE_CACHE_SECONDS if _last_result else OFFLINE_CACHE_SECONDS
                if time.monotonic() - _last_checked < ttl:
                    return _last_result

    online = _probe()
    _remember(online)
    return online


# =====================================================================
# Cloud health (passive)
# =====================================================================
# has_internet() only proves the Airtable host is reachable. Airtable can still
# refuse every request (e.g. 429 monthly billing limit, bad token). Polling for
# that would itself burn API quota, so instead we remember the HTTP status of
# the requests the app already makes. Fed by a response hook in airtable_api.
_last_cloud_status = None

# After Airtable answers 429, skip the cloud entirely for a while and work from
# SQLite. Without this every single operation waits through pyairtable's 429
# retries before falling back, which makes the whole app feel frozen.
# The monthly billing limit will not clear soon, so it gets a long pause;
# the ordinary 5 requests/second rate limit clears almost immediately.
BILLING_LIMIT_COOLDOWN_SECONDS = 600.0
RATE_LIMIT_COOLDOWN_SECONDS = 30.0
_cloud_paused_until = 0.0


def record_cloud_response(status_code, body=""):
    global _last_cloud_status, _cloud_paused_until
    with _state_lock:
        _last_cloud_status = status_code
        if status_code == 429:
            pause = (BILLING_LIMIT_COOLDOWN_SECONDS
                     if "BILLING_LIMIT" in str(body or "")
                     else RATE_LIMIT_COOLDOWN_SECONDS)
            _cloud_paused_until = time.monotonic() + pause
        elif status_code is not None and status_code < 400:
            _cloud_paused_until = 0.0


def cloud_paused():
    """True while Airtable is being skipped after a 429."""
    with _state_lock:
        return time.monotonic() < _cloud_paused_until


def cloud_usable(force=False):
    """
    True when cloud calls should be attempted: the Airtable host is reachable
    and we are not in a post-429 pause. Use this (not has_internet) before
    medicine-base Airtable calls.
    """
    if cloud_paused():
        return False
    return has_internet(force=force)


def cloud_status():
    """
    Overall state for the status badge:
    "offline" - Airtable host unreachable
    "limited" - Airtable answered 429 (rate / monthly limit), local data in use
    "error"   - Airtable answered another error (e.g. 401/403/5xx)
    "online"  - reachable and the last Airtable request succeeded (or none yet)
    """
    if not has_internet():
        return "offline"
    with _state_lock:
        status = _last_cloud_status
    if status == 429:
        return "limited"
    if status is not None and status >= 400:
        return "error"
    return "online"


# =====================================================================
# Error helpers
# =====================================================================
def _is_connection_error(error):
    if isinstance(error, (socket.timeout, ConnectionError, OSError)) and not _http_status(error):
        return True
    if requests is not None and isinstance(
        error, (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
    ):
        return True
    return False


def _http_status(error):
    response = getattr(error, "response", None)
    return getattr(response, "status_code", None)


def _record_id(record):
    if hasattr(record, "id"):
        return record.id
    if isinstance(record, dict):
        return record.get("id")
    return None


def _record_fields(record):
    if hasattr(record, "fields"):
        return dict(record.fields or {})
    if isinstance(record, dict):
        return dict(record.get("fields", {}) or {})
    return {}


# =====================================================================
# Operation handlers (each raises on failure)
# =====================================================================
def _sync_add_medicine(op, record_id, cloud_stock_table, id_map):
    fields = dict(op["payload"].get("fields") or {})

    # Keep the latest offline state of this medicine (later offline edits are
    # also queued, but the local copy must not fall back to the original
    # values when the local id is replaced).
    local_record = local_db.get_medicine_record(record_id)

    created = cloud_stock_table.create(fields, typecast=True)
    new_id = _record_id(created)
    if not new_id:
        raise RuntimeError("Airtable create returned no record id")

    merged = _record_fields(created)
    if local_record:
        merged.update(local_record.get("fields", {}))

    # Moves the local row to the real id and rewrites queued operations
    # that still reference the local id.
    local_db.replace_medicine_record_id(record_id, local_db.make_record(new_id, merged))
    id_map[str(record_id)] = str(new_id)

    if local_record is None:
        # The medicine was deleted locally before it was ever synced; keep it
        # hidden locally. The queued DELETE_MEDICINE removes it from Airtable.
        local_db.delete_medicine_record(new_id, dirty=1)


def _sync_update_medicine(op, record_id, cloud_stock_table):
    fields = dict(op["payload"].get("fields") or {})
    # The local copy already contains these values (written when queued), so
    # it is not overwritten with the cloud response here.
    cloud_stock_table.update(record_id, fields, typecast=True)


def _sync_delete_medicine(op, record_id, cloud_stock_table):
    try:
        cloud_stock_table.delete(record_id)
    except Exception as error:
        if _http_status(error) != 404:  # already gone in Airtable = done
            raise
    local_db.delete_medicine_record(record_id, dirty=0)


def _sync_log_transaction(op, cloud_history_table):
    fields = dict(op["payload"].get("fields") or {})
    cloud_history_table.create(fields, typecast=True)


# =====================================================================
# Queue replay
# =====================================================================
def sync_pending_changes(cloud_stock_table=None, cloud_history_table=None):
    """
    Replay queued offline operations to Airtable.

    Returns (success, failed_or_pending):
      success            operations synchronized in this call
      failed_or_pending  operations still waiting in the queue afterwards
    """
    if cloud_stock_table is None and cloud_history_table is None:
        return 0, local_db.pending_count()

    # Called from many table wrappers; never run two replays at once.
    if not _sync_lock.acquire(blocking=False):
        return 0, local_db.pending_count()

    try:
        operations = local_db.get_pending_operations(limit=BATCH_LIMIT)
        if not operations:
            return 0, 0

        if not cloud_usable():
            return 0, local_db.pending_count()

        success = 0
        id_map = {}            # local_... id -> Airtable id (from ADD_MEDICINE)
        blocked_records = set()  # medicines whose earlier operation failed

        for op in operations:
            op_type = str(op.get("operation_type") or "")
            record_id = str(op.get("record_id") or "")
            record_id = id_map.get(record_id, record_id)

            try:
                if op_type in STOCK_OPERATIONS:
                    if cloud_stock_table is None:
                        continue
                    if record_id in blocked_records:
                        continue
                    if op_type != "ADD_MEDICINE" and local_db.is_local_id(record_id):
                        # Its ADD_MEDICINE has not been synchronized yet.
                        blocked_records.add(record_id)
                        continue

                    if op_type == "ADD_MEDICINE":
                        _sync_add_medicine(op, record_id, cloud_stock_table, id_map)
                    elif op_type == "DELETE_MEDICINE":
                        _sync_delete_medicine(op, record_id, cloud_stock_table)
                    else:
                        _sync_update_medicine(op, record_id, cloud_stock_table)

                elif op_type in HISTORY_OPERATIONS:
                    if cloud_history_table is None:
                        continue
                    _sync_log_transaction(op, cloud_history_table)

                else:
                    raise ValueError(f"Unknown sync operation type: {op_type!r}")

                local_db.mark_operation_synced(op["id"])
                success += 1

            except Exception as error:
                local_db.mark_operation_failed(op["id"], f"{type(error).__name__}: {error}")
                if op_type in STOCK_OPERATIONS:
                    blocked_records.add(record_id)
                if _is_connection_error(error):
                    # Connection lost: stop now; everything else stays queued.
                    mark_offline()
                    break

        return success, local_db.pending_count()

    finally:
        _sync_lock.release()
