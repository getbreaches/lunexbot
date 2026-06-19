import os
import logging
import discord
from discord.ext import commands
import aiosqlite
import asyncio
import time
import random
import re

logger = logging.getLogger('bot.commands.giveaway')
DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')


async def _init_db():
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute('''
        CREATE TABLE IF NOT EXISTS giveaways (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER,
            channel_id INTEGER,
            message_id INTEGER,
            prize TEXT,
            winners INTEGER DEFAULT 1,
            required_invites INTEGER DEFAULT 0,
            end_ts INTEGER,
            ended INTEGER DEFAULT 0
        );
        ''')
        await conn.execute('''
        CREATE TABLE IF NOT EXISTS giveaway_config (
            guild_id INTEGER PRIMARY KEY,
            category_id INTEGER,
            channel_id INTEGER
        );
        ''')
        await conn.execute('''
        CREATE TABLE IF NOT EXISTS giveaway_entries (
            giveaway_id INTEGER,
            user_id INTEGER,
            PRIMARY KEY(giveaway_id, user_id)
        );
        ''')
        # Ensure required_invites column exists for older databases
        try:
            cur = await conn.execute("PRAGMA table_info('giveaways')")
            cols = [r[1] for r in await cur.fetchall()]
            if 'required_invites' not in cols:
                await conn.execute('ALTER TABLE giveaways ADD COLUMN required_invites INTEGER DEFAULT 0')
        except Exception:
            # If PRAGMA fails for any reason, continue — table created above for new installs
            pass
        await conn.commit()


async def _get_giveaway_config(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM giveaway_config WHERE guild_id=?', (guild_id,))
        row = await cur.fetchone()
        return dict(row) if row else None


async def _save_giveaway_config(guild_id: int, category_id: int, channel_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            'REPLACE INTO giveaway_config (guild_id, category_id, channel_id) VALUES (?, ?, ?)',
            (guild_id, category_id, channel_id)
        )
        await conn.commit()


def _parse_duration(text: str) -> int | None:
    text = text.strip().lower()
    m = re.match(r'^(\d+)([smhd])$', text)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2)
    if unit == 's':
        return val
    if unit == 'm':
        return val * 60
    if unit == 'h':
        return val * 3600
    if unit == 'd':
        return val * 86400
    return None


async def _get_invite_total(guild_id: int, user_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT invites, bonus, fake FROM guild_invites WHERE guild_id=? AND user_id=?', (guild_id, user_id))
        row = await cur.fetchone()
    if row:
        invites_c, bonus, fake = row
    else:
        invites_c = bonus = fake = 0
    return max(0, (invites_c or 0) + (bonus or 0) - (fake or 0))


async def _get_entry_count(giveaway_id: int) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT COUNT(*) FROM giveaway_entries WHERE giveaway_id=?', (giveaway_id,))
        row = await cur.fetchone()
    return row[0] if row else 0


def _set_entries_field(embed: discord.Embed, count: int) -> discord.Embed:
    embed_dict = embed.to_dict()
    new_embed = discord.Embed.from_dict(embed_dict)
    for index, field in enumerate(new_embed.fields):
        if field.name == 'Entries':
            new_embed.set_field_at(index, name='Entries', value=str(count), inline=False)
            break
    else:
        new_embed.add_field(name='Entries', value=str(count), inline=False)
    return new_embed


class GiveawayEntryButton(discord.ui.Button):
    def __init__(self, giveaway_id: int, required_invites: int):
        super().__init__(style=discord.ButtonStyle.primary, label='Enter Giveaway', custom_id=f'giveaway_entry:{giveaway_id}')
        self.giveaway_id = giveaway_id
        self.required_invites = required_invites

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.bot:
            return
        if interaction.guild is None:
            await interaction.response.send_message('This giveaway can only be entered from the server.', ephemeral=True)
            return

        total = await _get_invite_total(interaction.guild.id, interaction.user.id)
        if total < self.required_invites:
            try:
                await interaction.user.send(f'You do not have enough invites to enter this giveaway (requires {self.required_invites}).')
            except Exception:
                pass
            await interaction.response.send_message('You do not have enough invites to enter this giveaway. Check your DMs.', ephemeral=True)
            return

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT 1 FROM giveaway_entries WHERE giveaway_id=? AND user_id=?', (self.giveaway_id, interaction.user.id))
            if await cur.fetchone():
                await interaction.response.send_message('You have already entered this giveaway.', ephemeral=True)
                return
            await db.execute('INSERT INTO giveaway_entries (giveaway_id, user_id) VALUES (?, ?)', (self.giveaway_id, interaction.user.id))
            await db.commit()

        await interaction.response.send_message('You have successfully entered the giveaway!', ephemeral=True)

        entries = await _get_entry_count(self.giveaway_id)
        if interaction.message and interaction.message.embeds:
            try:
                embed = discord.Embed.from_dict(interaction.message.embeds[0].to_dict())
                embed = _set_entries_field(embed, entries)
                await interaction.message.edit(embed=embed)
            except Exception:
                pass


class GiveawayEntryView(discord.ui.View):
    def __init__(self, giveaway_id: int, required_invites: int):
        super().__init__(timeout=None)
        self.add_item(GiveawayEntryButton(giveaway_id, required_invites))


async def _finish_giveaway(bot: commands.Bot, giveaway: dict):
    try:
        guild = bot.get_guild(giveaway['guild_id'])
        if guild is None:
            return
        channel = guild.get_channel(giveaway['channel_id'])
        if channel is None:
            return
        try:
            message = await channel.fetch_message(giveaway['message_id'])
        except Exception:
            message = None

        winners = []
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT user_id FROM giveaway_entries WHERE giveaway_id=?', (giveaway['id'],))
            rows = await cur.fetchall()

        if rows:
            users = []
            for row in rows:
                try:
                    user = guild.get_member(row['user_id'])
                    if user and not user.bot:
                        users.append(user)
                except Exception:
                    continue
            if users:
                count = min(int(giveaway.get('winners', 1)), len(users))
                winners = random.sample(users, count)

        # update DB to mark ended
        async with aiosqlite.connect(DB_PATH) as conn:
            await conn.execute('UPDATE giveaways SET ended=1 WHERE id=?', (giveaway['id'],))
            await conn.commit()

        # edit message / announce
        if channel and message is not None:
            em = discord.Embed(title='Giveaway Ended', description=f"Prize: {giveaway['prize']}", color=discord.Color.gold())
            if winners:
                mentions = ', '.join(w.mention for w in winners)
                em.add_field(name='Winners', value=mentions, inline=False)
                await channel.send(f'Giveaway ended — winners: {mentions} (Prize: {giveaway["prize"]})')
            else:
                em.add_field(name='Winners', value='No valid entrants', inline=False)
                await channel.send(f'Giveaway ended — no valid entrants for prize: {giveaway["prize"]}')
            try:
                await message.edit(embed=em, view=None)
            except Exception:
                pass

    except Exception as e:
        logger.exception('Error finishing giveaway: %s', e)


async def _schedule_giveaway(bot: commands.Bot, giveaway: dict):
    now = int(time.time())
    delay = int(giveaway['end_ts']) - now
    if delay <= 0:
        await _finish_giveaway(bot, giveaway)
        return
    await asyncio.sleep(delay)
    await _finish_giveaway(bot, giveaway)


def _setup_commands(bot: commands.Bot):
    @bot.group(name='giveaway', invoke_without_command=True)
    async def giveaway(ctx):
        """Giveaway commands"""
        await ctx.send('Giveaway commands: setup, start, end, reroll, list')

    @giveaway.command(name='setup', help='Set up giveaway category')
    @commands.has_permissions(manage_guild=True)
    async def setup_giveaway(ctx):
        """Set up giveaway category"""
        config = await _get_giveaway_config(ctx.guild.id)
        if config:
            await ctx.send('Giveaway category already set up.')
            return

        # Create giveaway category
        category = await ctx.guild.create_category('giveaways')
        
        # Create giveaway announcement channel
        giveaway_channel = await ctx.guild.create_text_channel('giveaway-announcements', category=category)
        
        # Lock giveaway channel permissions
        try:
            await giveaway_channel.set_permissions(ctx.guild.default_role, send_messages=False)
        except Exception:
            pass

        await _save_giveaway_config(ctx.guild.id, category.id, giveaway_channel.id)

        embed = discord.Embed(
            title='Giveaway Setup Complete',
            description='A dedicated giveaway category and announcement channel have been created.',
            color=discord.Color.green()
        )
        embed.add_field(name='Category', value=category.mention, inline=False)
        embed.add_field(name='Announcement Channel', value=giveaway_channel.mention, inline=False)
        embed.add_field(name='Note', value='Admins can run giveaway commands; they will be posted to the announcement channel.', inline=False)
        await ctx.send(embed=embed)

    @giveaway.command(name='start', help='Start a giveaway')
    @commands.has_permissions(manage_guild=True)
    async def start(ctx, duration: str, winners: int, required_invites: int = 0, *, prize: str):
        """Start a giveaway"""
        config = await _get_giveaway_config(ctx.guild.id)
        target_channel = ctx.channel
        if config:
            target_channel = ctx.guild.get_channel(config['channel_id'])
            if target_channel is None:
                target_channel = ctx.channel
        secs = _parse_duration(duration)
        if secs is None:
            await ctx.send('Invalid duration. Use formats like `30s`, `10m`, `2h`, `1d`.')
            return
        end_ts = int(time.time()) + secs
        embed = discord.Embed(title='Giveaway!', description=f'Prize: {prize}', color=discord.Color.green())
        embed.add_field(name='Ends', value=f'<t:{end_ts}:R>', inline=False)
        embed.add_field(name='Winners', value=str(winners), inline=False)
        if required_invites and int(required_invites) > 0:
            embed.add_field(name='Required Invites', value=str(required_invites), inline=False)
        embed.add_field(name='Entries', value='0', inline=False)

        msg = await target_channel.send(embed=embed)

        async with aiosqlite.connect(DB_PATH) as conn:
            cur = await conn.execute('INSERT INTO giveaways (guild_id, channel_id, message_id, prize, winners, required_invites, end_ts) VALUES (?, ?, ?, ?, ?, ?, ?)', (ctx.guild.id, target_channel.id, msg.id, prize, winners, required_invites, end_ts))
            await conn.commit()
            gid = cur.lastrowid
        logger.info('Created giveaway id=%s guild=%s channel=%s message=%s db=%s', gid, ctx.guild.id, target_channel.id, msg.id, DB_PATH)

        view = GiveawayEntryView(gid, required_invites)
        bot.add_view(view)
        try:
            await msg.edit(view=view)
        except Exception:
            pass

        asyncio.create_task(_schedule_giveaway(ctx.bot, {'id': gid, 'guild_id': ctx.guild.id, 'channel_id': target_channel.id, 'message_id': msg.id, 'prize': prize, 'winners': winners, 'required_invites': required_invites, 'end_ts': end_ts, 'ended': 0}))
        await ctx.send(f'Giveaway started (ID {gid}) in {target_channel.mention}. Click the button to enter!')

    @giveaway.command(name='end', help='End a giveaway')
    @commands.has_permissions(manage_guild=True)
    async def end_cmd(ctx, gid: int):
        """End a giveaway"""
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT * FROM giveaways WHERE id=?', (gid,))
            row = await cur.fetchone()
            if not row:
                await ctx.send('Giveaway not found.')
                return
            if row['ended']:
                await ctx.send('Giveaway already ended.')
                return
            await conn.execute('UPDATE giveaways SET ended=1 WHERE id=?', (gid,))
            await conn.commit()
        await _finish_giveaway(ctx.bot, dict(row))
        await ctx.send('Giveaway ended.')

    @giveaway.command(name='entries', help='View giveaway entries')
    async def entries_cmd(ctx, gid: int):
        """View giveaway entries"""
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT user_id FROM giveaway_entries WHERE giveaway_id=?', (gid,))
            rows = await cur.fetchall()

        if not rows:
            await ctx.send('No entries found for that giveaway.')
            return

        mentions = []
        for row in rows[:20]:
            member = ctx.guild.get_member(row['user_id'])
            if member:
                mentions.append(member.mention)
            else:
                mentions.append(f'<@{row["user_id"]}>')

        text = f'Entries ({len(rows)}): ' + ', '.join(mentions)
        if len(rows) > 20:
            text += f' and {len(rows) - 20} more...'
        await ctx.send(text)

    @giveaway.command(name='reroll', help='Reroll giveaway winners')
    @commands.has_permissions(manage_guild=True)
    async def reroll(ctx, gid: int):
        """Reroll giveaway winners"""
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT * FROM giveaways WHERE id=?', (gid,))
            row = await cur.fetchone()
            if not row:
                await ctx.send('Giveaway not found.')
                return
            if not row['ended']:
                await ctx.send('Giveaway has not ended yet.')
                return

            cur = await conn.execute('SELECT user_id FROM giveaway_entries WHERE giveaway_id=?', (gid,))
            entry_rows = await cur.fetchall()

        if not entry_rows:
            await ctx.send('No valid entrants to pick winners from.')
            return

        users = []
        for entry in entry_rows:
            try:
                member = ctx.guild.get_member(entry['user_id'])
                if member and not member.bot:
                    users.append(member)
            except Exception:
                continue

        if not users:
            await ctx.send('No valid entrants to pick winners from.')
            return

        count = min(int(row['winners'] or 1), len(users))
        winners = random.sample(users, count)
        mentions = ', '.join(w.mention for w in winners)
        await ctx.send(f'Reroll winners: {mentions} (Prize: {row["prize"]})')

    @giveaway.command(name='list', help='List all giveaways')
    async def list_cmd(ctx):
        """List all giveaways"""
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT * FROM giveaways WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
            if not rows:
                await ctx.send('No giveaways for this server.')
                return
            lines = []
            for r in rows:
                count_cur = await conn.execute('SELECT COUNT(*) FROM giveaway_entries WHERE giveaway_id=?', (r['id'],))
                count_row = await count_cur.fetchone()
                entries_count = count_row[0] if count_row else 0
                status = 'Ended' if r['ended'] else f'Ends <t:{r["end_ts"]}:R>'
                lines.append(f'ID {r["id"]}: {r["prize"]} — {status} — winners: {r["winners"]} — entries: {entries_count}')
            await ctx.send('\n'.join(lines))
    
    # Set module for help discovery on all commands
    for attr_name in dir(giveaway):
        attr = getattr(giveaway, attr_name)
        if isinstance(attr, commands.Command):
            attr.callback.__module__ = 'bot.commands.giveaway'



async def setup(bot: commands.Bot):
    await _init_db()
    _setup_commands(bot)

    # load active giveaways and schedule them
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM giveaways WHERE ended=0')
        rows = await cur.fetchall()
        logger.info('Scheduling %s active giveaways from DB %s', len(rows), DB_PATH)
        for row in rows:
            logger.info('Scheduling giveaway id=%s message=%s channel=%s', row['id'], row['message_id'], row['channel_id'])
            bot.add_view(GiveawayEntryView(row['id'], row['required_invites']))
            asyncio.create_task(_schedule_giveaway(bot, dict(row)))
