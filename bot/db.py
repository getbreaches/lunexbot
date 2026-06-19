import aiosqlite
import logging

logger = logging.getLogger('bot.db')

async def init_db(path: str):
    # create directories if needed and initialize basic tables
    import os
    os.makedirs(os.path.dirname(path), exist_ok=True)
    async with aiosqlite.connect(path) as db:
        # Key-value store
        await db.execute('''
        CREATE TABLE IF NOT EXISTS kv (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        ''')
        # Economy
        await db.execute('''
        CREATE TABLE IF NOT EXISTS economy (
            user_id INTEGER PRIMARY KEY,
            guild_id INTEGER,
            balance INTEGER DEFAULT 0,
            bank INTEGER DEFAULT 0
        );
        ''')
        # Autoroles
        await db.execute('''
        CREATE TABLE IF NOT EXISTS autoroles (
            guild_id INTEGER,
            role_id INTEGER,
            PRIMARY KEY (guild_id, role_id)
        );
        ''')
        # Warnings/moderation history
        await db.execute('''
        CREATE TABLE IF NOT EXISTS warnings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            moderator_id INTEGER,
            reason TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # Mutes/timeouts
        await db.execute('''
        CREATE TABLE IF NOT EXISTS mutes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            reason TEXT,
            expires_at DATETIME,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # Confessions
        await db.execute('''
        CREATE TABLE IF NOT EXISTS confessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            content TEXT,
            message_id INTEGER,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # Confession config
        await db.execute('''
        CREATE TABLE IF NOT EXISTS confession_config (
            guild_id INTEGER PRIMARY KEY,
            channel_id INTEGER,
            upvote_emoji TEXT,
            downvote_emoji TEXT
        );
        ''')
        # Tickets
        await db.execute('''
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            channel_id INTEGER,
            reason TEXT,
            status TEXT DEFAULT 'open',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # Ticket config
        await db.execute('''
        CREATE TABLE IF NOT EXISTS ticket_config (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER DEFAULT 1,
            category_id INTEGER,
            support_role_id INTEGER,
            transcript_channel_id INTEGER,
            panel_message_id INTEGER,
            panel_channel_id INTEGER
        );
        ''')
        # Ticket embeds (customizable messages)
        await db.execute('''
        CREATE TABLE IF NOT EXISTS ticket_embeds (
            guild_id INTEGER PRIMARY KEY,
            panel_title TEXT DEFAULT 'Support Tickets',
            panel_description TEXT DEFAULT 'Click the button below to create a support ticket',
            panel_color TEXT DEFAULT 'blue',
            welcome_title TEXT DEFAULT 'Ticket Created',
            welcome_description TEXT DEFAULT 'Welcome to your support ticket',
            welcome_color TEXT DEFAULT 'green',
            close_title TEXT DEFAULT 'Ticket Closed',
            close_description TEXT DEFAULT 'This ticket has been closed',
            close_color TEXT DEFAULT 'red'
        );
        ''')
        # Reaction roles
        await db.execute('''
        CREATE TABLE IF NOT EXISTS reaction_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            message_id INTEGER,
            emoji TEXT,
            role_id INTEGER
        );
        ''')
        # Button roles
        await db.execute('''
        CREATE TABLE IF NOT EXISTS button_roles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            message_id INTEGER,
            button_label TEXT,
            role_id INTEGER
        );
        ''')
        # Welcome/goodbye messages
        await db.execute('''
        CREATE TABLE IF NOT EXISTS welcome_config (
            guild_id INTEGER PRIMARY KEY,
            channel_id INTEGER,
            message TEXT
        );
        ''')
        await db.execute('''
        CREATE TABLE IF NOT EXISTS goodbye_config (
            guild_id INTEGER PRIMARY KEY,
            channel_id INTEGER,
            message TEXT
        );
        ''')
        # Logging config
        await db.execute('''
        CREATE TABLE IF NOT EXISTS logging_config (
            guild_id INTEGER PRIMARY KEY,
            channel_id INTEGER,
            events TEXT
        );
        ''')
        # Guild settings
        await db.execute('''
        CREATE TABLE IF NOT EXISTS guild_settings (
            guild_id INTEGER PRIMARY KEY,
            prefix TEXT DEFAULT '!',
            mod_log_channel INTEGER,
            mute_role INTEGER,
            jail_channel INTEGER,
            setting_key TEXT,
            setting_value TEXT
        );
        ''')
        # Antinuke config
        await db.execute('''
        CREATE TABLE IF NOT EXISTS antinuke_config (
            guild_id INTEGER PRIMARY KEY,
            enabled INTEGER DEFAULT 0
        );
        ''')
        await db.execute('''
        CREATE TABLE IF NOT EXISTS antinuke_admins (
            guild_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY (guild_id, user_id)
        );
        ''')
        # Jail records for strip/unjail
        await db.execute('''
        CREATE TABLE IF NOT EXISTS jail_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            role_ids TEXT,
            jailed_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        # User settings
        await db.execute('''
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER PRIMARY KEY,
            timezone TEXT,
            afk_message TEXT
        );
        ''')
        # Starboard
        await db.execute('''
        CREATE TABLE IF NOT EXISTS starboard_config (
            guild_id INTEGER,
            emoji TEXT,
            channel_id INTEGER,
            threshold INTEGER DEFAULT 3,
            PRIMARY KEY (guild_id, emoji)
        );
        ''')
        # Auto-reactions
        await db.execute('''
        CREATE TABLE IF NOT EXISTS autoreact (
            guild_id INTEGER,
            keyword TEXT,
            reaction TEXT,
            PRIMARY KEY (guild_id, keyword)
        );
        ''')
        # Auto-responders
        await db.execute('''
        CREATE TABLE IF NOT EXISTS autoresponder (
            guild_id INTEGER,
            trigger TEXT,
            response TEXT,
            PRIMARY KEY (guild_id, trigger)
        );
        ''')
        # Filters
        await db.execute('''
        CREATE TABLE IF NOT EXISTS filters (
            guild_id INTEGER,
            word TEXT,
            PRIMARY KEY (guild_id, word)
        );
        ''')
        # Birthdays
        await db.execute('''
        CREATE TABLE IF NOT EXISTS birthdays (
            user_id INTEGER PRIMARY KEY,
            guild_id INTEGER,
            month INTEGER,
            day INTEGER
        );
        ''')
        # Level/XP
        await db.execute('''
        CREATE TABLE IF NOT EXISTS user_xp (
            user_id INTEGER,
            guild_id INTEGER,
            xp INTEGER DEFAULT 0,
            level INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, guild_id)
        );
        ''')
        # Level roles
        await db.execute('''
        CREATE TABLE IF NOT EXISTS level_roles (
            guild_id INTEGER,
            level INTEGER,
            role_id INTEGER,
            PRIMARY KEY (guild_id, level)
        );
        ''')
        # Economy transactions/history
        await db.execute('''
        CREATE TABLE IF NOT EXISTS economy_transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            user_id INTEGER,
            transaction_type TEXT,
            amount INTEGER,
            reason TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        ''')
        await db.commit()

    # Upgrade older databases if necessary by adding key/value columns
    async with aiosqlite.connect(path) as conn:
        try:
            await conn.execute('ALTER TABLE guild_settings ADD COLUMN setting_key TEXT')
        except Exception:
            pass
        try:
            await conn.execute('ALTER TABLE guild_settings ADD COLUMN setting_value TEXT')
        except Exception:
            pass
        await conn.commit()

    logger.info('Initialized database at %s', path)

async def get_kv(path: str, key: str):
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT value FROM kv WHERE key = ?', (key,))
        row = await cur.fetchone()
        return row[0] if row else None

async def set_kv(path: str, key: str, value: str):
    async with aiosqlite.connect(path) as conn:
        await conn.execute('INSERT OR REPLACE INTO kv(key,value) VALUES(?,?)', (key, value))
        await conn.commit()

async def log_transaction(path: str, guild_id: int, user_id: int, transaction_type: str, amount: int, reason: str = None):
    """Log an economy transaction for tracking."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute(
            'INSERT INTO economy_transactions(guild_id, user_id, transaction_type, amount, reason) VALUES(?,?,?,?,?)',
            (guild_id, user_id, transaction_type, amount, reason or 'No reason')
        )
        await conn.commit()

async def get_transactions(path: str, user_id: int, limit: int = 10):
    """Get recent transactions for a user."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute(
            'SELECT transaction_type, amount, reason, timestamp FROM economy_transactions WHERE user_id=? ORDER BY timestamp DESC LIMIT ?',
            (user_id, limit)
        )
        return await cur.fetchall()

async def get_guild_prefix(path: str, guild_id: int) -> str:
    """Get the prefix for a guild, or default to '!'."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT prefix FROM guild_settings WHERE guild_id=?', (guild_id,))
        row = await cur.fetchone()
        return row[0] if row else '!'

async def set_guild_prefix(path: str, guild_id: int, prefix: str):
    """Set the prefix for a guild."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute(
            'INSERT OR REPLACE INTO guild_settings(guild_id, prefix) VALUES(?,?)',
            (guild_id, prefix)
        )
        await conn.commit()

# Ticket system helpers
async def get_ticket_config(path: str, guild_id: int):
    """Get ticket configuration for a guild."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT * FROM ticket_config WHERE guild_id=?', (guild_id,))
        return await cur.fetchone()

async def set_ticket_config(path: str, guild_id: int, category_id: int = None, support_role_id: int = None, transcript_channel_id: int = None):
    """Set ticket configuration for a guild."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute('''INSERT OR REPLACE INTO ticket_config(guild_id, category_id, support_role_id, transcript_channel_id)
                              VALUES(?,?,?,?)''',
                          (guild_id, category_id, support_role_id, transcript_channel_id))
        await conn.commit()

async def create_ticket(path: str, guild_id: int, user_id: int, channel_id: int, reason: str = None):
    """Create a new ticket."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute('INSERT INTO tickets(guild_id, user_id, channel_id, reason) VALUES(?,?,?,?)',
                          (guild_id, user_id, channel_id, reason))
        await conn.commit()

async def close_ticket(path: str, guild_id: int, channel_id: int):
    """Close a ticket."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute('UPDATE tickets SET status=? WHERE guild_id=? AND channel_id=?',
                          ('closed', guild_id, channel_id))
        await conn.commit()

async def reopen_ticket(path: str, guild_id: int, channel_id: int):
    """Reopen a closed ticket."""
    async with aiosqlite.connect(path) as conn:
        await conn.execute('UPDATE tickets SET status=? WHERE guild_id=? AND channel_id=?',
                          ('open', guild_id, channel_id))
        await conn.commit()

async def get_ticket_embeds(path: str, guild_id: int):
    """Get custom embed settings for tickets."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (guild_id,))
        row = await cur.fetchone()
        if not row:
            # Return default values
            return {
                'panel_title': 'Support Tickets',
                'panel_description': 'Click the button below to create a support ticket',
                'panel_color': 'blue',
                'welcome_title': 'Ticket Created',
                'welcome_description': 'Welcome to your support ticket',
                'welcome_color': 'green',
                'close_title': 'Ticket Closed',
                'close_description': 'This ticket has been closed',
                'close_color': 'red'
            }
        return row

async def update_ticket_embed(path: str, guild_id: int, **kwargs):
    """Update custom embed settings for tickets."""
    async with aiosqlite.connect(path) as conn:
        cols = ', '.join([f'{k}=?' for k in kwargs.keys()])
        await conn.execute(f'INSERT OR REPLACE INTO ticket_embeds(guild_id) VALUES(?)', (guild_id,))
        if kwargs:
            await conn.execute(f'UPDATE ticket_embeds SET {cols} WHERE guild_id=?',
                              (*kwargs.values(), guild_id))
        await conn.commit()

async def get_guild_tickets(path: str, guild_id: int):
    """Get all active tickets for a guild."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT * FROM tickets WHERE guild_id=? AND status=?',
                               (guild_id, 'open'))
        return await cur.fetchall()

async def get_ticket_by_channel(path: str, channel_id: int):
    """Get ticket info by channel ID."""
    async with aiosqlite.connect(path) as conn:
        cur = await conn.execute('SELECT * FROM tickets WHERE channel_id=?', (channel_id,))
        return await cur.fetchone()
