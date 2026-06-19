from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def _get_antinuke_enabled(guild_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT enabled FROM antinuke_config WHERE guild_id=?', (guild_id,))
        row = await cur.fetchone()
        return bool(row[0]) if row else False

async def _set_antinuke_enabled(guild_id: int, enabled: bool):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('INSERT OR REPLACE INTO antinuke_config (guild_id, enabled) VALUES (?, ?)', (guild_id, int(enabled)))
        await db.commit()

async def _is_antinuke_admin(guild_id: int, user_id: int) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT 1 FROM antinuke_admins WHERE guild_id=? AND user_id=?', (guild_id, user_id))
        return bool(await cur.fetchone())

async def _add_antinuke_admin(guild_id: int, user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('INSERT OR IGNORE INTO antinuke_admins (guild_id, user_id) VALUES (?, ?)', (guild_id, user_id))
        await db.commit()

async def _remove_antinuke_admin(guild_id: int, user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('DELETE FROM antinuke_admins WHERE guild_id=? AND user_id=?', (guild_id, user_id))
        await db.commit()

async def _get_mod_log_channel(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT mod_log_channel FROM guild_settings WHERE guild_id=?', (guild_id,))
        row = await cur.fetchone()
        return row[0] if row else None

async def _log_mod_action(guild: discord.Guild, message: str):
    channel_id = await _get_mod_log_channel(guild.id)
    if not channel_id:
        return
    channel = guild.get_channel(channel_id)
    if channel:
        try:
            await channel.send(message)
        except Exception:
            pass

async def setup(bot: commands.Bot):
    """Advanced features: antinuke, antiraid, filters, settings."""
    
    @bot.command(name='antinuke_enable')
    @commands.has_permissions(administrator=True)
    async def antinuke_enable(ctx):
        await _set_antinuke_enabled(ctx.guild.id, True)
        await ctx.send('Antinuke system enabled')
    
    @bot.tree.command(name='antinuke_enable', description='Enable antinuke system')
    @app_commands.checks.has_permissions(administrator=True)
    async def antinuke_enable_slash(interaction: discord.Interaction):
        await _set_antinuke_enabled(interaction.guild.id, True)
        await interaction.response.send_message('Antinuke system enabled')
    
    @bot.command(name='antinuke_disable')
    @commands.has_permissions(administrator=True)
    async def antinuke_disable(ctx):
        await _set_antinuke_enabled(ctx.guild.id, False)
        await ctx.send('Antinuke system disabled')
    
    @bot.tree.command(name='antinuke_disable', description='Disable antinuke')
    @app_commands.checks.has_permissions(administrator=True)
    async def antinuke_disable_slash(interaction: discord.Interaction):
        await _set_antinuke_enabled(interaction.guild.id, False)
        await interaction.response.send_message('Antinuke system disabled')
    
    @bot.command(name='antinuke_config')
    async def antinuke_config(ctx):
        enabled = await _get_antinuke_enabled(ctx.guild.id)
        await ctx.send(f"Antinuke is currently **{'enabled' if enabled else 'disabled'}**")

    @bot.tree.command(name='antinuke_config', description='View antinuke config')
    async def antinuke_config_slash(interaction: discord.Interaction):
        enabled = await _get_antinuke_enabled(interaction.guild.id)
        await interaction.response.send_message(f"Antinuke is currently **{'enabled' if enabled else 'disabled'}**")
    
    @bot.command(name='antinuke_admin')
    @commands.has_permissions(administrator=True)
    async def antinuke_admin(ctx, user: discord.User):
        await _add_antinuke_admin(ctx.guild.id, user.id)
        await ctx.send(f'Added {user.mention} as antinuke admin')
    
    @bot.tree.command(name='antinuke_admin', description='Add antinuke admin')
    @app_commands.describe(user='User')
    @app_commands.checks.has_permissions(administrator=True)
    async def antinuke_admin_slash(interaction: discord.Interaction, user: discord.User):
        await _add_antinuke_admin(interaction.guild.id, user.id)
        await interaction.response.send_message(f'Added {user.mention} as antinuke admin')
    
    async def _is_action_allowed(guild: discord.Guild, user: discord.User) -> bool:
        if not user:
            return False
        if user.id == guild.owner_id:
            return True
        if user.id == bot.user.id:
            return True
        if await _is_antinuke_admin(guild.id, user.id):
            return True
        member = guild.get_member(user.id)
        if member and member.guild_permissions.administrator:
            return True
        return False

    async def _find_audit_executor(guild: discord.Guild, action: discord.AuditLogAction, target_id: int):
        try:
            async for entry in guild.audit_logs(limit=5, action=action):
                if not entry.target:
                    continue
                entry_target_id = getattr(entry.target, 'id', None)
                if entry_target_id == target_id:
                    return entry.user
        except Exception:
            await _log_mod_action(guild, f'Anti-nuke: failed to inspect audit logs for {action}')
        return None

    async def _punish_executor(guild: discord.Guild, executor: discord.User, reason: str):
        if not executor or executor.id == guild.owner_id or executor.id == bot.user.id:
            return
        try:
            await guild.kick(executor, reason=reason)
            await _log_mod_action(guild, f'Anti-nuke: kicked {executor} for {reason}')
        except Exception:
            await _log_mod_action(guild, f'Anti-nuke attempted punishment but failed for {executor} ({reason})')

    async def _handle_antinuke(guild: discord.Guild, action: discord.AuditLogAction, target_id: int, description: str):
        try:
            if not await _get_antinuke_enabled(guild.id):
                return
            executor = await _find_audit_executor(guild, action, target_id)
            if not executor or await _is_action_allowed(guild, executor):
                return
            await _log_mod_action(guild, f'Anti-nuke triggered by {executor} ({description})')
            await _punish_executor(guild, executor, description)
        except Exception as e:
            await _log_mod_action(guild, f'Anti-nuke internal error: {e}')

    @bot.event
    async def on_guild_channel_delete(channel: discord.abc.GuildChannel):
        await _handle_antinuke(channel.guild, discord.AuditLogAction.channel_delete, channel.id, f'channel deleted: {channel.name}')

    @bot.event
    async def on_guild_channel_create(channel: discord.abc.GuildChannel):
        await _handle_antinuke(channel.guild, discord.AuditLogAction.channel_create, channel.id, f'channel created: {channel.name}')

    @bot.event
    async def on_guild_channel_update(before: discord.abc.GuildChannel, after: discord.abc.GuildChannel):
        await _handle_antinuke(before.guild, discord.AuditLogAction.channel_update, before.id, f'channel updated: {before.name}')

    @bot.event
    async def on_guild_role_delete(role: discord.Role):
        await _handle_antinuke(role.guild, discord.AuditLogAction.role_delete, role.id, f'role deleted: {role.name}')

    @bot.event
    async def on_guild_role_create(role: discord.Role):
        await _handle_antinuke(role.guild, discord.AuditLogAction.role_create, role.id, f'role created: {role.name}')

    @bot.event
    async def on_guild_role_update(before: discord.Role, after: discord.Role):
        await _handle_antinuke(before.guild, discord.AuditLogAction.role_update, before.id, f'role updated: {before.name}')

    @bot.event
    async def on_member_ban(guild: discord.Guild, user: discord.User):
        await _handle_antinuke(guild, discord.AuditLogAction.ban, user.id, f'user banned: {user}')

    @bot.command(name='antiraid_toggle')
    @commands.has_permissions(administrator=True)
    async def antiraid_toggle(ctx, status: str):
        await ctx.send(f'Antiraid set to **{status}**')
    
    @bot.tree.command(name='antiraid_toggle', description='Toggle antiraid')
    @app_commands.describe(status='Enable/disable')
    @app_commands.checks.has_permissions(administrator=True)
    async def antiraid_toggle_slash(interaction: discord.Interaction, status: str):
        await interaction.response.send_message(f'Antiraid set to **{status}**')
    
    @bot.command(name='antiraid_config')
    async def antiraid_config(ctx):
        await ctx.send('Antiraid is currently **disabled**')
    
    @bot.tree.command(name='antiraid_config', description='View antiraid config')
    async def antiraid_config_slash(interaction: discord.Interaction):
        await interaction.response.send_message('Antiraid is currently **disabled**')
    
    @bot.command(name='filter_add', aliases=['fa'])
    @commands.has_permissions(manage_guild=True)
    async def filter_add(ctx, word: str):
        word = word.strip().lower()
        if not word:
            return await ctx.send('Please provide a valid word to filter.')
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR IGNORE INTO filters(guild_id, word) VALUES(?,?)', (ctx.guild.id, word))
            await db.commit()
        await ctx.send(f'Added filter for "{word}"')
    
    @bot.tree.command(name='filter_add', description='Add filtered word')
    @app_commands.describe(word='Word to filter')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def filter_add_slash(interaction: discord.Interaction, word: str):
        word = word.strip().lower()
        if not word:
            return await interaction.response.send_message('Please provide a valid word to filter.', ephemeral=True)
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR IGNORE INTO filters(guild_id, word) VALUES(?,?)', (interaction.guild.id, word))
            await db.commit()
        await interaction.response.send_message(f'Added filter for "{word}"')
    
    @bot.command(name='filter_remove', aliases=['fr'])
    @commands.has_permissions(manage_guild=True)
    async def filter_remove(ctx, word: str):
        word = word.strip()
        if not word:
            return await ctx.send('Please provide a valid word to remove.')
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('DELETE FROM filters WHERE guild_id=? AND word=? COLLATE NOCASE', (ctx.guild.id, word))
            await db.commit()
        if cur.rowcount:
            await ctx.send(f'Removed filter for "{word}"')
        else:
            await ctx.send(f'No filter found for "{word}"')
    
    @bot.tree.command(name='filter_remove', description='Remove filtered word')
    @app_commands.describe(word='Word')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def filter_remove_slash(interaction: discord.Interaction, word: str):
        word = word.strip()
        if not word:
            return await interaction.response.send_message('Please provide a valid word to remove.', ephemeral=True)
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('DELETE FROM filters WHERE guild_id=? AND word=? COLLATE NOCASE', (interaction.guild.id, word))
            await db.commit()
        if cur.rowcount:
            await interaction.response.send_message(f'Removed filter for "{word}"')
        else:
            await interaction.response.send_message(f'No filter found for "{word}"')
    
    @bot.command(name='filter_list')
    async def filter_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT word FROM filters WHERE guild_id=?', (ctx.guild.id,))
            words = [row[0] for row in await cur.fetchall()]
        if not words:
            await ctx.send('No filtered words')
        else:
            await ctx.send(f'Filtered words: {", ".join(words[:20])}')
    
    @bot.tree.command(name='filter_list', description='List filtered words')
    async def filter_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT word FROM filters WHERE guild_id=?', (interaction.guild.id,))
            words = [row[0] for row in await cur.fetchall()]
        if not words:
            await interaction.response.send_message('No filtered words')
        else:
            await interaction.response.send_message(f'Filtered words: {", ".join(words[:20])}')
    
    @bot.command(name='settings_modlog')
    @commands.has_permissions(manage_guild=True)
    async def settings_modlog(ctx, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, mod_log_channel) VALUES(?,?)',
                           (ctx.guild.id, channel.id))
            await db.commit()
        await ctx.send(f'Mod log set to {channel.mention}')
    
    @bot.tree.command(name='settings_modlog', description='Set mod log channel')
    @app_commands.describe(channel='Channel')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def settings_modlog_slash(interaction: discord.Interaction, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, mod_log_channel) VALUES(?,?)',
                           (interaction.guild.id, channel.id))
            await db.commit()
        await interaction.response.send_message(f'Mod log set to {channel.mention}')
    
    @bot.command(name='settings_prefix')
    @commands.has_permissions(manage_guild=True)
    async def settings_prefix(ctx, prefix: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, prefix) VALUES(?,?)',
                           (ctx.guild.id, prefix))
            await db.commit()
        await ctx.send(f'Prefix set to `{prefix}`')
    
    @bot.tree.command(name='settings_prefix', description='Set server prefix')
    @app_commands.describe(prefix='New prefix')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def settings_prefix_slash(interaction: discord.Interaction, prefix: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, prefix) VALUES(?,?)',
                           (interaction.guild.id, prefix))
            await db.commit()
        await interaction.response.send_message(f'Prefix set to `{prefix}`')
    
    @bot.command(name='settings_jail')
    @commands.has_permissions(manage_guild=True)
    async def settings_jail(ctx, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, jail_channel) VALUES(?,?)',
                           (ctx.guild.id, channel.id))
            await db.commit()
        await ctx.send(f'Jail channel set to {channel.mention}')
    
    @bot.tree.command(name='settings_jail', description='Set jail channel')
    @app_commands.describe(channel='Channel')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def settings_jail_slash(interaction: discord.Interaction, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, jail_channel) VALUES(?,?)',
                           (interaction.guild.id, channel.id))
            await db.commit()
        await interaction.response.send_message(f'Jail channel set to {channel.mention}')
    
    @bot.command(name='autoreact_add')
    @commands.has_permissions(manage_guild=True)
    async def autoreact_add(ctx, keyword: str, reaction: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoreact(guild_id, keyword, reaction) VALUES(?,?,?)',
                           (ctx.guild.id, keyword, reaction))
            await db.commit()
        await ctx.send(f'Auto-reaction added: {keyword} → {reaction}')
    
    @bot.tree.command(name='autoreact_add', description='Add auto-reaction')
    @app_commands.describe(keyword='Keyword', reaction='Emoji')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def autoreact_add_slash(interaction: discord.Interaction, keyword: str, reaction: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoreact(guild_id, keyword, reaction) VALUES(?,?,?)',
                           (interaction.guild.id, keyword, reaction))
            await db.commit()
        await interaction.response.send_message(f'Auto-reaction added: {keyword} → {reaction}')
    
    @bot.command(name='autoreact_list')
    async def autoreact_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT keyword, reaction FROM autoreact WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await ctx.send('No auto-reactions')
        else:
            msg = '\n'.join([f'{kw} → {rxn}' for kw, rxn in rows[:10]])
            await ctx.send(msg)
    
    @bot.tree.command(name='autoreact_list', description='List auto-reactions')
    async def autoreact_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT keyword, reaction FROM autoreact WHERE guild_id=?', (interaction.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message('No auto-reactions')
        else:
            msg = '\n'.join([f'{kw} → {rxn}' for kw, rxn in rows[:10]])
            await interaction.response.send_message(msg)
    
    @bot.command(name='autoresponder_add')
    @commands.has_permissions(manage_guild=True)
    async def autoresponder_add(ctx, trigger: str, response: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoresponder(guild_id, trigger, response) VALUES(?,?,?)',
                           (ctx.guild.id, trigger, response))
            await db.commit()
        await ctx.send(f'Auto-response added for "{trigger}"')
    
    @bot.tree.command(name='autoresponder_add', description='Add auto-response')
    @app_commands.describe(trigger='Trigger word', response='Response text')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def autoresponder_add_slash(interaction: discord.Interaction, trigger: str, response: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoresponder(guild_id, trigger, response) VALUES(?,?,?)',
                           (interaction.guild.id, trigger, response))
            await db.commit()
        await interaction.response.send_message(f'Auto-response added for "{trigger}"')
    
    @bot.command(name='autoresponder_list')
    async def autoresponder_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT trigger FROM autoresponder WHERE guild_id=?', (ctx.guild.id,))
            triggers = [row[0] for row in await cur.fetchall()]
        if not triggers:
            await ctx.send('No auto-responses')
        else:
            await ctx.send(f'Auto-responses: {", ".join(triggers[:15])}')
    
    @bot.tree.command(name='autoresponder_list', description='List auto-responses')
    async def autoresponder_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT trigger FROM autoresponder WHERE guild_id=?', (interaction.guild.id,))
            triggers = [row[0] for row in await cur.fetchall()]
        if not triggers:
            await interaction.response.send_message('No auto-responses')
        else:
            await interaction.response.send_message(f'Auto-responses: {", ".join(triggers[:15])}')
