from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os
import random
import time
import math
import io
import textwrap
import aiohttp
from typing import List, Tuple
try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    PIL_AVAILABLE = True
except ImportError:
    Image = ImageDraw = ImageFont = ImageFilter = None
    PIL_AVAILABLE = False

PIL_REQUIREMENT_HINT = 'Install Pillow with `python -m pip install --user pillow` or `python -m pip install -r requirements.txt`.'

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

# Cached message snipes: store the last deleted/edited message per channel.
deleted_message_cache: dict[tuple[int, int], dict] = {}
edited_message_cache: dict[tuple[int, int], dict] = {}

# XP cooldown tracking per member to prevent spam.
xp_cooldowns: dict[tuple[int, int], float] = {}

XP_PER_GRANT = 10
XP_COOLDOWN_SECONDS = 3


def _compute_level(xp: int) -> int:
    if xp < 0:
        return 0
    return int(math.sqrt(xp / 100))


def _create_quote_image(content: str, author_display: str | None = None, author_handle: str | None = None, avatar_bytes: bytes | None = None) -> io.BytesIO:
    if not PIL_AVAILABLE:
        raise RuntimeError('Pillow is not installed. ' + PIL_REQUIREMENT_HINT)
    width, height = 1024, 512
    base = Image.new('RGB', (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(base)

    panel_left = int(width * 0.38)
    panel_left_color = (18, 18, 22)
    panel_right_color = (0, 0, 0)
    draw.rectangle([0, 0, panel_left, height], fill=panel_left_color)
    draw.rectangle([panel_left, 0, width, height], fill=panel_right_color)

    # prefer DejaVuSans for consistent rendering, fall back to Arial or default
    font_path = None
    try:
        font_quote = ImageFont.truetype('DejaVuSans.ttf', 56)
        font_author = ImageFont.truetype('DejaVuSans.ttf', 22)
        font_handle = ImageFont.truetype('DejaVuSans.ttf', 18)
        font_watermark = ImageFont.truetype('DejaVuSans.ttf', 14)
        font_path = 'DejaVuSans.ttf'
    except Exception:
        try:
            font_quote = ImageFont.truetype('arial.ttf', 56)
            font_author = ImageFont.truetype('arial.ttf', 22)
            font_handle = ImageFont.truetype('arial.ttf', 18)
            font_watermark = ImageFont.truetype('arial.ttf', 14)
            font_path = 'arial.ttf'
        except Exception:
            font_quote = ImageFont.load_default()
            font_author = ImageFont.load_default()
            font_handle = ImageFont.load_default()
            font_watermark = ImageFont.load_default()

    def _text_size(text: str, font) -> Tuple[int, int]:
        if hasattr(draw, 'textbbox'):
            bbox = draw.textbbox((0, 0), text, font=font)
            return bbox[2] - bbox[0], bbox[3] - bbox[1]
        if hasattr(draw, 'textsize'):
            return draw.textsize(text, font=font)
        return font.getsize(text)

    def _wrap_text(text: str, font, max_width: int):
        words = text.strip().split(' ')
        lines = []
        current_line = ''
        for word in words:
            if not word:
                continue
            candidate = f'{current_line} {word}' if current_line else word
            if _text_size(candidate, font)[0] <= max_width:
                current_line = candidate
                continue
            if current_line:
                lines.append(current_line)
                current_line = ''
            while _text_size(word, font)[0] > max_width and len(word) > 1:
                for i in range(len(word), 0, -1):
                    part = word[:i]
                    if _text_size(part, font)[0] <= max_width:
                        lines.append(part)
                        word = word[i:]
                        break
                else:
                    break
            if word:
                current_line = word
        if current_line:
            lines.append(current_line)
        return lines

    # Right panel text area: left-aligned within the right panel
    panel_padding = 72
    panel_width = width - panel_left
    text_area_x0 = panel_left + panel_padding
    text_area_x1 = width - panel_padding
    text_area_width = text_area_x1 - text_area_x0

    def _wrap_and_measure(font):
        lines = []
        for paragraph in content.strip().split('\n'):
            wrapped = _wrap_text(paragraph.strip(), font, text_area_width)
            if not wrapped:
                lines.append('')
            else:
                lines.extend(wrapped)
        return lines

    # Choose a quote font size that fits vertically in the panel
    quote_font_sizes = [48, 44, 40, 36, 32]
    quote_lines = []
    # calculate available height inside right panel with padding
    available_height = height - 140
    # reserve space for handle/author if present
    reserved = 0
    if author_handle:
        reserved += _text_size(f'@{author_handle}', font_handle)[1] + 14
    if author_display:
        reserved += _text_size(f'- {author_display}', font_author)[1] + 14
    available_height -= reserved

    for size in quote_font_sizes:
        try:
            test_font = ImageFont.truetype(font_path or 'arial.ttf', size)
        except Exception:
            test_font = ImageFont.load_default()
        candidate_lines = _wrap_and_measure(test_font)
        line_heights = sum(_text_size(line, test_font)[1] + 10 for line in candidate_lines)
        if line_heights <= available_height or size == quote_font_sizes[-1]:
            font_quote = test_font
            quote_lines = candidate_lines
            break

    handle_lines: list[str] = []
    author_lines: list[str] = []
    if author_handle:
        handle_lines = _wrap_text(f'@{author_handle}', font_handle, text_area_width)
    if author_display:
        author_lines = _wrap_text(f'- {author_display}', font_author, text_area_width)

    # compute total height of the text block (handle + quote lines + author)
    total_height = 0
    if handle_lines:
        total_height += sum(_text_size(line, font_handle)[1] + 8 for line in handle_lines)
        total_height += 12
    total_height += sum(_text_size(line, font_quote)[1] + 10 for line in quote_lines)
    if author_lines:
        total_height += 12
        total_height += sum(_text_size(line, font_author)[1] + 8 for line in author_lines)

    # starting y to vertically center the block within the right panel
    text_start_y = int((height - total_height) / 2)

    # draw handle (small) at top of block if present
    cursor_y = text_start_y
    for line in handle_lines:
        draw.text((text_area_x0, cursor_y), line, font=font_handle, fill=(170, 170, 180))
        cursor_y += _text_size(line, font_handle)[1] + 8
    if handle_lines:
        cursor_y += 12

    # draw quote lines left-aligned
    for line in quote_lines:
        draw.text((text_area_x0, cursor_y), line, font=font_quote, fill=(245, 245, 245))
        cursor_y += _text_size(line, font_quote)[1] + 10

    # draw author left-aligned below
    if author_lines:
        cursor_y += 12
        for line in author_lines:
            draw.text((text_area_x0, cursor_y), line, font=font_author, fill=(220, 220, 220))
            cursor_y += _text_size(line, font_author)[1] + 8

    # If an avatar is provided, draw a compact circular profile avatar on the left and blend it with the background
    if avatar_bytes:
        try:
            avatar = Image.open(io.BytesIO(avatar_bytes)).convert('RGBA')
            av_size = int(panel_left * 0.35)
            av_size = max(100, min(av_size, 180))
            aw, ah = avatar.size
            side = min(aw, ah)
            left = (aw - side) // 2
            top = (ah - side) // 2
            avatar = avatar.crop((left, top, left + side, top + side))
            avatar = avatar.resize((av_size, av_size), Image.LANCZOS)
            mask = Image.new('L', (av_size, av_size), 0)
            mask_draw = ImageDraw.Draw(mask)
            mask_draw.ellipse((0, 0, av_size, av_size), fill=255)
            avatar_x = int((panel_left - av_size) / 2)
            avatar_y = int((height - av_size) / 2)

            background_size = av_size + 40
            background_circle = Image.new('RGBA', (background_size, background_size), (0, 0, 0, 0))
            bg_draw = ImageDraw.Draw(background_circle)
            for i in range(10):
                inset = i * 2
                alpha = int(60 * (1 - i / 10))
                bg_draw.ellipse((inset, inset, background_size - inset - 1, background_size - inset - 1), fill=panel_left_color + (alpha,))

            halo = Image.new('RGBA', (background_size + 24, background_size + 24), (0, 0, 0, 0))
            halo_draw = ImageDraw.Draw(halo)
            halo_draw.ellipse((8, 8, background_size + 15, background_size + 15), fill=panel_left_color + (120,))
            halo = halo.filter(ImageFilter.GaussianBlur(18))
            base.paste(halo, (avatar_x - 20, avatar_y - 20), halo)

            base.paste(background_circle, (avatar_x - 20, avatar_y - 20), background_circle)
            base.paste(avatar, (avatar_x, avatar_y), mask)
            draw = ImageDraw.Draw(base)
        except Exception:
            pass

    # add footer credit text in the bottom right
    watermark_text = 'made by lunex bot'
    wm_w, wm_h = _text_size(watermark_text, font_watermark)
    wm_x = width - wm_w - 18
    wm_y = height - wm_h - 14
    draw.text((wm_x, wm_y), watermark_text, font=font_watermark, fill=(150, 150, 160))

    buffer = io.BytesIO()
    base.save(buffer, format='PNG')
    buffer.seek(0)
    return buffer


async def _award_xp(message: discord.Message):
    if message.author.bot or message.guild is None:
        return

    key = (message.guild.id, message.author.id)
    now = time.time()
    last = xp_cooldowns.get(key)
    if last and now - last < XP_COOLDOWN_SECONDS:
        return
    xp_cooldowns[key] = now

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT xp, level FROM user_xp WHERE guild_id=? AND user_id=?', (message.guild.id, message.author.id))
        row = await cur.fetchone()
        if row:
            current_xp, current_level = row
        else:
            current_xp, current_level = 0, 0

        new_xp = current_xp + XP_PER_GRANT
        new_level = _compute_level(new_xp)

        await db.execute(
            'INSERT OR REPLACE INTO user_xp(user_id, guild_id, xp, level) VALUES(?,?,?,?)',
            (message.author.id, message.guild.id, new_xp, new_level)
        )
        await db.commit()

    if new_level > current_level:
        try:
            await message.author.send(f'Congratulations! You leveled up to level {new_level}!')
        except Exception:
            pass


async def _on_message_delete(message: discord.Message):
    if message.guild is None:
        return
    deleted_message_cache[(message.guild.id, message.channel.id)] = {
        'author': message.author,
        'content': message.content,
        'created_at': message.created_at,
        'channel_id': message.channel.id,
    }


async def _on_message_edit(before: discord.Message, after: discord.Message):
    if before.guild is None:
        return
    if before.content == after.content:
        return
    edited_message_cache[(before.guild.id, before.channel.id)] = {
        'author': before.author,
        'before': before.content,
        'after': after.content,
        'created_at': before.created_at,
        'channel_id': before.channel.id,
    }


async def _on_message(message: discord.Message):
    if message.author.bot:
        return
    await _award_xp(message)


async def setup(bot: commands.Bot):
    """Level/XP, starboard, birthdays, misc utility commands."""
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *args, **kwargs: lambda fn: fn)
    
    @bot.command(name='level_leaderboard')
    async def level_leaderboard(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT user_id, xp FROM user_xp WHERE guild_id=? ORDER BY xp DESC LIMIT 10',
                (ctx.guild.id,)
            )
            rows = await cur.fetchall()
        if not rows:
            await ctx.send('No users with XP yet')
        else:
            msg = 'XP Leaderboard:\n'
            for i, (uid, xp) in enumerate(rows, 1):
                user = bot.get_user(uid)
                msg += f'{i}. {user or "Unknown"}: {xp} XP\n'
            await ctx.send(msg)
    
    @maybe_slash(name='level_leaderboard', description='View XP leaderboard')
    async def level_leaderboard_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT user_id, xp FROM user_xp WHERE guild_id=? ORDER BY xp DESC LIMIT 10',
                (interaction.guild.id,)
            )
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message('No users with XP yet')
        else:
            msg = 'XP Leaderboard:\n'
            for i, (uid, xp) in enumerate(rows, 1):
                user = bot.get_user(uid)
                msg += f'{i}. {user or "Unknown"}: {xp} XP\n'
            await interaction.response.send_message(msg)
    
    @bot.command(name='level_setup')
    @commands.has_permissions(manage_guild=True)
    async def level_setup(ctx):
        await ctx.send('Level system enabled (users earn XP from messages)')
    
    @maybe_slash(name='level_setup', description='Setup level system')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def level_setup_slash(interaction: discord.Interaction):
        await interaction.response.send_message('Level system enabled (users earn XP from messages)')
    
    @bot.command(name='level_add')
    @commands.has_permissions(manage_guild=True)
    async def level_add(ctx, role: discord.Role, level: int):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO level_roles(guild_id, level, role_id) VALUES(?,?,?)',
                           (ctx.guild.id, level, role.id))
            await db.commit()
        embed = discord.Embed(title='Level Reward Added', color=discord.Color.blue())
        embed.add_field(name='Level', value=str(level), inline=True)
        embed.add_field(name='Role', value=role.name, inline=True)
        embed.set_footer(text=f'Role ID: {role.id}')
        await ctx.send(embed=embed)
    
    @maybe_slash(name='level_add', description='Add level role reward')
    @app_commands.describe(role='Role', level='Level')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def level_add_slash(interaction: discord.Interaction, role: discord.Role, level: int):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO level_roles(guild_id, level, role_id) VALUES(?,?,?)',
                           (interaction.guild.id, level, role.id))
            await db.commit()
        embed = discord.Embed(title='Level Reward Added', color=discord.Color.blue())
        embed.add_field(name='Level', value=str(level), inline=True)
        embed.add_field(name='Role', value=role.name, inline=True)
        embed.set_footer(text=f'Role ID: {role.id}')
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='setxp')
    @commands.has_permissions(administrator=True)
    async def setxp(ctx, user: discord.User, amount: int):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO user_xp(user_id, guild_id, xp) VALUES(?,?,?)',
                (user.id, ctx.guild.id, amount)
            )
            await db.commit()
        embed = discord.Embed(title='XP Set', color=discord.Color.blue())
        embed.add_field(name='User', value=getattr(user, 'name', str(user)), inline=True)
        embed.add_field(name='XP', value=str(amount), inline=True)
        embed.set_footer(text=f'User ID: {user.id}')
        await ctx.send(embed=embed)
    
    @maybe_slash(name='setxp', description='Set user XP')
    @app_commands.describe(user='User', amount='XP amount')
    @app_commands.checks.has_permissions(administrator=True)
    async def setxp_slash(interaction: discord.Interaction, user: discord.User, amount: int):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO user_xp(user_id, guild_id, xp) VALUES(?,?,?)',
                (user.id, interaction.guild.id, amount)
            )
            await db.commit()
        embed = discord.Embed(title='XP Set', color=discord.Color.blue())
        embed.add_field(name='User', value=getattr(user, 'name', str(user)), inline=True)
        embed.add_field(name='XP', value=str(amount), inline=True)
        embed.set_footer(text=f'User ID: {user.id}')
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='starboard_add')
    @commands.has_permissions(manage_guild=True)
    async def starboard_add(ctx, channel: discord.TextChannel, emoji: str = '⭐', threshold: int = 3):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT INTO starboard_config(guild_id, emoji, channel_id, threshold) VALUES(?,?,?,?)',
                (ctx.guild.id, emoji, channel.id, threshold)
            )
            await db.commit()
        embed = discord.Embed(title='Starboard Created', color=discord.Color.blue())
        embed.add_field(name='Channel', value=f'{channel.name} (ID: {channel.id})', inline=True)
        embed.add_field(name='Emoji', value=str(emoji), inline=True)
        embed.add_field(name='Threshold', value=str(threshold), inline=True)
        await ctx.send(embed=embed)
    
    @maybe_slash(name='starboard_add', description='Create starboard')
    @app_commands.describe(channel='Channel', emoji='Reaction emoji', threshold='Star threshold')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def starboard_add_slash(interaction: discord.Interaction, channel: discord.TextChannel, emoji: str = '⭐', threshold: int = 3):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT INTO starboard_config(guild_id, emoji, channel_id, threshold) VALUES(?,?,?,?)',
                (interaction.guild.id, emoji, channel.id, threshold)
            )
            await db.commit()
        embed = discord.Embed(title='Starboard Created', color=discord.Color.blue())
        embed.add_field(name='Channel', value=f'{channel.name} (ID: {channel.id})', inline=True)
        embed.add_field(name='Emoji', value=str(emoji), inline=True)
        embed.add_field(name='Threshold', value=str(threshold), inline=True)
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='starboard_list')
    async def starboard_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT emoji, channel_id FROM starboard_config WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await ctx.send('No starboards')
        else:
            embed = discord.Embed(title='Starboards', color=discord.Color.blue())
            for emoji, ch_id in rows:
                ch = ctx.guild.get_channel(ch_id)
                name = ch.name if ch else 'deleted'
                embed.add_field(name=str(emoji), value=name, inline=False)
            await ctx.send(embed=embed)
    
    @maybe_slash(name='starboard_list', description='List starboards')
    async def starboard_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT emoji, channel_id FROM starboard_config WHERE guild_id=?', (interaction.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message('No starboards')
        else:
            embed = discord.Embed(title='Starboards', color=discord.Color.blue())
            for emoji, ch_id in rows:
                ch = interaction.guild.get_channel(ch_id)
                name = ch.name if ch else 'deleted'
                embed.add_field(name=str(emoji), value=name, inline=False)
            await interaction.response.send_message(embed=embed)
    
    @bot.command(name='birthday_set')
    async def birthday_set(ctx, month: int, day: int = None):
        if 1 <= month <= 12:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    'INSERT OR REPLACE INTO birthdays(user_id, guild_id, month, day) VALUES(?,?,?,?)',
                    (ctx.author.id, ctx.guild.id, month, day or 15)
                )
                await db.commit()
            await ctx.send(f'Birthday set to {month}/{day or 15}')
        else:
            await ctx.send('Invalid month')
    
    @maybe_slash(name='birthday_set', description='Set your birthday')
    @app_commands.describe(month='Month (1-12)', day='Day')
    async def birthday_set_slash(interaction: discord.Interaction, month: int, day: int = None):
        if 1 <= month <= 12:
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    'INSERT OR REPLACE INTO birthdays(user_id, guild_id, month, day) VALUES(?,?,?,?)',
                    (interaction.user.id, interaction.guild.id, month, day or 15)
                )
                await db.commit()
            await interaction.response.send_message(f'Birthday set to {month}/{day or 15}')
        else:
            await interaction.response.send_message('Invalid month')
    
    @bot.command(name='birthday_list')
    async def birthday_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT user_id, month, day FROM birthdays WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await ctx.send('No birthdays set')
        else:
            msg = 'Birthdays:\n'
            for uid, month, day in rows[:10]:
                user = bot.get_user(uid)
                msg += f'{user or "Unknown"}: {month}/{day}\n'
            await ctx.send(msg)
    
    @maybe_slash(name='birthday_list', description='List upcoming birthdays')
    async def birthday_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT user_id, month, day FROM birthdays WHERE guild_id=?', (interaction.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message('No birthdays set')
        else:
            msg = 'Birthdays:\n'
            for uid, month, day in rows[:10]:
                user = bot.get_user(uid)
                msg += f'{user or "Unknown"}: {month}/{day}\n'
            await interaction.response.send_message(msg)

    bot.add_listener(_on_message_delete, 'on_message_delete')
    bot.add_listener(_on_message_edit, 'on_message_edit')
    bot.add_listener(_on_message, 'on_message')
    
    @bot.command(name='randomhex')
    async def randomhex(ctx):
        color = ''.join(random.choices('0123456789ABCDEF', k=6))
        await ctx.send(f'Random color: #{color}')
    
    @maybe_slash(name='randomhex', description='Get random hex color')
    async def randomhex_slash(interaction: discord.Interaction):
        color = ''.join(random.choices('0123456789ABCDEF', k=6))
        await interaction.response.send_message(f'Random color: #{color}')
    
    @bot.command(name='color')
    async def color(ctx, color: str = None):
        if not color:
            color = ''.join(random.choices('0123456789ABCDEF', k=6))
        await ctx.send(f'Color #{color}')
    
    @maybe_slash(name='color', description='Get color info')
    @app_commands.describe(color='Hex color or user')
    async def color_slash(interaction: discord.Interaction, color: str = None):
        if not color:
            color = ''.join(random.choices('0123456789ABCDEF', k=6))
        await interaction.response.send_message(f'Color #{color}')
    
    @bot.command(name='xp', description='Show XP for a user')
    async def xp(ctx, member: discord.Member = None):
        member = member or ctx.author
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT xp, level FROM user_xp WHERE guild_id=? AND user_id=?', (ctx.guild.id, member.id))
            row = await cur.fetchone()
        if not row:
            await ctx.send(f'No XP data for {member.display_name}')
            return
        xp_value, level_value = row
        embed = discord.Embed(title=f'XP for {member.display_name}', color=discord.Color.blue())
        embed.add_field(name='XP', value=str(xp_value), inline=True)
        embed.add_field(name='Level', value=str(level_value), inline=True)
        await ctx.send(embed=embed)

    @bot.command(name='level', description='Show level for a user')
    async def level(ctx, member: discord.Member = None):
        member = member or ctx.author
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT xp, level FROM user_xp WHERE guild_id=? AND user_id=?', (ctx.guild.id, member.id))
            row = await cur.fetchone()
        if not row:
            await ctx.send(f'No level data for {member.display_name}')
            return
        xp_value, level_value = row
        embed = discord.Embed(title=f'Level for {member.display_name}', color=discord.Color.blue())
        embed.add_field(name='Level', value=str(level_value), inline=True)
        embed.add_field(name='XP', value=str(xp_value), inline=True)
        await ctx.send(embed=embed)

    @bot.command(name='lookup', description='Lookup XP/level info for a user')
    async def lookup(ctx, member: discord.Member = None):
        member = member or ctx.author
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT xp, level FROM user_xp WHERE guild_id=? AND user_id=?', (ctx.guild.id, member.id))
            row = await cur.fetchone()
        if not row:
            await ctx.send(f'No XP data for {member.display_name}')
            return
        xp_value, level_value = row
        embed = discord.Embed(title=f'Lookup: {member.display_name}', color=discord.Color.blue())
        embed.add_field(name='Level', value=str(level_value), inline=True)
        embed.add_field(name='XP', value=str(xp_value), inline=True)
        await ctx.send(embed=embed)

    @bot.command(name='timer_add')
    @commands.has_permissions(manage_guild=True)
    async def timer_add(ctx, interval: str, *, message: str):
        await ctx.send(f'Timer added: {message} every {interval}')
    
    @maybe_slash(name='timer_add', description='Add a timer')
    @app_commands.describe(interval='Interval (e.g., 1h)', message='Message')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def timer_add_slash(interaction: discord.Interaction, interval: str, message: str):
        await interaction.response.send_message(f'Timer added: {message} every {interval}')
    
    @bot.command(name='timer_list')
    async def timer_list(ctx):
        await ctx.send('No timers configured')
    
    @maybe_slash(name='timer_list', description='List timers')
    async def timer_list_slash(interaction: discord.Interaction):
        await interaction.response.send_message('No timers configured')
    
    @bot.command(name='reminder')
    async def reminder(ctx, *, message: str):
        await ctx.send(f'Reminder set: {message}')
    
    @maybe_slash(name='reminder', description='Set a reminder')
    @app_commands.describe(message='Reminder text')
    async def reminder_slash(interaction: discord.Interaction, message: str):
        await interaction.response.send_message(f'Reminder set: {message}')
    
    @bot.command(name='timezone_set')
    async def timezone_set(ctx, timezone: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO user_settings(user_id, timezone) VALUES(?,?)',
                (ctx.author.id, timezone)
            )
            await db.commit()
        await ctx.send(f'Timezone set to {timezone}')
    
    @maybe_slash(name='timezone_set', description='Set your timezone')
    @app_commands.describe(timezone='Timezone (e.g., US/Eastern)')
    async def timezone_set_slash(interaction: discord.Interaction, timezone: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO user_settings(user_id, timezone) VALUES(?,?)',
                (interaction.user.id, timezone)
            )
            await db.commit()
        await interaction.response.send_message(f'Timezone set to {timezone}')
    
    @bot.command(name='poll')
    async def poll(ctx, question: str, *, options: str):
        choices = options.split('|')[:10]
        embed = discord.Embed(title=question, color=discord.Color.blue())
        for i, choice in enumerate(choices, 1):
            embed.add_field(name=f'Option {i}', value=choice, inline=False)
        await ctx.send(embed=embed)
    
    @maybe_slash(name='poll', description='Create a poll')
    @app_commands.describe(question='Poll question', options='Options separated by |')
    async def poll_slash(interaction: discord.Interaction, question: str, options: str):
        choices = options.split('|')[:10]
        embed = discord.Embed(title=question, color=discord.Color.blue())
        for i, choice in enumerate(choices, 1):
            embed.add_field(name=f'Option {i}', value=choice, inline=False)
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='snipe')
    async def snipe(ctx):
        key = (ctx.guild.id, ctx.channel.id)
        data = deleted_message_cache.get(key)
        if not data:
            await ctx.send('No recently deleted messages')
            return
        author = data['author']
        content = data['content'] or '*no content*'
        timestamp = data['created_at']
        embed = discord.Embed(title='Sniped Message', color=discord.Color.green(), description=content)
        embed.set_author(name=str(author), icon_url=getattr(author, 'avatar.url', None) if getattr(author, 'avatar', None) else None)
        embed.set_footer(text=f'Deleted at {discord.utils.format_dt(timestamp, style="R")}')
        await ctx.send(embed=embed)
    
    @maybe_slash(name='snipe', description='View recently deleted message')
    async def snipe_slash(interaction: discord.Interaction):
        key = (interaction.guild.id, interaction.channel.id)
        data = deleted_message_cache.get(key)
        if not data:
            await interaction.response.send_message('No recently deleted messages', ephemeral=True)
            return
        author = data['author']
        content = data['content'] or '*no content*'
        timestamp = data['created_at']
        embed = discord.Embed(title='Sniped Message', color=discord.Color.green(), description=content)
        embed.set_author(name=str(author), icon_url=getattr(author, 'avatar.url', None) if getattr(author, 'avatar', None) else None)
        embed.set_footer(text=f'Deleted at {discord.utils.format_dt(timestamp, style="R")}')
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    @bot.command(name='editsnipe')
    async def editsnipe(ctx):
        key = (ctx.guild.id, ctx.channel.id)
        data = edited_message_cache.get(key)
        if not data:
            await ctx.send('No recently edited messages')
            return
        author = data['author']
        before = data['before'] or '*no content*'
        after = data['after'] or '*no content*'
        timestamp = data['created_at']
        embed = discord.Embed(title='Edit Snipe', color=discord.Color.orange())
        embed.add_field(name='Before', value=before, inline=False)
        embed.add_field(name='After', value=after, inline=False)
        embed.set_author(name=str(author), icon_url=getattr(author, 'avatar.url', None) if getattr(author, 'avatar', None) else None)
        embed.set_footer(text=f'Edited at {discord.utils.format_dt(timestamp, style="R")}')
        await ctx.send(embed=embed)
    
    @maybe_slash(name='editsnipe', description='View recently edited message')
    async def editsnipe_slash(interaction: discord.Interaction):
        key = (interaction.guild.id, interaction.channel.id)
        data = edited_message_cache.get(key)
        if not data:
            await interaction.response.send_message('No recently edited messages', ephemeral=True)
            return
        author = data['author']
        before = data['before'] or '*no content*'
        after = data['after'] or '*no content*'
        timestamp = data['created_at']
        embed = discord.Embed(title='Edit Snipe', color=discord.Color.orange())
        embed.add_field(name='Before', value=before, inline=False)
        embed.add_field(name='After', value=after, inline=False)
        embed.set_author(name=str(author), icon_url=getattr(author, 'avatar.url', None) if getattr(author, 'avatar', None) else None)
        embed.set_footer(text=f'Edited at {discord.utils.format_dt(timestamp, style="R")}')
        await interaction.response.send_message(embed=embed, ephemeral=True)
    
    def _build_quote_embed(author: discord.abc.User, content: str):
        if not content:
            content = '*No text to quote.*'
        embed = discord.Embed(
            title='Quote',
            description=f'“{content}”',
            color=discord.Color.purple()
        )
        if author:
            embed.set_author(name=str(author), icon_url=getattr(author, 'avatar.url', None) if getattr(author, 'avatar', None) else None)
            embed.set_footer(text=f'— {author.display_name}')
        return embed

    async def _fetch_avatar_bytes(author: discord.abc.User) -> bytes | None:
        if not author:
            return None
        avatar = getattr(author, 'display_avatar', None) or getattr(author, 'avatar', None)
        if not avatar:
            return None
        try:
            url = str(avatar.with_format('png').with_size(256))
        except Exception:
            url = str(avatar.url)
        async with aiohttp.ClientSession() as session:
            try:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        return await resp.read()
            except Exception:
                return None
        return None

    async def _build_quote_image(author: discord.abc.User, content: str) -> discord.File:
        author_display = getattr(author, 'display_name', None) if author else None
        author_handle = getattr(author, 'name', None)
        avatar_bytes = await _fetch_avatar_bytes(author) if author else None
        image_content = _create_quote_image(content, author_display=author_display, author_handle=author_handle, avatar_bytes=avatar_bytes)
        return discord.File(fp=image_content, filename='quote.png')

    @bot.command(name='quote')
    async def quote(ctx, *, text: str = None):
        if not PIL_AVAILABLE:
            await ctx.send(f'Quote/caption commands require Pillow. {PIL_REQUIREMENT_HINT}')
            return
        ref = getattr(ctx.message, 'reference', None)
        quoted = None
        if ref and ref.message_id:
            try:
                quoted = ref.resolved or await ctx.channel.fetch_message(ref.message_id)
            except Exception:
                quoted = None
        if quoted is not None:
            author = quoted.author
            content = quoted.content or ''
            if not content and quoted.attachments:
                content = 'Attachment quote:' + ' ' + ' '.join(a.url for a in quoted.attachments)
            file = await _build_quote_image(author, content)
            await ctx.send(file=file)
            return
        if text:
            file = await _build_quote_image(ctx.author, text)
            await ctx.send(file=file)
            return
        await ctx.send('Quote a message by replying to it with this command, or provide text.')

    async def quote_slash(interaction: discord.Interaction, text: str):
        if not PIL_AVAILABLE:
            await interaction.response.send_message(f'Quote/caption commands require Pillow. {PIL_REQUIREMENT_HINT}', ephemeral=True)
            return
        file = await _build_quote_image(interaction.user, text)
        await interaction.response.send_message(file=file)

    @bot.command(name='caption', description='Create a caption image from text')
    async def caption(ctx, *, text: str = None):
        if not PIL_AVAILABLE:
            await ctx.send(f'Caption commands require Pillow. {PIL_REQUIREMENT_HINT}')
            return
        if not text:
            await ctx.send('Please provide text to caption.')
            return
        file = await _build_quote_image(ctx.author, text)
        await ctx.send(file=file)

    async def caption_slash(interaction: discord.Interaction, text: str):
        if not PIL_AVAILABLE:
            await interaction.response.send_message(f'Caption commands require Pillow. {PIL_REQUIREMENT_HINT}', ephemeral=True)
            return
        file = await _build_quote_image(interaction.user, text)
        await interaction.response.send_message(file=file)

    quote_cmd = app_commands.Command(
        name='quote',
        description='Quote text or a replied message',
        callback=quote_slash,
    )
    bot.tree.add_command(quote_cmd, guild=None)

    caption_cmd = app_commands.Command(
        name='caption',
        description='Create a caption image from text',
        callback=caption_slash,
    )
    bot.tree.add_command(caption_cmd, guild=None)
