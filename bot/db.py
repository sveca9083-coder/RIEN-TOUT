
"""PostgreSQL database layer for RIEN & TOUT."""

import logging
from datetime import datetime, timedelta, timezone

import asyncpg


logger = logging.getLogger(__name__)

POOL_MIN_SIZE = 1
POOL_MAX_SIZE = 10
COMMAND_TIMEOUT = 10.0

STATUS_NEW = "new"
STATUS_NO_REPLY = "no_reply"
STATUS_REFUSED = "refused"
STATUS_UNDER_16 = "under_16"
STATUS_JOINED = "joined"
STATUS_LEFT = "left"
STATUS_NOT_WORKING = "not_working"


CREATE_CONTACTS_TABLE = """
CREATE TABLE IF NOT EXISTS contacts (
    id BIGSERIAL PRIMARY KEY,
    username TEXT NOT NULL,
    username_normalized TEXT NOT NULL UNIQUE,
    telegram_id BIGINT UNIQUE,
    first_name TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    age INTEGER,
    source TEXT,
    added_by BIGINT,
    claimed_by BIGINT,
    claimed_at TIMESTAMPTZ,
    notes TEXT,
    last_contact_at TIMESTAMPTZ,
    next_check_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


ALTER_CONTACTS_TABLE = """
ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS age INTEGER;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS telegram_id BIGINT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS first_name TEXT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'new';

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS source TEXT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS added_by BIGINT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS claimed_by BIGINT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS claimed_at TIMESTAMPTZ;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS notes TEXT;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS last_contact_at TIMESTAMPTZ;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS next_check_at TIMESTAMPTZ;

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE contacts
    ADD COLUMN IF NOT EXISTS last_seen TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE UNIQUE INDEX IF NOT EXISTS contacts_telegram_id_unique
    ON contacts (telegram_id)
    WHERE telegram_id IS NOT NULL;
"""


CREATE_ACTIONS_TABLE = """
CREATE TABLE IF NOT EXISTS actions (
    id BIGSERIAL PRIMARY KEY,
    contact_id BIGINT,
    telegram_id BIGINT,
    admin_id BIGINT,
    action TEXT,
    old_status TEXT,
    new_status TEXT,
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


ALTER_ACTIONS_TABLE = """
ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS contact_id BIGINT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS telegram_id BIGINT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS admin_id BIGINT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS action TEXT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS old_status TEXT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS new_status TEXT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS note TEXT;

ALTER TABLE actions
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE actions
    ALTER COLUMN telegram_id DROP NOT NULL;

ALTER TABLE actions
    ALTER COLUMN contact_id DROP NOT NULL;

ALTER TABLE actions
    ALTER COLUMN admin_id DROP NOT NULL;

ALTER TABLE actions
    ALTER COLUMN action DROP NOT NULL;
"""


CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id BIGINT PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    last_seen TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


async def create_pool(dsn: str) -> asyncpg.Pool:
    """Create PostgreSQL pool and initialize database tables."""

    pool = await asyncpg.create_pool(
        dsn,
        min_size=POOL_MIN_SIZE,
        max_size=POOL_MAX_SIZE,
        command_timeout=COMMAND_TIMEOUT,
    )

    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(CREATE_CONTACTS_TABLE)
                await conn.execute(ALTER_CONTACTS_TABLE)

                await conn.execute(CREATE_ACTIONS_TABLE)
                await conn.execute(ALTER_ACTIONS_TABLE)

                await conn.execute(CREATE_USERS_TABLE)

        logger.info("RIEN & TOUT PostgreSQL database is ready.")

    except Exception:
        await pool.close()
        logger.exception("Database initialization failed.")
        raise

    return pool


# ==================================================
# CONTACTS
# ==================================================

async def add_contact(
    pool: asyncpg.Pool,
    username: str,
    added_by: int | None = None,
    source: str | None = None,
):
    """Add a contact or return the existing contact."""

    username = username.strip().lstrip("@")

    if not username:
        return None

    normalized = username.lower()

    return await pool.fetchrow(
        """
        INSERT INTO contacts (
            username,
            username_normalized,
            added_by,
            source
        )
        VALUES ($1, $2, $3, $4)

        ON CONFLICT (username_normalized)
        DO UPDATE SET
            username = EXCLUDED.username,
            updated_at = now()

        RETURNING *;
        """,
        username,
        normalized,
        added_by,
        source,
    )


async def get_contact(
    pool: asyncpg.Pool,
    contact_id: int,
):
    """Get contact by database ID."""

    return await pool.fetchrow(
        """
        SELECT *
        FROM contacts
        WHERE id = $1;
        """,
        contact_id,
    )


async def get_contact_by_username(
    pool: asyncpg.Pool,
    username: str,
):
    """Find contact by normalized username."""

    username = username.strip().lstrip("@").lower()

    return await pool.fetchrow(
        """
        SELECT *
        FROM contacts
        WHERE username_normalized = $1;
        """,
        username,
    )


async def get_contact_by_telegram_id(
    pool: asyncpg.Pool,
    telegram_id: int,
):
    """Find contact by Telegram user ID."""

    return await pool.fetchrow(
        """
        SELECT *
        FROM contacts
        WHERE telegram_id = $1;
        """,
        telegram_id,
    )


async def update_telegram_user(
    pool: asyncpg.Pool,
    contact_id: int,
    telegram_id: int,
    username: str | None = None,
    first_name: str | None = None,
):
    """Save Telegram user information for a contact."""

    clean_username = (
        username.strip().lstrip("@")
        if username
        else None
    )

    normalized_username = (
        clean_username.lower()
        if clean_username
        else None
    )

    async with pool.acquire() as conn:
        async with conn.transaction():
            contact = await conn.fetchrow(
                """
                SELECT id
                FROM contacts
                WHERE id = $1
                FOR UPDATE;
                """,
                contact_id,
            )

            if contact is None:
                return None

            if normalized_username:
                conflict = await conn.fetchval(
                    """
                    SELECT id
                    FROM contacts
                    WHERE username_normalized = $1
                      AND id != $2;
                    """,
                    normalized_username,
                    contact_id,
                )

                if conflict is not None:
                    logger.warning(
                        "Username %s already belongs to contact %s.",
                        clean_username,
                        conflict,
                    )
                    clean_username = None
                    normalized_username = None

            return await conn.fetchrow(
                """
                UPDATE contacts
                SET
                    telegram_id = $1,
                    username = COALESCE($2, username),
                    username_normalized = COALESCE(
                        $3,
                        username_normalized
                    ),
                    first_name = COALESCE($4, first_name),
                    last_seen = now(),
                    updated_at = now()
                WHERE id = $5
                RETURNING *;
                """,
                telegram_id,
                clean_username,
                normalized_username,
                first_name,
                contact_id,
            )


async def get_contacts_by_status(
    pool: asyncpg.Pool,
    status: str,
    limit: int = 50,
):
    """Return contacts belonging to a status."""

    limit = max(1, min(limit, 200))

    return await pool.fetch(
        """
        SELECT *
        FROM contacts
        WHERE status = $1
        ORDER BY created_at DESC, id DESC
        LIMIT $2;
        """,
        status,
        limit,
    )


# ==================================================
# USERS
# ==================================================

async def upsert_user(
    pool: asyncpg.Pool,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
) -> bool:
    """Insert or update a Telegram user."""

    result = await pool.fetchrow(
        """
        INSERT INTO users (
            telegram_id,
            username,
            first_name,
            last_seen
        )
        VALUES ($1, $2, $3, now())

        ON CONFLICT (telegram_id)
        DO UPDATE SET
            username = EXCLUDED.username,
            first_name = EXCLUDED.first_name,
            last_seen = now()

        RETURNING (xmax = 0) AS is_new;
        """,
        telegram_id,
        username,
        first_name,
    )

    return bool(result["is_new"])


async def get_admin_display_name(
    pool: asyncpg.Pool,
    admin_id: int | None,
) -> str:
    """Return readable administrator name."""

    if admin_id is None:
        return "неизвестный админ"

    user = await pool.fetchrow(
        """
        SELECT username, first_name
        FROM users
        WHERE telegram_id = $1;
        """,
        admin_id,
    )

    if user is None:
        return f"ID {admin_id}"

    if user["username"]:
        return f"@{user['username']}"

    if user["first_name"]:
        return user["first_name"]

    return f"ID {admin_id}"


# ==================================================
# ACTION LOG
# ==================================================

async def _log_action(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int | None,
    action: str,
    old_status: str | None = None,
    new_status: str | None = None,
    note: str | None = None,
) -> None:
    """Write an action to the history table."""

    await pool.execute(
        """
        INSERT INTO actions (
            contact_id,
            admin_id,
            action,
            old_status,
            new_status,
            note,
            created_at
        )
        VALUES ($1, $2, $3, $4, $5, $6, now());
        """,
        contact_id,
        admin_id,
        action,
        old_status,
        new_status,
        note,
    )


# ==================================================
# STATUS
# ==================================================

async def update_status(
    pool: asyncpg.Pool,
    contact_id: int,
    new_status: str,
    admin_id: int | None = None,
    note: str | None = None,
) -> bool:
    """Change contact status and record the action atomically."""

    async with pool.acquire() as conn:
        async with conn.transaction():
            contact = await conn.fetchrow(
                """
                SELECT status
                FROM contacts
                WHERE id = $1
                FOR UPDATE;
                """,
                contact_id,
            )

            if contact is None:
                return False

            old_status = contact["status"]

            await conn.execute(
                """
                UPDATE contacts
                SET
                    status = $1,
                    updated_at = now()
                WHERE id = $2;
                """,
                new_status,
                contact_id,
            )

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    old_status,
                    new_status,
                    note
                )
                VALUES ($1, $2, 'status_change', $3, $4, $5);
                """,
                contact_id,
                admin_id,
                old_status,
                new_status,
                note,
            )

    return True


async def set_no_reply(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int | None = None,
) -> bool:
    """Set no-reply status and start the 48-hour timer."""

    next_check = datetime.now(timezone.utc) + timedelta(hours=48)

    async with pool.acquire() as conn:
        async with conn.transaction():
            contact = await conn.fetchrow(
                """
                SELECT status
                FROM contacts
                WHERE id = $1
                FOR UPDATE;
                """,
                contact_id,
            )

            if contact is None:
                return False

            old_status = contact["status"]

            await conn.execute(
                """
                UPDATE contacts
                SET
                    status = $1,
                    last_contact_at = now(),
                    next_check_at = $2,
                    claimed_by = NULL,
                    claimed_at = NULL,
                    updated_at = now()
                WHERE id = $3;
                """,
                STATUS_NO_REPLY,
                next_check,
                contact_id,
            )

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    old_status,
                    new_status,
                    note
                )
                VALUES (
                    $1,
                    $2,
                    'no_reply_48h',
                    $3,
                    $4,
                    '48-hour timer started'
                );
                """,
                contact_id,
                admin_id,
                old_status,
                STATUS_NO_REPLY,
            )

    return True


async def return_expired_no_reply(
    pool: asyncpg.Pool,
) -> int:
    """Return expired no-reply contacts to the new queue."""

    async with pool.acquire() as conn:
        async with conn.transaction():
            rows = await conn.fetch(
                """
                WITH expired AS (
                    UPDATE contacts
                    SET
                        status = $1,
                        next_check_at = NULL,
                        last_contact_at = NULL,
                        claimed_by = NULL,
                        claimed_at = NULL,
                        updated_at = now()
                    WHERE status = $2
                      AND next_check_at IS NOT NULL
                      AND next_check_at <= now()
                    RETURNING id
                )
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    old_status,
                    new_status,
                    note
                )
                SELECT
                    id,
                    NULL,
                    'timer_expired',
                    $2,
                    $1,
                    '48-hour timer expired'
                FROM expired
                RETURNING contact_id;
                """,
                STATUS_NEW,
                STATUS_NO_REPLY,
            )

    return len(rows)


# ==================================================
# NOT WORKING / RETURN
# ==================================================

async def set_not_working(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int | None = None,
) -> bool:
    """Move a contact to not-working status."""

    return await update_status(
        pool,
        contact_id,
        STATUS_NOT_WORKING,
        admin_id,
        "Marked as not working",
    )


async def return_to_new(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int | None = None,
) -> bool:
    """Return a not-working contact to the new queue."""

    async with pool.acquire() as conn:
        async with conn.transaction():
            contact = await conn.fetchrow(
                """
                SELECT status
                FROM contacts
                WHERE id = $1
                FOR UPDATE;
                """,
                contact_id,
            )

            if contact is None:
                return False

            old_status = contact["status"]

            if old_status != STATUS_NOT_WORKING:
                return False

            await conn.execute(
                """
                UPDATE contacts
                SET
                    status = $1,
                    claimed_by = NULL,
                    claimed_at = NULL,
                    next_check_at = NULL,
                    updated_at = now()
                WHERE id = $2;
                """,
                STATUS_NEW,
                contact_id,
            )

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    old_status,
                    new_status,
                    note
                )
                VALUES (
                    $1,
                    $2,
                    'status_change',
                    $3,
                    $4,
                    'Returned to new queue'
                );
                """,
                contact_id,
                admin_id,
                old_status,
                STATUS_NEW,
            )

    return True


# ==================================================
# AGE
# ==================================================

async def set_age(
    pool: asyncpg.Pool,
    contact_id: int,
    age: int,
    admin_id: int | None = None,
) -> bool:
    """Save contact age."""

    if age < 1 or age > 120:
        return False

    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await conn.execute(
                """
                UPDATE contacts
                SET age = $1, updated_at = now()
                WHERE id = $2;
                """,
                age,
                contact_id,
            )

            if not result.endswith("1"):
                return False

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    note
                )
                VALUES ($1, $2, 'age_set', $3);
                """,
                contact_id,
                admin_id,
                f"Age: {age}",
            )

    return True


async def set_age_and_status(
    pool: asyncpg.Pool,
    contact_id: int,
    age: int,
    status: str,
    admin_id: int | None = None,
) -> bool:
    """Save age, status and timer together."""

    if age < 1 or age > 120:
        return False

    if status not in {
        STATUS_UNDER_16,
        STATUS_NO_REPLY,
    }:
        return False

    next_check = (
        datetime.now(timezone.utc) + timedelta(hours=48)
        if status == STATUS_NO_REPLY
        else None
    )

    async with pool.acquire() as conn:
        async with conn.transaction():
            contact = await conn.fetchrow(
                """
                SELECT status
                FROM contacts
                WHERE id = $1
                FOR UPDATE;
                """,
                contact_id,
            )

            if contact is None:
                return False

            old_status = contact["status"]

            await conn.execute(
                """
                UPDATE contacts
                SET
                    age = $1,
                    status = $2,
                    next_check_at = $3,
                    last_contact_at = CASE
                        WHEN $2 = 'no_reply' THEN now()
                        ELSE last_contact_at
                    END,
                    claimed_by = NULL,
                    claimed_at = NULL,
                    updated_at = now()
                WHERE id = $4;
                """,
                age,
                status,
                next_check,
                contact_id,
            )

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action,
                    old_status,
                    new_status,
                    note
                )
                VALUES (
                    $1,
                    $2,
                    'age_and_status',
                    $3,
                    $4,
                    $5
                );
                """,
                contact_id,
                admin_id,
                old_status,
                status,
                f"Age: {age}",
            )

    return True


# ==================================================
# CLAIM / RELEASE
# ==================================================

async def claim_contact(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int,
) -> bool:
    """Assign a contact to an administrator."""

    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await conn.execute(
                """
                UPDATE contacts
                SET
                    claimed_by = $1,
                    claimed_at = now(),
                    updated_at = now()
                WHERE id = $2
                  AND status != $3
                  AND (
                      claimed_by IS NULL
                      OR claimed_by = $1
                  );
                """,
                admin_id,
                contact_id,
                STATUS_NOT_WORKING,
            )

            if not result.endswith("1"):
                return False

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action
                )
                VALUES ($1, $2, 'claimed');
                """,
                contact_id,
                admin_id,
            )

    return True


async def release_contact(
    pool: asyncpg.Pool,
    contact_id: int,
    admin_id: int,
) -> bool:
    """Release a contact assigned to an administrator."""

    async with pool.acquire() as conn:
        async with conn.transaction():
            result = await conn.execute(
                """
                UPDATE contacts
                SET
                    claimed_by = NULL,
                    claimed_at = NULL,
                    updated_at = now()
                WHERE id = $1
                  AND claimed_by = $2;
                """,
                contact_id,
                admin_id,
            )

            if not result.endswith("1"):
                return False

            await conn.execute(
                """
                INSERT INTO actions (
                    contact_id,
                    admin_id,
                    action
                )
                VALUES ($1, $2, 'released');
                """,
                contact_id,
                admin_id,
            )

    return True


# ==================================================
# TIME / NOTES
# ==================================================

async def update_contact_time(
    pool: asyncpg.Pool,
    contact_id: int,
    next_check_at: datetime | None = None,
) -> bool:
    """Update contact follow-up time."""

    result = await pool.execute(
        """
        UPDATE contacts
        SET
            last_contact_at = now(),
            next_check_at = $1,
            updated_at = now()
        WHERE id = $2;
        """,
        next_check_at,
        contact_id,
    )

    return result.endswith("1")


async def add_note(
    pool: asyncpg.Pool,
    contact_id: int,
    note: str,
) -> bool:
    """Save a note for a contact."""

    result = await pool.execute(
        """
        UPDATE contacts
        SET
            notes = $1,
            updated_at = now()
        WHERE id = $2;
        """,
        note,
        contact_id,
    )

    return result.endswith("1")


# ==================================================
# STATISTICS
# ==================================================

async def count_contacts(
    pool: asyncpg.Pool,
) -> int:
    """Return total contact count."""

    return int(
        await pool.fetchval(
            "SELECT count(*) FROM contacts;"
        )
    )


async def count_by_status(
    pool: asyncpg.Pool,
    status: str,
) -> int:
    """Return contact count for a status."""

    return int(
        await pool.fetchval(
            """
            SELECT count(*)
            FROM contacts
            WHERE status = $1;
            """,
            status,
        )
    )


async def get_admin_statistics(
    pool: asyncpg.Pool,
    period: str = "all",
):
    """Return administrator activity statistics."""

    date_filters = {
        "today": """
            AND a.created_at >= date_trunc('day', now())
        """,
        "yesterday": """
            AND a.created_at >= date_trunc('day', now()) - interval '1 day'
            AND a.created_at < date_trunc('day', now())
        """,
        "week": """
            AND a.created_at >= now() - interval '7 days'
        """,
        "all": "",
    }

    date_filter = date_filters.get(period, "")

    query = f"""
        SELECT
            a.admin_id,
            MAX(u.username) AS username,
            MAX(u.first_name) AS first_name,

            COUNT(DISTINCT a.contact_id)
                FILTER (WHERE a.action = 'claimed')
                AS claimed_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (WHERE a.action = 'no_reply_48h')
                AS no_reply_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (
                    WHERE a.new_status = $1
                      AND a.action IN ('status_change', 'age_and_status')
                )
                AS refused_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (
                    WHERE a.new_status = $2
                      AND a.action IN ('status_change', 'age_and_status')
                )
                AS under_16_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (
                    WHERE a.new_status = $3
                      AND a.action = 'status_change'
                )
                AS joined_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (
                    WHERE a.new_status = $4
                      AND a.action = 'status_change'
                )
                AS not_working_count,

            COUNT(DISTINCT a.contact_id)
                FILTER (
                    WHERE a.action IN (
                        'claimed',
                        'no_reply_48h',
                        'status_change',
                        'age_and_status'
                    )
                )
                AS processed_count

        FROM actions a

        LEFT JOIN users u
            ON u.telegram_id = a.admin_id

        WHERE a.admin_id IS NOT NULL
        {date_filter}

        GROUP BY a.admin_id

        ORDER BY processed_count DESC, a.admin_id ASC;
    """

    return await pool.fetch(
        query,
        STATUS_REFUSED,
        STATUS_UNDER_16,
        STATUS_JOINED,
        STATUS_NOT_WORKING,
    )


# ==================================================
# CLOSE
# ==================================================

async def close_pool(
    pool: asyncpg.Pool,
) -> None:
    """Close PostgreSQL connection pool."""

    await pool.close()

    logger.info("PostgreSQL connection pool closed.")
