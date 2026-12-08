import json
import os
import threading
import re
import sqlite3
from datetime import datetime

from werkzeug.security import generate_password_hash

from pnl.config import DATA_FILE, DB_FILE, PROJECTS_DIR, SETTINGS_FILE, USERS_FILE, VERSIONS_DIR
from pnl.utils.logger import get_logger

try:
    import psycopg
    from psycopg.rows import dict_row
except Exception:  # pragma: no cover - optional dependency in local dev
    psycopg = None
    dict_row = None

log = get_logger(__name__)

_DB_READY = False
_DATABASE_URL = (os.environ.get('DATABASE_URL') or '').strip()
_USE_POSTGRES = _DATABASE_URL.startswith('postgres://') or _DATABASE_URL.startswith('postgresql://')


def safe_filename(name: str) -> str:
    return re.sub(r'[^a-zA-Z0-9_\-]', '_', name.strip())


def _read_json_file(path: str, default):
    if not os.path.exists(path):
        return default
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _json_dumps(value) -> str:
    return json.dumps(value, indent=2)


def _json_loads(value: str | None, default):
    if not value:
        return default
    return json.loads(value)


def _to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _as_db_url(url: str) -> str:
    if url.startswith('postgres://'):
        return 'postgresql://' + url[len('postgres://'):]
    return url


def _sql(sql: str) -> str:
    if not _USE_POSTGRES:
        return sql
    return sql.replace('?', '%s')


_POOL = None
_POOL_LOCK = threading.Lock()


def _pool():
    """One pool of open Postgres connections per process. Opening a new connection to Neon
    (TLS + sign-in) costs several round trips; reusing one costs none."""
    global _POOL
    if _POOL is None:
        with _POOL_LOCK:            # two threads starting together must share one pool
            if _POOL is None:
                from psycopg_pool import ConnectionPool
                _POOL = ConnectionPool(
                    _as_db_url(_DATABASE_URL),
                    min_size=1,
                    max_size=int(os.environ.get('PNL_DB_POOL_MAX', '10')),
                    max_idle=240,                      # Neon drops idle connections; recycle before it does
                    kwargs={'row_factory': dict_row,
                            'prepare_threshold': None},  # Neon's pooler (PgBouncer) can't keep prepared statements
                    check=ConnectionPool.check_connection,
                    open=True,
                )
    return _POOL


def _connect():
    """A connection to use in `with _connect() as conn:`. On Postgres it comes from the pool and
    goes back when the block ends (committed on success, rolled back on an error)."""
    if _USE_POSTGRES:
        if psycopg is None:
            raise RuntimeError("Postgres mode requested but psycopg is not installed")
        return _pool().connection()

    os.makedirs(os.path.dirname(DB_FILE), exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def _execute(conn, sql: str, params=()):
    return conn.execute(_sql(sql), params)


def _set_state(conn: sqlite3.Connection, key: str, payload) -> None:
    _execute(
        conn,
        """
        INSERT INTO app_state(key, json_value, updated_at)
        VALUES (?, ?, ?)
        ON CONFLICT(key) DO UPDATE SET
            json_value=excluded.json_value,
            updated_at=excluded.updated_at
        """,
        (key, _json_dumps(payload), datetime.now().isoformat(timespec='seconds')),
    )


def _get_state(conn: sqlite3.Connection, key: str, default):
    row = _execute(conn, "SELECT json_value FROM app_state WHERE key = ?", (key,)).fetchone()
    return _json_loads(row['json_value'], default) if row else default


def _merge_global_settings(data: dict, settings: dict) -> dict:
    merged = dict(data)
    if settings.get('rate_card'):
        merged['rate_card'] = settings['rate_card']
    if settings.get('role_catalog'):
        merged['role_catalog'] = settings['role_catalog']
    if settings.get('business_units'):
        merged['business_units'] = settings['business_units']
    return merged


def _create_schema(conn: sqlite3.Connection) -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS app_state (
            key TEXT PRIMARY KEY,
            json_value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password TEXT NOT NULL,
            role TEXT NOT NULL,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS projects (
            pid TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            customer TEXT,
            location TEXT,
            duration TEXT,
            proposal_date TEXT,
            saved_at TEXT,
            saved_by TEXT,
            folder TEXT DEFAULT '',
            payload TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS project_versions (
            pid TEXT NOT NULL,
            vid TEXT NOT NULL,
            saved_at TEXT,
            saved_by TEXT,
            label TEXT DEFAULT '',
            payload TEXT NOT NULL,
            PRIMARY KEY (pid, vid)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS funnel_entries (
            id TEXT PRIMARY KEY,
            record_id TEXT,
            reporting_manager TEXT,
            opportunity_owner TEXT,
            region TEXT,
            account_name TEXT,
            description TEXT,
            opportunity_name TEXT,
            closing_month TEXT,
            ageing_days TEXT,
            stage TEXT,
            fq TEXT,
            final_product TEXT,
            created_time TEXT,
            net_forecasting TEXT,
            otc_usd_k REAL,
            tcv_usd REAL,
            mrc_usd_k REAL,
            acv_usd_k REAL,
            updates TEXT,
            extra_fields TEXT,
            saved_at TEXT,
            saved_by TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS order_bookings (
            id TEXT PRIMARY KEY,
            booking_type TEXT NOT NULL,
            opf_number TEXT,
            opf_date TEXT,
            cdd TEXT,
            bu TEXT,
            customer_name TEXT,
            otc REAL,
            mrc REAL,
            billed_pct REAL,
            milestones TEXT,
            c4c_invoice_raised REAL,
            c4c_amount_received REAL,
            c4c_pending_billing REAL,
            ax_invoice_raised REAL,
            ax_amount_received REAL,
            ax_pending_collection REAL,
            updates TEXT,
            billing_team_comments TEXT,
            pmo TEXT,
            extra_fields TEXT,
            saved_at TEXT,
            saved_by TEXT
        )
        """,
    ]
    for statement in statements:
        _execute(conn, statement)

    if not _USE_POSTGRES:
        # Add new columns to existing SQLite databases that predate this schema
        existing_ob = {row['name'] for row in conn.execute("PRAGMA table_info(order_bookings)").fetchall()}
        for col, col_type in [('billing_team_comments', 'TEXT'), ('pmo', 'TEXT')]:
            if col not in existing_ob:
                conn.execute(f"ALTER TABLE order_bookings ADD COLUMN {col} {col_type}")

        existing_proj = {row['name'] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
        if 'folder' not in existing_proj:
            conn.execute("ALTER TABLE projects ADD COLUMN folder TEXT DEFAULT ''")

        existing_ver = {row['name'] for row in conn.execute("PRAGMA table_info(project_versions)").fetchall()}
        if 'label' not in existing_ver:
            conn.execute("ALTER TABLE project_versions ADD COLUMN label TEXT DEFAULT ''")

        # Mirror of pnl/migrations/0001 for the SQLite test/dev path (Postgres uses scripts/migrate.py)
        existing_proj = {row['name'] for row in conn.execute("PRAGMA table_info(projects)").fetchall()}
        for col in ('archived_at', 'archived_by'):
            if col not in existing_proj:
                conn.execute(f"ALTER TABLE projects ADD COLUMN {col} TEXT")
        existing_users = {row['name'] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        for col, ddl in (('active', 'INTEGER NOT NULL DEFAULT 1'), ('must_change_password', 'INTEGER NOT NULL DEFAULT 0'),
                         ('deactivated_at', 'TEXT'), ('deactivated_by', 'TEXT')):
            if col not in existing_users:
                conn.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS user_pref (
                username TEXT NOT NULL, pref_key TEXT NOT NULL, value TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (username, pref_key))
        """)

    conn.commit()


def _migrate_json_files(conn: sqlite3.Connection) -> None:
    has_state = _execute(conn, "SELECT COUNT(*) AS c FROM app_state").fetchone()['c'] > 0
    has_users = _execute(conn, "SELECT COUNT(*) AS c FROM users").fetchone()['c'] > 0
    has_projects = _execute(conn, "SELECT COUNT(*) AS c FROM projects").fetchone()['c'] > 0
    has_versions = _execute(conn, "SELECT COUNT(*) AS c FROM project_versions").fetchone()['c'] > 0

    if not has_state:
        settings = _read_json_file(SETTINGS_FILE, {})
        working_data = _read_json_file(DATA_FILE, {})
        if settings:
            _set_state(conn, 'global_settings', settings)
        else:
            _set_state(conn, 'global_settings', {})
        if working_data:
            _set_state(conn, 'working_data', working_data)
        else:
            _set_state(conn, 'working_data', {})

    if not has_users:
        users = _read_json_file(USERS_FILE, {})
        for username, user in users.items():
            _execute(
                conn,
                """
                INSERT INTO users(username, password, role, name, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    password=excluded.password,
                    role=excluded.role,
                    name=excluded.name,
                    created_at=excluded.created_at
                """,
                (
                    username,
                    user.get('password', ''),
                    user.get('role', 'user'),
                    user.get('name', username),
                    user.get('created_at', ''),
                ),
            )

    if not has_projects and os.path.exists(PROJECTS_DIR):
        for fname in sorted(os.listdir(PROJECTS_DIR)):
            if not fname.endswith('.json'):
                continue
            payload = _read_json_file(os.path.join(PROJECTS_DIR, fname), {})
            meta = payload.get('_meta', {})
            project = payload.get('project', {})
            pid = meta.get('id') or fname[:-5]
            _execute(
                conn,
                """
                INSERT INTO projects(
                    pid, name, customer, location, duration, proposal_date, saved_at, saved_by, payload
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(pid) DO UPDATE SET
                    name=excluded.name,
                    customer=excluded.customer,
                    location=excluded.location,
                    duration=excluded.duration,
                    proposal_date=excluded.proposal_date,
                    saved_at=excluded.saved_at,
                    saved_by=excluded.saved_by,
                    payload=excluded.payload
                """,
                (
                    pid,
                    meta.get('name', pid),
                    project.get('customer', ''),
                    project.get('location', ''),
                    str(project.get('duration_months', '')),
                    project.get('proposal_date', ''),
                    meta.get('saved_at', ''),
                    meta.get('saved_by', ''),
                    _json_dumps(payload),
                ),
            )

    if not has_versions and os.path.exists(VERSIONS_DIR):
        for pid in os.listdir(VERSIONS_DIR):
            vdir = os.path.join(VERSIONS_DIR, pid)
            if not os.path.isdir(vdir):
                continue
            for fname in sorted(os.listdir(vdir)):
                if not fname.endswith('.json'):
                    continue
                payload = _read_json_file(os.path.join(vdir, fname), {})
                meta = payload.get('_meta', {})
                vid = fname[:-5]
                _execute(
                    conn,
                    """
                    INSERT INTO project_versions(pid, vid, saved_at, saved_by, payload)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(pid, vid) DO UPDATE SET
                        saved_at=excluded.saved_at,
                        saved_by=excluded.saved_by,
                        payload=excluded.payload
                    """,
                    (
                        pid,
                        vid,
                        meta.get('saved_at', ''),
                        meta.get('saved_by', ''),
                        _json_dumps(payload),
                    ),
                )

    conn.commit()


_FEATURES: dict | None = None


def _features() -> dict:
    """Which redesign migrations this database has. Code checks this instead of assuming,
    so a deploy that runs before its migration keeps working (without the new feature)."""
    global _FEATURES
    if _FEATURES is None:
        _ensure_db()
        with _connect() as conn:
            if _USE_POSTGRES:
                def cols_of(table):
                    return {r['column_name'] for r in conn.execute(
                        "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s",
                        (table,)).fetchall()}
                tables = {r['table_name'] for r in conn.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema='public'").fetchall()}
            else:
                def cols_of(table):
                    return {r['name'] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()}
                tables = {r['name'] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            cols, ucols = cols_of('projects'), cols_of('users')
        _FEATURES = {'archive': 'archived_at' in cols, 'prefs': 'user_pref' in tables,
                     'rate_cards': _USE_POSTGRES and 'rate_card' in tables,
                     'user_status': 'active' in ucols}
    return _FEATURES


class FeatureUnavailable(RuntimeError):
    """The database hasn't had the migration this feature needs."""


def _ensure_db() -> None:
    global _DB_READY
    if _DB_READY:
        return
    with _connect() as conn:
        _create_schema(conn)
        _migrate_json_files(conn)
    _DB_READY = True


def _frozen_settings_keys() -> tuple:
    """Settings now kept in the rate-card tables. app_state.global_settings keeps its copy
    of them unchanged as a frozen backup (design/DEPRECATED.md)."""
    return ('rate_card', 'role_catalog') if _features()['rate_cards'] else ()


_SETTINGS_CACHE = {'value': None, 'at': 0.0}
SETTINGS_TTL = 60.0


def invalidate_settings_cache() -> None:
    """Call after anything that changes rates, roles, categories or business units."""
    _SETTINGS_CACHE['value'] = None


def load_global_settings() -> dict:
    """Shared settings (rate card, role catalog, business units). Read on nearly every page,
    so kept in memory for up to a minute and dropped whenever this process changes them."""
    import copy
    import time as _time
    cached = _SETTINGS_CACHE['value']
    if cached is not None and _time.monotonic() - _SETTINGS_CACHE['at'] < SETTINGS_TTL:
        return copy.deepcopy(cached)
    _ensure_db()
    with _connect() as conn:
        settings = _get_state(conn, 'global_settings', {})
    if _features()['rate_cards']:
        from pnl import rates
        version, card = rates.published_card_payload()
        settings = dict(settings, rate_card=card, role_catalog=rates.catalog_as_settings(), rate_card_version=version)
    _SETTINGS_CACHE.update(value=copy.deepcopy(settings), at=_time.monotonic())
    return settings


def save_global_settings(settings: dict):
    _ensure_db()
    frozen = _frozen_settings_keys()
    with _connect() as conn:
        current = _get_state(conn, 'global_settings', {})
        merged = dict(current)
        merged.update({k: v for k, v in settings.items() if k not in frozen and k != 'rate_card_version'})
        _set_state(conn, 'global_settings', merged)
        conn.commit()
    invalidate_settings_cache()
    log.info("Settings saved")


def load_working_data() -> dict:
    _ensure_db()
    with _connect() as conn:
        data = _get_state(conn, 'working_data', {})
    settings = load_global_settings()
    merged = _merge_global_settings(data, settings)
    if settings.get('rate_card_version'):
        merged['rate_card_version'] = settings['rate_card_version']
    return merged


def save_working_data(data: dict):
    _ensure_db()
    with _connect() as conn:
        _set_state(conn, 'working_data', data)
        settings = _get_state(conn, 'global_settings', {})
        frozen = _frozen_settings_keys()
        if data.get('rate_card') and 'rate_card' not in frozen:
            settings['rate_card'] = data['rate_card']
        if data.get('role_catalog') and 'role_catalog' not in frozen:
            settings['role_catalog'] = data['role_catalog']
        if data.get('business_units'):
            settings['business_units'] = data['business_units']
        _set_state(conn, 'global_settings', settings)
        conn.commit()
    invalidate_settings_cache()
    log.info("Working data saved")


def merge_settings(data: dict) -> dict:
    """Settings a project needs in the editor.

    With versioned rate cards a saved project keeps the rate card stored in it, so its
    numbers never move by themselves (Phase 5 decision 3). Only the role catalog and
    business units come from the shared settings. Without them, the old behaviour.
    """
    settings = load_global_settings()
    if not _features()['rate_cards']:
        return _merge_global_settings(data, settings)
    merged = dict(data)
    if settings.get('role_catalog'):
        merged['role_catalog'] = settings['role_catalog']
    if settings.get('business_units'):
        merged['business_units'] = settings['business_units']
    if not merged.get('rate_card'):
        merged['rate_card'] = settings.get('rate_card', [])
        merged['rate_card_version'] = settings.get('rate_card_version')
    if not merged.get('rate_card_version'):
        pid = (data.get('_meta') or {}).get('id')
        if pid:
            with _connect() as conn:
                row = _execute(conn, "SELECT rc.version FROM projects p JOIN rate_card rc ON rc.id = p.rate_card_id WHERE p.pid = ?",
                               (pid,)).fetchone()
            if row:
                merged['rate_card_version'] = row['version']
    merged['published_rate_card_version'] = settings.get('rate_card_version')
    return merged


def load_users() -> dict:
    """All users, including switched-off ones (check `active`)."""
    _ensure_db()
    status = _features()['user_status']
    extra = ', active, must_change_password, deactivated_at' if status else ''
    with _connect() as conn:
        rows = conn.execute(
            _sql(f"SELECT username, password, role, name, created_at{extra} FROM users ORDER BY username")
        ).fetchall()
    if rows:
        return {
            row['username']: {
                'password': row['password'],
                'role': row['role'],
                'name': row['name'],
                'created_at': row['created_at'],
                'active': bool(row['active']) if status else True,
                'must_change_password': bool(row['must_change_password']) if status else False,
                'deactivated_at': str(row['deactivated_at'] or '') if status else '',
            }
            for row in rows
        }

    bootstrap_password = os.environ.get('PNL_BOOTSTRAP_ADMIN_PASSWORD', '').strip()
    bootstrap_username = os.environ.get('PNL_BOOTSTRAP_ADMIN_USERNAME', 'admin').strip() or 'admin'
    bootstrap_name = os.environ.get('PNL_BOOTSTRAP_ADMIN_NAME', 'Administrator').strip() or 'Administrator'
    if bootstrap_password:
        create_user(bootstrap_username.lower(), generate_password_hash(bootstrap_password), 'admin', bootstrap_name)
        log.warning("Bootstrapped admin user from environment because no users existed")
        return load_users()
    log.warning("No users exist and no bootstrap admin password was provided")
    return {}


class UserExists(ValueError):
    pass


def create_user(username: str, password_hash: str, role: str, name: str, must_change_password: bool = False) -> None:
    """Add one user. Existing users are never touched."""
    _ensure_db()
    status = _features()['user_status']
    with _connect() as conn:
        if status:
            cur = _execute(conn, """INSERT INTO users(username, password, role, name, created_at, must_change_password)
                                    VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(username) DO NOTHING""",
                           (username, password_hash, role, name, datetime.now().isoformat(timespec='seconds'), must_change_password))
        else:
            cur = _execute(conn, """INSERT INTO users(username, password, role, name, created_at)
                                    VALUES (?, ?, ?, ?, ?) ON CONFLICT(username) DO NOTHING""",
                           (username, password_hash, role, name, datetime.now().isoformat(timespec='seconds')))
        conn.commit()
    if not cur.rowcount:
        raise UserExists(username)


def set_user_password(username: str, password_hash: str, must_change: bool | None = None) -> bool:
    _ensure_db()
    status = _features()['user_status']
    with _connect() as conn:
        if status and must_change is not None:
            cur = _execute(conn, "UPDATE users SET password = ?, must_change_password = ? WHERE username = ?",
                           (password_hash, must_change, username))
        else:
            cur = _execute(conn, "UPDATE users SET password = ? WHERE username = ?", (password_hash, username))
        conn.commit()
    return cur.rowcount > 0


def set_user_active(username: str, active: bool, by: str = '') -> bool:
    """Switch a user off or on. Users are never deleted: saved versions name their authors."""
    if not _features()['user_status']:
        raise FeatureUnavailable('Switching users off needs database migration 0004. Run scripts/migrate.py.')
    with _connect() as conn:
        if active:
            cur = _execute(conn, "UPDATE users SET active = ?, deactivated_at = NULL, deactivated_by = NULL WHERE username = ?",
                           (True, username))
        else:
            cur = _execute(conn, "UPDATE users SET active = ?, deactivated_at = CURRENT_TIMESTAMP, deactivated_by = ? WHERE username = ?",
                           (False, by, username))
        conn.commit()
    return cur.rowcount > 0


def save_users(users: dict):
    """Kept for old callers: adds or updates the given users, never removes anyone."""
    _ensure_db()
    with _connect() as conn:
        for username, user in users.items():
            _execute(conn, """
                INSERT INTO users(username, password, role, name, created_at) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET password = excluded.password, role = excluded.role, name = excluded.name
            """, (username, user.get('password', ''), user.get('role', 'user'), user.get('name', username), user.get('created_at', '')))
        conn.commit()


def list_projects(summary: bool = False, archived: bool = False) -> list[dict]:
    """Projects for the list. Archived projects are left out unless archived=True,
    which returns only the archived ones."""
    _ensure_db()
    has_archive = _features()['archive']
    if archived and not has_archive:
        return []
    archive_cols = ", archived_at, archived_by" if has_archive else ""
    where = ("WHERE archived_at IS NOT NULL" if archived else "WHERE archived_at IS NULL") if has_archive else ""
    with _connect() as conn:
        rows = conn.execute(
            _sql(f"""
            SELECT pid, name, customer, location, duration, proposal_date, saved_at, saved_by, folder, payload{archive_cols}
            FROM projects
            {where}
            ORDER BY saved_at DESC, pid DESC
            """)
        ).fetchall()
        version_counts, card_versions = {}, {}
        if summary:
            version_counts = {r['pid']: int(r['n']) for r in conn.execute(
                "SELECT pid, COUNT(*) AS n FROM project_versions GROUP BY pid").fetchall()}
            if _features()['rate_cards']:
                card_versions = {r['pid']: r['version'] for r in conn.execute(
                    "SELECT p.pid, rc.version FROM projects p JOIN rate_card rc ON rc.id = p.rate_card_id").fetchall()}

    projects = []
    for row in rows:
        entry = {
            'id': row['pid'],
            'name': row['name'],
            'customer': row['customer'] or '',
            'location': row['location'] or '',
            'duration': row['duration'] or '',
            'proposal_date': row['proposal_date'] or '',
            'saved_at': row['saved_at'] or '',
            'saved_by': row['saved_by'] or '',
            'folder': row['folder'] or '',
        }
        if has_archive:
            entry['archived_at'] = str(row['archived_at'] or '')
            entry['archived_by'] = row['archived_by'] or ''
        if summary:
            payload = _json_loads(row['payload'], {})
            project = payload.get('project', {})
            resources = payload.get('resources', [])
            from pnl.services.pnl_service import compute_costs, resolve_margin_inputs
            cloud4c_margin, ax_margin = resolve_margin_inputs(payload)

            costs = compute_costs(
                resources,
                payload.get('rate_card', []),
                cloud4c_margin=cloud4c_margin,
                ax_margin=ax_margin,
                one_time_costs=payload.get('one_time_costs', []),
            )
            total_hours = sum(_to_float(r.get('hours')) for r in resources)
            input_cost = _to_float(costs.get('input_cost'))
            discount_pct = _to_float(project.get('discount_pct'))
            add_on_cost = (
                _to_float(project.get('travel_cost'))
                + _to_float(project.get('infra_cost'))
                + _to_float(project.get('third_party_cost'))
            )

            entry.update({
                'company': project.get('company', ''),
                'reference': project.get('reference', ''),
                'customer_first_touch_point': project.get('customer_first_touch_point', ''),
                'project_description': project.get('project_description', ''),
                'partner': project.get('partner', ''),
                'payment_terms': project.get('payment_terms', ''),
                'status': project.get('status', ''),
                'stage': project.get('stage', ''),
                'priority': project.get('priority', ''),
                'project_owner': project.get('project_owner', ''),
                'account_manager': project.get('account_manager', ''),
                'sales_spoc': project.get('sales_spoc', ''),
                'delivery_manager': project.get('delivery_manager', ''),
                'technical_lead': project.get('technical_lead', ''),
                'expected_start_date': project.get('expected_start_date', ''),
                'expected_end_date': project.get('expected_end_date', ''),
                'opportunity_id': project.get('opportunity_id', ''),
                'project_type': project.get('project_type', ''),
                'industry': project.get('industry', ''),
                'delivery_model': project.get('delivery_model', ''),
                'billing_type': project.get('billing_type', ''),
                'currency': project.get('currency', 'USD') or 'USD',
                'business_unit': project.get('business_unit', ''),
                'next_action': project.get('next_action', ''),
                'next_follow_up_date': project.get('next_follow_up_date', ''),
                'risks': project.get('risks', ''),
                'dependencies': project.get('dependencies', ''),
                'internal_notes': project.get('internal_notes', ''),
                'discount_pct': discount_pct,
                'travel_cost': _to_float(project.get('travel_cost')),
                'infra_cost': _to_float(project.get('infra_cost')),
                'third_party_cost': _to_float(project.get('third_party_cost')),
                'add_on_cost': add_on_cost,
                'resource_count': len(resources),
                'total_hours': total_hours,
                'avg_rate': (input_cost / total_hours) if total_hours else 0.0,
                'fx_rate': _to_float(payload.get('fx_rate')),
                'costs': costs,
                'profit_amount': _to_float(costs.get('markup')),
                'version_count': version_counts.get(row['pid'], 0),
                'rate_card_version': payload.get('rate_card_version') or card_versions.get(row['pid']),
                'calc_mode': payload.get('calc_mode') or 'legacy',
                'pnl': _engine_summary(payload),
            })
        projects.append(entry)
    return projects


def save_project_record(pid: str, data: dict) -> None:
    _ensure_db()
    meta = data.get('_meta', {})
    project = data.get('project', {})
    folder = meta.get('folder', '') or ''
    with _connect() as conn:
        _execute(
            conn,
            """
            INSERT INTO projects(pid, name, customer, location, duration, proposal_date, saved_at, saved_by, folder, payload)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(pid) DO UPDATE SET
                name=excluded.name,
                customer=excluded.customer,
                location=excluded.location,
                duration=excluded.duration,
                proposal_date=excluded.proposal_date,
                saved_at=excluded.saved_at,
                saved_by=excluded.saved_by,
                folder=excluded.folder,
                payload=excluded.payload
            """,
            (
                pid,
                meta.get('name', pid),
                project.get('customer', ''),
                project.get('location', ''),
                str(project.get('duration_months', '')),
                project.get('proposal_date', ''),
                meta.get('saved_at', ''),
                meta.get('saved_by', ''),
                folder,
                _json_dumps(data),
            ),
        )
        if _features()['rate_cards'] and data.get('rate_card_version'):
            _execute(conn, "UPDATE projects SET rate_card_id = (SELECT id FROM rate_card WHERE version = ?) "
                           "WHERE pid = ? AND EXISTS (SELECT 1 FROM rate_card WHERE version = ?)",
                     (data['rate_card_version'], pid, data['rate_card_version']))
        conn.commit()


def load_project_record(pid: str) -> dict | None:
    _ensure_db()
    with _connect() as conn:
        row = _execute(conn, "SELECT payload FROM projects WHERE pid = ?", (pid,)).fetchone()
    if not row:
        return None
    return _json_loads(row['payload'], {})


def _engine_summary(payload: dict) -> dict:
    """Headline figures from pnl/engine.py for list views."""
    from pnl import engine
    try:
        r = engine.calculate(payload)
    except engine.EngineInputError as e:
        return {'error': str(e)}
    return {k: round(float(getattr(r, k)), 2) for k in
            ('cost_basis', 'list_price', 'contract_value', 'ax_pct', 'c4c_pct', 'gross_pct',
             'ax_net_pct', 'discount_pct', 'pass_through', 'hours')}


def archive_project_record(pid: str, username: str) -> bool:
    """Move a project to the archive. Nothing is deleted: the row and all its versions stay."""
    if not _features()['archive']:
        raise FeatureUnavailable('Archiving needs database migration 0001. Run scripts/migrate.py.')
    with _connect() as conn:
        cur = _execute(conn, "UPDATE projects SET archived_at = CURRENT_TIMESTAMP, archived_by = ? "
                             "WHERE pid = ? AND archived_at IS NULL", (username, pid))
        conn.commit()
        return cur.rowcount > 0


def restore_project_record(pid: str) -> bool:
    if not _features()['archive']:
        raise FeatureUnavailable('Archiving needs database migration 0001. Run scripts/migrate.py.')
    with _connect() as conn:
        cur = _execute(conn, "UPDATE projects SET archived_at = NULL, archived_by = NULL "
                             "WHERE pid = ? AND archived_at IS NOT NULL", (pid,))
        conn.commit()
        return cur.rowcount > 0


def project_archive_info(pid: str) -> dict | None:
    if not _features()['archive']:
        return None
    with _connect() as conn:
        row = _execute(conn, "SELECT archived_at, archived_by FROM projects WHERE pid = ?", (pid,)).fetchone()
    if not row or not row['archived_at']:
        return None
    return {'archived_at': str(row['archived_at']), 'archived_by': row['archived_by'] or ''}


def delete_project_record(pid: str, username: str = 'system') -> None:
    """Kept for old callers. Projects are never deleted (DESIGN.md 2.3.1): this archives."""
    log.warning(f"delete_project_record('{pid}') called: archiving instead of deleting")
    archive_project_record(pid, username)


def rename_project_record(pid: str, new_name: str, new_customer: str = '') -> bool:
    data = load_project_record(pid)
    if data is None:
        return False
    data.setdefault('_meta', {})['name'] = new_name
    if new_customer:
        data.setdefault('project', {})['customer'] = new_customer
    save_project_record(pid, data)
    return True


def save_project_version(pid: str, vid: str, data: dict, label: str = '') -> str:
    """Add a version. History rows are never overwritten (DESIGN.md 2.3.2): if `vid` is
    already taken (two saves in the same second) a suffix is added. Returns the vid used."""
    _ensure_db()
    meta = data.get('_meta', {})
    numbered = _features()['rate_cards']
    with _connect() as conn:
        for attempt in range(20):
            candidate = vid if attempt == 0 else f"{vid}_{attempt + 1}"
            if numbered:
                rc = data.get('rate_card_version')
                cur = _execute(conn, """
                    INSERT INTO project_versions(pid, vid, saved_at, saved_by, label, payload, version_no, rate_card_id)
                    SELECT ?, ?, ?, ?, ?, ?,
                           (SELECT COALESCE(MAX(version_no), 0) + 1 FROM project_versions WHERE pid = ?),
                           (SELECT id FROM rate_card WHERE version = ?)
                    ON CONFLICT(pid, vid) DO NOTHING
                """, (pid, candidate, meta.get('saved_at', ''), meta.get('saved_by', ''), label, _json_dumps(data),
                      pid, rc if rc else -1))
            else:
                cur = _execute(conn, """
                    INSERT INTO project_versions(pid, vid, saved_at, saved_by, label, payload)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(pid, vid) DO NOTHING
                """, (pid, candidate, meta.get('saved_at', ''), meta.get('saved_by', ''), label, _json_dumps(data)))
            if cur.rowcount:
                conn.commit()
                return candidate
        conn.rollback()
    raise RuntimeError(f"Could not find a free version id for {pid}/{vid}")


def label_project_version(pid: str, vid: str, label: str) -> bool:
    _ensure_db()
    with _connect() as conn:
        cur = _execute(
            conn,
            "UPDATE project_versions SET label = ? WHERE pid = ? AND vid = ?",
            (label, pid, vid),
        )
        conn.commit()
    return cur.rowcount > 0


def delete_project_version(pid: str, vid: str) -> None:
    """Versions are never deleted (DESIGN.md 2.3.2)."""
    raise PermissionError('Saved versions are kept permanently and cannot be deleted.')


def list_project_versions(pid: str) -> list[dict]:
    _ensure_db()
    with _connect() as conn:
        numbered = _features()['rate_cards']
        rows = conn.execute(
            _sql(f"""
            SELECT vid, saved_at, saved_by, label, payload{', version_no' if numbered else ''}
            FROM project_versions
            WHERE pid = ?
            ORDER BY saved_at DESC, vid DESC
            """),
            (pid,),
        ).fetchall()
    from pnl.services.pnl_service import compute_costs, legacy_version_revenue, resolve_margin_inputs
    result = []
    for row in rows:
        entry = {
            'vid': row['vid'],
            'saved_at': row['saved_at'] or '',
            'saved_by': row['saved_by'] or '',
            'label': row['label'] or '',
        }
        payload = _json_loads(row['payload'] or '{}', {})
        project = payload.get('project', {})
        resources = payload.get('resources', [])
        cloud4c_margin, ax_margin = resolve_margin_inputs(payload)
        costs = compute_costs(
            resources,
            payload.get('rate_card', []),
            cloud4c_margin=cloud4c_margin,
            ax_margin=ax_margin,
            one_time_costs=payload.get('one_time_costs', []),
        )
        entry.update({
            'customer': project.get('customer', ''),
            'currency': project.get('currency', 'USD') or 'USD',
            'revenue': legacy_version_revenue(payload),
            'input_cost': costs.get('input_cost', 0),
            'cloud4c_margin_pct': round(costs.get('cloud4c_margin', 0) * 100, 1),
            'ax_margin_pct': round(costs.get('ax_margin', 0) * 100, 1),
            'gross_margin_pct': round(costs.get('gross_margin', 0) * 100, 1),
            'version_no': row['version_no'] if numbered else None,
            'rate_card_version': payload.get('rate_card_version'),
            'calc_mode': payload.get('calc_mode') or 'legacy',
            'pnl': _engine_summary(payload),
        })
        result.append(entry)
    # Number versions oldest = 1 where the database doesn't store numbers.
    for i, entry in enumerate(reversed(result), start=1):
        if entry['version_no'] is None:
            entry['version_no'] = i
    return result


def load_latest_project_version(pid: str) -> tuple[str, dict] | None:
    """(vid, payload) of the newest saved version, in the same order as list_project_versions."""
    _ensure_db()
    with _connect() as conn:
        row = _execute(conn, "SELECT vid, payload FROM project_versions WHERE pid = ? ORDER BY saved_at DESC, vid DESC LIMIT 1",
                       (pid,)).fetchone()
    if not row:
        return None
    return row['vid'], _json_loads(row['payload'], {})


def load_project_version(pid: str, vid: str) -> dict | None:
    _ensure_db()
    with _connect() as conn:
        row = _execute(
            conn,
            "SELECT payload FROM project_versions WHERE pid = ? AND vid = ?",
            (pid, vid),
        ).fetchone()
    if not row:
        return None
    return _json_loads(row['payload'], {})


def load_all_project_records() -> list[dict]:
    _ensure_db()
    with _connect() as conn:
        rows = conn.execute(
            _sql("""
            SELECT payload
            FROM projects
            ORDER BY saved_at DESC, pid DESC
            """)
        ).fetchall()
    return [_json_loads(row['payload'], {}) for row in rows]


# Backwards-compatible names for existing imports while the codebase is refactored.
load_settings = load_global_settings
save_settings = save_global_settings
load_data = load_working_data
save_data = save_working_data


# ── Funnel Entries ────────────────────────────────────────────

def list_funnel_entries() -> list[dict]:
    _ensure_db()
    with _connect() as conn:
        rows = conn.execute(
            _sql("SELECT * FROM funnel_entries ORDER BY saved_at DESC, id DESC")
        ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d['extra_fields'] = _json_loads(d.get('extra_fields'), {})
        result.append(d)
    return result


def save_funnel_entry(entry_id: str, data: dict) -> None:
    _ensure_db()
    extra = data.get('extra_fields') or {}
    with _connect() as conn:
        _execute(
            conn,
            """
            INSERT INTO funnel_entries(
                id, record_id, reporting_manager, opportunity_owner, region,
                account_name, description, opportunity_name, closing_month,
                ageing_days, stage, fq, final_product, created_time,
                net_forecasting, otc_usd_k, tcv_usd, mrc_usd_k, acv_usd_k,
                updates, extra_fields, saved_at, saved_by
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                record_id=excluded.record_id,
                reporting_manager=excluded.reporting_manager,
                opportunity_owner=excluded.opportunity_owner,
                region=excluded.region,
                account_name=excluded.account_name,
                description=excluded.description,
                opportunity_name=excluded.opportunity_name,
                closing_month=excluded.closing_month,
                ageing_days=excluded.ageing_days,
                stage=excluded.stage,
                fq=excluded.fq,
                final_product=excluded.final_product,
                created_time=excluded.created_time,
                net_forecasting=excluded.net_forecasting,
                otc_usd_k=excluded.otc_usd_k,
                tcv_usd=excluded.tcv_usd,
                mrc_usd_k=excluded.mrc_usd_k,
                acv_usd_k=excluded.acv_usd_k,
                updates=excluded.updates,
                extra_fields=excluded.extra_fields,
                saved_at=excluded.saved_at,
                saved_by=excluded.saved_by
            """,
            (
                entry_id,
                data.get('record_id', ''),
                data.get('reporting_manager', ''),
                data.get('opportunity_owner', ''),
                data.get('region', ''),
                data.get('account_name', ''),
                data.get('description', ''),
                data.get('opportunity_name', ''),
                data.get('closing_month', ''),
                data.get('ageing_days', ''),
                data.get('stage', ''),
                data.get('fq', ''),
                data.get('final_product', ''),
                data.get('created_time', ''),
                data.get('net_forecasting', ''),
                _to_float(data.get('otc_usd_k'), None),
                _to_float(data.get('tcv_usd'), None),
                _to_float(data.get('mrc_usd_k'), None),
                _to_float(data.get('acv_usd_k'), None),
                data.get('updates', ''),
                _json_dumps(extra),
                data.get('saved_at', ''),
                data.get('saved_by', ''),
            ),
        )
        conn.commit()


def load_funnel_entry(entry_id: str) -> dict | None:
    _ensure_db()
    with _connect() as conn:
        row = _execute(
            conn,
            "SELECT * FROM funnel_entries WHERE id = ?", (entry_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d['extra_fields'] = _json_loads(d.get('extra_fields'), {})
    return d


def delete_funnel_entry(entry_id: str) -> None:
    _ensure_db()
    with _connect() as conn:
        _execute(conn, "DELETE FROM funnel_entries WHERE id = ?", (entry_id,))
        conn.commit()


# ── Order Bookings ────────────────────────────────────────────

def list_order_bookings(booking_type: str | None = None) -> list[dict]:
    _ensure_db()
    with _connect() as conn:
        if booking_type:
            rows = conn.execute(
                _sql("SELECT * FROM order_bookings WHERE booking_type = ? ORDER BY saved_at DESC, id DESC"),
                (booking_type,),
            ).fetchall()
        else:
            rows = conn.execute(
                _sql("SELECT * FROM order_bookings ORDER BY saved_at DESC, id DESC")
            ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d['extra_fields'] = _json_loads(d.get('extra_fields'), {})
        result.append(d)
    return result


def save_order_booking(booking_id: str, data: dict) -> None:
    _ensure_db()
    extra = data.get('extra_fields') or {}
    with _connect() as conn:
        _execute(
            conn,
            """
            INSERT INTO order_bookings(
                id, booking_type, opf_number, opf_date, cdd, bu, customer_name,
                otc, mrc, billed_pct, milestones,
                c4c_invoice_raised, c4c_amount_received, c4c_pending_billing,
                ax_invoice_raised, ax_amount_received, ax_pending_collection,
                updates, billing_team_comments, pmo,
                extra_fields, saved_at, saved_by
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                booking_type=excluded.booking_type,
                opf_number=excluded.opf_number,
                opf_date=excluded.opf_date,
                cdd=excluded.cdd,
                bu=excluded.bu,
                customer_name=excluded.customer_name,
                otc=excluded.otc,
                mrc=excluded.mrc,
                billed_pct=excluded.billed_pct,
                milestones=excluded.milestones,
                c4c_invoice_raised=excluded.c4c_invoice_raised,
                c4c_amount_received=excluded.c4c_amount_received,
                c4c_pending_billing=excluded.c4c_pending_billing,
                ax_invoice_raised=excluded.ax_invoice_raised,
                ax_amount_received=excluded.ax_amount_received,
                ax_pending_collection=excluded.ax_pending_collection,
                updates=excluded.updates,
                billing_team_comments=excluded.billing_team_comments,
                pmo=excluded.pmo,
                extra_fields=excluded.extra_fields,
                saved_at=excluded.saved_at,
                saved_by=excluded.saved_by
            """,
            (
                booking_id,
                data.get('booking_type', 'OTC'),
                data.get('opf_number', ''),
                data.get('opf_date', ''),
                data.get('cdd', ''),
                data.get('bu', ''),
                data.get('customer_name', ''),
                _to_float(data.get('otc'), None),
                _to_float(data.get('mrc'), None),
                _to_float(data.get('billed_pct'), None),
                data.get('milestones', ''),
                _to_float(data.get('c4c_invoice_raised'), None),
                _to_float(data.get('c4c_amount_received'), None),
                _to_float(data.get('c4c_pending_billing'), None),
                _to_float(data.get('ax_invoice_raised'), None),
                _to_float(data.get('ax_amount_received'), None),
                _to_float(data.get('ax_pending_collection'), None),
                data.get('updates', ''),
                data.get('billing_team_comments', ''),
                data.get('pmo', ''),
                _json_dumps(extra),
                data.get('saved_at', ''),
                data.get('saved_by', ''),
            ),
        )
        conn.commit()


def load_order_booking(booking_id: str) -> dict | None:
    _ensure_db()
    with _connect() as conn:
        row = _execute(
            conn,
            "SELECT * FROM order_bookings WHERE id = ?", (booking_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d['extra_fields'] = _json_loads(d.get('extra_fields'), {})
    return d


def delete_order_booking(booking_id: str) -> None:
    _ensure_db()
    with _connect() as conn:
        _execute(conn, "DELETE FROM order_bookings WHERE id = ?", (booking_id,))
        conn.commit()


# ── Custom Field Schemas ──────────────────────────────────────
# Each module ('funnel' | 'bookings') stores a list of custom field defs:
#   [{'key': 'cf_xyz', 'label': 'My Column', 'type': 'text|number|date'}, ...]

def load_custom_fields(module: str) -> list:
    _ensure_db()
    with _connect() as conn:
        return _get_state(conn, f'custom_fields_{module}', [])


def save_custom_fields(module: str, fields: list) -> None:
    _ensure_db()
    with _connect() as conn:
        _set_state(conn, f'custom_fields_{module}', fields)
        conn.commit()


def load_column_labels(module: str) -> dict:
    """Returns overridden display labels for built-in columns: {field_key: label}."""
    _ensure_db()
    with _connect() as conn:
        return _get_state(conn, f'column_labels_{module}', {})


def save_column_labels(module: str, labels: dict) -> None:
    _ensure_db()
    with _connect() as conn:
        _set_state(conn, f'column_labels_{module}', labels)
        conn.commit()


# ── per-user preferences (Projects list columns, filters, view) ──────────────

def get_user_pref(username: str, key: str, default=None):
    if not _features()['prefs']:
        return default
    with _connect() as conn:
        row = _execute(conn, "SELECT value FROM user_pref WHERE username = ? AND pref_key = ?", (username, key)).fetchone()
    return _json_loads(row['value'], default) if row else default


def set_user_pref(username: str, key: str, value) -> None:
    if not _features()['prefs']:
        raise FeatureUnavailable('Saved preferences need database migration 0001. Run scripts/migrate.py.')
    with _connect() as conn:
        _execute(conn, """
            INSERT INTO user_pref(username, pref_key, value, updated_at) VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(username, pref_key) DO UPDATE SET value = excluded.value, updated_at = CURRENT_TIMESTAMP
        """, (username, key, json.dumps(value)))
        conn.commit()
