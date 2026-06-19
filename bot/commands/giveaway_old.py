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
REACT_EMOJI = '🎉'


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
        if message is not None:
            # find reaction
            for react in message.reactions:
                if str(react.emoji) == REACT_EMOJI:
                    users = await react.users().flatten()
                    users = [u for u in users if not u.bot]
                    if users:
                        count = min(int(giveaway.get('winners', 1)), len(users))
                        winners = random.sample(users, count)
                    break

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
                await channel.send(f'Giveaway ended — no entrants for prize: {giveaway["prize"]}')
            try:
                await message.edit(embed=em)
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
        await ctx.send('Giveaway commands: setup, start, end, reroll, list')

    @giveaway.command(name='setup')
    @commands.has_permissions(manage_guild=True)
    async def setup_giveaway(ctx):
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

    @giveaway.command(name='start')
    @commands.has_permissions(manage_guild=True)
    async def start(ctx, duration: str, winners: int, *, prize: str):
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
        msg = await target_channel.send(embed=embed)
        try:
            await msg.add_reaction(REACT_EMOJI)
        except Exception:
            pass

        async with aiosqlite.connect(DB_PATH) as conn:
            cur = await conn.execute('INSERT INTO giveaways (guild_id, channel_id, message_id, prize, winners, end_ts) VALUES (?, ?, ?, ?, ?, ?)', (ctx.guild.id, target_channel.id, msg.id, prize, winners, end_ts))
            await conn.commit()
            gid = cur.lastrowid

        asyncio.create_task(_schedule_giveaway(bot, {'id': gid, 'guild_id': ctx.guild.id, 'channel_id': target_channel.id, 'message_id': msg.id, 'prize': prize, 'winners': winners, 'end_ts': end_ts, 'ended': 0}))
        await ctx.send(f'Giveaway started (ID {gid}) in {target_channel.mention}. React with {REACT_EMOJI} to enter!')

    @giveaway.command(name='end')
    @commands.has_permissions(manage_guild=True)
    async def end_cmd(ctx, gid: int):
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
        await _finish_giveaway(bot, dict(row))
        await ctx.send('Giveaway ended.')

    @giveaway.command(name='reroll')
    @commands.has_permissions(manage_guild=True)
    async def reroll(ctx, gid: int):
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

        # fetch message and reroll
        guild = ctx.guild
        channel = guild.get_channel(row['channel_id'])
        if channel is None:
            await ctx.send('Channel not found.')
            return
        try:
            message = await channel.fetch_message(row['message_id'])
        except Exception:
            await ctx.send('Message not found.')
            return

        winners = []
        for react in message.reactions:
            if str(react.emoji) == REACT_EMOJI:
                users = await react.users().flatten()
                users = [u for u in users if not u.bot]
                if users:
                    count = min(int(row.get('winners', 1)), len(users))
                    winners = random.sample(users, count)
                break

        if winners:
            mentions = ', '.join(w.mention for w in winners)
            await channel.send(f'Reroll winners: {mentions} (Prize: {row["prize"]})')
            await ctx.send('Reroll complete.')
        else:
            await ctx.send('No valid entrants to pick winners from.')

    @giveaway.command(name='list')
    async def list_cmd(ctx):
        async with aiosqlite.connect(DB_PATH) as conn:
            conn.row_factory = aiosqlite.Row
            cur = await conn.execute('SELECT * FROM giveaways WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
            if not rows:
                await ctx.send('No giveaways for this server.')
                return
            lines = []
            for r in rows:
                status = 'Ended' if r['ended'] else f'Ends <t:{r["end_ts"]}:R>'
                lines.append(f'ID {r["id"]}: {r["prize"]} — {status} — winners: {r["winners"]}')
            await ctx.send('\n'.join(lines))


async def setup(bot: commands.Bot):
    await _init_db()
    _setup_commands(bot)

    # load active giveaways and schedule them
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM giveaways WHERE ended=0')
        rows = await cur.fetchall()
        for row in rows:
            asyncio.create_task(_schedule_giveaway(bot, dict(row)))
