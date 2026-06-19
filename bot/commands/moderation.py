from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os
from datetime import datetime, timedelta

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def setup(bot: commands.Bot):
    """Moderation commands: ban, kick, mute, warn, purge, timeout, etc."""
    # Helper: role hierarchy checks
    async def _resolve_member(guild, user):
        if isinstance(user, discord.Member):
            return user
        m = guild.get_member(getattr(user, 'id', None))
        if m:
            return m
        try:
            return await guild.fetch_member(user.id)
        except Exception:
            return None

    def _can_act(invoker: discord.Member, target: discord.Member) -> bool:
        # Allow if invoker is guild owner
        try:
            if invoker == invoker.guild.owner:
                return True
        except Exception:
            pass
        # If same member, allow (self-targeting handled elsewhere)
        if invoker == target:
            return True
        # Can't act on the guild owner
        try:
            if target == invoker.guild.owner:
                return False
        except Exception:
            pass
        # Require invoker to have a higher top role than target
        try:
            return invoker.top_role.position > target.top_role.position
        except Exception:
            return False
    
    @bot.command(name='ban')
    @commands.has_permissions(ban_members=True)
    async def ban(ctx, user: discord.User = None, reason: str = None):
        user = user or ctx.author
        # If target is a guild member, enforce role hierarchy
        target_member = await _resolve_member(ctx.guild, user)
        if target_member and not _can_act(ctx.author, target_member):
            await ctx.send('You cannot ban someone with an equal or higher role than you.')
            return
        try:
            await ctx.guild.ban(user, reason=reason)
            await ctx.send(f'Banned {user} (reason: {reason})')
        except discord.Forbidden:
            await ctx.send('Cannot ban this user')
    
    @bot.tree.command(name='ban', description='Ban a user')
    @app_commands.describe(user='User to ban', reason='Ban reason')
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban_slash(interaction: discord.Interaction, user: discord.User, reason: str = None):
        try:
            await interaction.guild.ban(user, reason=reason)
            await interaction.response.send_message(f'Banned {user} (reason: {reason})')
        except discord.Forbidden:
            await interaction.response.send_message('Cannot ban this user')
    
    @bot.command(name='unban')
    @commands.has_permissions(ban_members=True)
    async def unban(ctx, user: discord.User = None):
        user = user or ctx.author
        try:
            await ctx.guild.unban(user)
            await ctx.send(f'Unbanned {user}')
        except:
            await ctx.send('Cannot unban user')
    
    @bot.tree.command(name='unban', description='Unban a user')
    @app_commands.describe(user='User to unban')
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban_slash(interaction: discord.Interaction, user: discord.User):
        try:
            await interaction.guild.unban(user)
            await interaction.response.send_message(f'Unbanned {user}')
        except:
            await interaction.response.send_message('Cannot unban user')
    
    @bot.command(name='unban_all')
    @commands.has_permissions(ban_members=True)
    async def unban_all(ctx):
        try:
            bans = ctx.guild.bans()
            count = 0
            async for ban in bans:
                await ctx.guild.unban(ban.user)
                count += 1
            await ctx.send(f'Unbanned {count} users')
        except:
            await ctx.send('Error unbanning users')
    
    @bot.tree.command(name='unban_all', description='Unban all users')
    @app_commands.checks.has_permissions(ban_members=True)
    async def unban_all_slash(interaction: discord.Interaction):
        try:
            bans = interaction.guild.bans()
            count = 0
            async for ban in bans:
                await interaction.guild.unban(ban.user)
                count += 1
            await interaction.response.send_message(f'Unbanned {count} users')
        except:
            await interaction.response.send_message('Error unbanning users')
    
    @bot.command(name='bans')
    @commands.has_permissions(ban_members=True)
    async def bans(ctx):
        try:
            bans = [ban.user async for ban in ctx.guild.bans()]
            await ctx.send(f'{len(bans)} banned users: {" ,".join(str(b) for b in bans[:10])}')
        except:
            await ctx.send('Cannot list bans')
    
    @bot.tree.command(name='bans', description='List banned users')
    @app_commands.checks.has_permissions(ban_members=True)
    async def bans_slash(interaction: discord.Interaction):
        try:
            bans = [ban.user async for ban in interaction.guild.bans()]
            await interaction.response.send_message(f'{len(bans)} banned users: {", ".join(str(b) for b in bans[:10])}')
        except:
            await interaction.response.send_message('Cannot list bans')
    
    @bot.command(name='kick')
    @commands.has_permissions(kick_members=True)
    async def kick(ctx, member: discord.Member = None, reason: str = None):
        member = member or ctx.author
        # Enforce role hierarchy
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot kick someone with an equal or higher role than you.')
                return
        try:
            await member.kick(reason=reason)
            await ctx.send(f'Kicked {member} (reason: {reason})')
        except discord.Forbidden:
            await ctx.send('Cannot kick this member')
    
    @bot.tree.command(name='kick', description='Kick a member')
    @app_commands.describe(member='Member to kick', reason='Kick reason')
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick_slash(interaction: discord.Interaction, member: discord.Member, reason: str = None):
        try:
            await member.kick(reason=reason)
            await interaction.response.send_message(f'Kicked {member} (reason: {reason})')
        except discord.Forbidden:
            await interaction.response.send_message('Cannot kick this member')
    
    @bot.command(name='softban')
    @commands.has_permissions(ban_members=True)
    async def softban(ctx, user: discord.User = None, reason: str = None):
        user = user or ctx.author
        target_member = await _resolve_member(ctx.guild, user)
        if target_member and not _can_act(ctx.author, target_member):
            await ctx.send('You cannot softban someone with an equal or higher role than you.')
            return
        try:
            await ctx.guild.ban(user, reason=reason)
            await ctx.guild.unban(user)
            await ctx.send(f'Softbanned {user}')
        except:
            await ctx.send('Cannot softban user')
    
    @bot.tree.command(name='softban', description='Ban and unban (clean messages)')
    @app_commands.describe(user='User to softban', reason='Reason')
    @app_commands.checks.has_permissions(ban_members=True)
    async def softban_slash(interaction: discord.Interaction, user: discord.User, reason: str = None):
        try:
            await interaction.guild.ban(user, reason=reason)
            await interaction.guild.unban(user)
            await interaction.response.send_message(f'Softbanned {user}')
        except:
            await interaction.response.send_message('Cannot softban user')
    
    @bot.command(name='hardban')
    @commands.has_permissions(ban_members=True)
    async def hardban(ctx, user: discord.User = None, history: int = 7, reason: str = None):
        user = user or ctx.author
        target_member = await _resolve_member(ctx.guild, user)
        if target_member and not _can_act(ctx.author, target_member):
            await ctx.send('You cannot hardban someone with an equal or higher role than you.')
            return
        try:
            await ctx.guild.ban(user, delete_message_days=history, reason=reason)
            await ctx.send(f'Hardbanned {user} (deleted {history} days)')
        except:
            await ctx.send('Cannot ban user')
    
    @bot.tree.command(name='hardban', description='Ban user with history')
    @app_commands.describe(user='User to hardban', history='Days of messages to delete', reason='Reason')
    @app_commands.checks.has_permissions(ban_members=True)
    async def hardban_slash(interaction: discord.Interaction, user: discord.User, history: int = 7, reason: str = None):
        try:
            await interaction.guild.ban(user, delete_message_days=history, reason=reason)
            await interaction.response.send_message(f'Hardbanned {user} (deleted {history} days)')
        except:
            await interaction.response.send_message('Cannot ban user')
    
    @bot.command(name='warn')
    async def warn(ctx, member: discord.Member = None, reason: str = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot warn someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO warnings(guild_id, user_id, moderator_id, reason) VALUES(?,?,?,?)',
                           (ctx.guild.id, member.id, ctx.author.id, reason or 'No reason'))
            await db.commit()
            cur = await db.execute('SELECT COUNT(*) FROM warnings WHERE guild_id=? AND user_id=?',
                                  (ctx.guild.id, member.id))
            count = (await cur.fetchone())[0]
        await ctx.send(f'Warned {member.mention} ({count} warnings)')
    
    @bot.tree.command(name='warn', description='Warn a user')
    @app_commands.describe(member='Member to warn', reason='Reason')
    async def warn_slash(interaction: discord.Interaction, member: discord.Member = None, reason: str = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot warn someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO warnings(guild_id, user_id, moderator_id, reason) VALUES(?,?,?,?)',
                           (interaction.guild.id, member.id, interaction.user.id, reason or 'No reason'))
            await db.commit()
            cur = await db.execute('SELECT COUNT(*) FROM warnings WHERE guild_id=? AND user_id=?',
                                  (interaction.guild.id, member.id))
            count = (await cur.fetchone())[0]
        await interaction.response.send_message(f'Warned {member.mention} ({count} warnings)')
    
    @bot.command(name='warnings')
    async def warnings(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot view warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT reason, timestamp FROM warnings WHERE guild_id=? AND user_id=? ORDER BY timestamp DESC',
                                  (ctx.guild.id, member.id))
            rows = await cur.fetchall()
        if not rows:
            await ctx.send(f'{member.mention} has no warnings')
        else:
            msg = f'{member.mention} has {len(rows)} warnings:\n'
            for i, (reason, ts) in enumerate(rows[:5], 1):
                msg += f'{i}. {reason} ({ts})\n'
            await ctx.send(msg)
    
    @bot.tree.command(name='warnings', description='List user warnings')
    @app_commands.describe(member='Member to check')
    async def warnings_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot view warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT reason, timestamp FROM warnings WHERE guild_id=? AND user_id=? ORDER BY timestamp DESC',
                                  (interaction.guild.id, member.id))
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message(f'{member.mention} has no warnings')
        else:
            msg = f'{member.mention} has {len(rows)} warnings:\n'
            for i, (reason, ts) in enumerate(rows[:5], 1):
                msg += f'{i}. {reason} ({ts})\n'
            await interaction.response.send_message(msg)
    
    @bot.command(name='warn_clear')
    @commands.has_permissions(manage_messages=True)
    async def warn_clear(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot clear warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM warnings WHERE guild_id=? AND user_id=?', (ctx.guild.id, member.id))
            await db.commit()
        await ctx.send(f'Cleared warnings for {member.mention}')
    
    @bot.tree.command(name='warn_clear', description='Clear user warnings')
    @app_commands.describe(member='Member to clear')
    @app_commands.checks.has_permissions(manage_messages=True)
    async def warn_clear_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot clear warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM warnings WHERE guild_id=? AND user_id=?', (interaction.guild.id, member.id))
            await db.commit()
        await interaction.response.send_message(f'Cleared warnings for {member.mention}')
    
    @bot.command(name='warn_remove')
    @commands.has_permissions(manage_messages=True)
    async def warn_remove(ctx, member: discord.Member = None, warning_id: int = None):
        member = member or ctx.author
        if warning_id is None:
            await ctx.send('Please provide a warning ID to remove')
            return
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot remove warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM warnings WHERE id=? AND guild_id=? AND user_id=?',
                           (warning_id, ctx.guild.id, member.id))
            await db.commit()
        await ctx.send(f'Removed warning')
    
    @bot.tree.command(name='warn_remove', description='Remove a warning')
    @app_commands.describe(member='Member', warning_id='Warning ID')
    @app_commands.checks.has_permissions(manage_messages=True)
    async def warn_remove_slash(interaction: discord.Interaction, member: discord.Member = None, warning_id: int = None):
        member = member or interaction.user
        if warning_id is None:
            await interaction.response.send_message('Please provide a warning ID to remove')
            return
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot remove warnings for someone with an equal or higher role than you.')
                return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM warnings WHERE id=? AND guild_id=? AND user_id=?',
                           (warning_id, interaction.guild.id, member.id))
            await db.commit()
        await interaction.response.send_message(f'Removed warning')
    
    @bot.command(name='mute')
    @commands.has_permissions(manage_roles=True)
    async def mute(ctx, member: discord.Member = None, reason: str = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot mute someone with an equal or higher role than you.')
                return
        try:
            mute_role = discord.utils.get(ctx.guild.roles, name='Muted')
            if not mute_role:
                mute_role = await ctx.guild.create_role(name='Muted')
            await member.add_roles(mute_role, reason=reason)
            await ctx.send(f'Muted {member.mention}')
        except:
            await ctx.send('Cannot mute member')
    
    @bot.tree.command(name='mute', description='Mute a user')
    @app_commands.describe(member='Member to mute', reason='Reason')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def mute_slash(interaction: discord.Interaction, member: discord.Member = None, reason: str = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot mute someone with an equal or higher role than you.')
                return
        try:
            mute_role = discord.utils.get(interaction.guild.roles, name='Muted')
            if not mute_role:
                mute_role = await interaction.guild.create_role(name='Muted')
            await member.add_roles(mute_role, reason=reason)
            await interaction.response.send_message(f'Muted {member.mention}')
        except:
            await interaction.response.send_message('Cannot mute member')
    
    @bot.command(name='unmute')
    @commands.has_permissions(manage_roles=True)
    async def unmute(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot unmute someone with an equal or higher role than you.')
                return
        try:
            mute_role = discord.utils.get(ctx.guild.roles, name='Muted')
            if mute_role:
                await member.remove_roles(mute_role)
            await ctx.send(f'Unmuted {member.mention}')
        except:
            await ctx.send('Cannot unmute member')
    
    @bot.tree.command(name='unmute', description='Unmute a user')
    @app_commands.describe(member='Member to unmute')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def unmute_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot unmute someone with an equal or higher role than you.')
                return
        try:
            mute_role = discord.utils.get(interaction.guild.roles, name='Muted')
            if mute_role:
                await member.remove_roles(mute_role)
            await interaction.response.send_message(f'Unmuted {member.mention}')
        except:
            await interaction.response.send_message('Cannot unmute member')
    
    @bot.command(name='timeout')
    @commands.has_permissions(moderate_members=True)
    async def timeout(ctx, member: discord.Member = None, duration: str = None, reason: str = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot timeout someone with an equal or higher role than you.')
                return
        if duration is None:
            await ctx.send('Please provide a duration (e.g., 5m, 1h)')
            return
        try:
            multiplier = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}
            num = int(duration[:-1])
            unit = duration[-1]
            seconds = num * multiplier.get(unit, 60)
            until = discord.utils.utcnow() + timedelta(seconds=seconds)
            await member.timeout(until, reason=reason)
            await ctx.send(f'Timed out {member.mention} for {duration}')
        except:
            await ctx.send('Invalid duration format (e.g., 5m, 1h)')
    
    @bot.tree.command(name='timeout', description='Timeout a member')
    @app_commands.describe(member='Member', duration='Duration (5m, 1h, 1d, etc)', reason='Reason')
    @app_commands.checks.has_permissions(moderate_members=True)
    async def timeout_slash(interaction: discord.Interaction, member: discord.Member = None, duration: str = None, reason: str = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot timeout someone with an equal or higher role than you.')
                return
        if duration is None:
            await interaction.response.send_message('Please provide a duration (e.g., 5m, 1h)')
            return
        try:
            multiplier = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400}
            num = int(duration[:-1])
            unit = duration[-1]
            seconds = num * multiplier.get(unit, 60)
            until = discord.utils.utcnow() + timedelta(seconds=seconds)
            await member.timeout(until, reason=reason)
            await interaction.response.send_message(f'Timed out {member.mention} for {duration}')
        except:
            await interaction.response.send_message('Invalid duration format (e.g., 5m, 1h)')
    
    @bot.command(name='untimeout')
    @commands.has_permissions(moderate_members=True)
    async def untimeout(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot remove timeout from someone with an equal or higher role than you.')
                return
        try:
            await member.timeout(None)
            await ctx.send(f'Removed timeout from {member.mention}')
        except:
            await ctx.send('Cannot remove timeout')
    
    @bot.tree.command(name='untimeout', description='Remove timeout')
    @app_commands.describe(member='Member')
    @app_commands.checks.has_permissions(moderate_members=True)
    async def untimeout_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        invoker = interaction.guild.get_member(interaction.user.id)
        if isinstance(member, discord.Member) and invoker:
            if not _can_act(invoker, member):
                await interaction.response.send_message('You cannot remove timeout from someone with an equal or higher role than you.')
                return
        try:
            await member.timeout(None)
            await interaction.response.send_message(f'Removed timeout from {member.mention}')
        except:
            await interaction.response.send_message('Cannot remove timeout')
    
    @bot.command(name='purge')
    @commands.has_permissions(manage_messages=True)
    async def purge(ctx, amount: int = 10):
        try:
            deleted = await ctx.channel.purge(limit=amount)
            await ctx.send(f'Deleted {len(deleted)} messages', delete_after=5)
        except:
            await ctx.send('Cannot purge messages')
    
    @bot.tree.command(name='purge', description='Delete messages')
    @app_commands.describe(amount='Number of messages (default 10)')
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge_slash(interaction: discord.Interaction, amount: int = 10):
        try:
            deleted = await interaction.channel.purge(limit=amount)
            await interaction.response.send_message(f'Deleted {len(deleted)} messages', ephemeral=True)
        except:
            await interaction.response.send_message('Cannot purge messages')
    
    @bot.command(name='purge_bots')
    @commands.has_permissions(manage_messages=True)
    async def purge_bots(ctx, amount: int = 50):
        deleted = await ctx.channel.purge(limit=amount, check=lambda m: m.author.bot)
        await ctx.send(f'Deleted {len(deleted)} bot messages', delete_after=5)
    
    @bot.tree.command(name='purge_bots', description='Delete bot messages')
    @app_commands.describe(amount='Messages to check (default 50)')
    @app_commands.checks.has_permissions(manage_messages=True)
    async def purge_bots_slash(interaction: discord.Interaction, amount: int = 50):
        deleted = await interaction.channel.purge(limit=amount, check=lambda m: m.author.bot)
        await interaction.response.send_message(f'Deleted {len(deleted)} bot messages', ephemeral=True)
    
    @bot.command(name='cleanup')
    @commands.has_permissions(manage_messages=True)
    async def cleanup(ctx, amount: int = 50):
        deleted = await ctx.channel.purge(limit=amount, check=lambda m: m.author.bot or m.author == ctx.author)
        await ctx.send(f'Deleted {len(deleted)} messages', delete_after=5)

    @bot.command(name='strip', description='Remove dangerous roles from a user and store them for restore')
    @commands.has_permissions(manage_roles=True)
    async def strip(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.Member):
            if not _can_act(ctx.author, member):
                await ctx.send('You cannot modify roles for someone with an equal or higher role than you.')
                return
        dangerous_perms = {
            'administrator', 'manage_guild', 'manage_roles', 'kick_members',
            'ban_members', 'moderate_members', 'manage_channels', 'manage_messages'
        }
        roles_to_strip = [role for role in member.roles if role != ctx.guild.default_role and any(getattr(role.permissions, perm, False) for perm in dangerous_perms)]
        if not roles_to_strip:
            await ctx.send('No dangerous roles found to strip')
            return

        role_ids = ','.join(str(role.id) for role in roles_to_strip)
        try:
            await member.remove_roles(*roles_to_strip, reason='Stripped dangerous roles')
        except discord.Forbidden:
            await ctx.send('I cannot remove one or more roles from that member')
            return

        jail_role = discord.utils.get(ctx.guild.roles, name='Jailed')
        if not jail_role:
            try:
                jail_role = await ctx.guild.create_role(name='Jailed')
            except discord.Forbidden:
                jail_role = None
        if jail_role:
            try:
                await member.add_roles(jail_role, reason='Jailed user after strip')
            except discord.Forbidden:
                pass

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO jail_records(guild_id, user_id, role_ids) VALUES(?,?,?)',
                           (ctx.guild.id, member.id, role_ids))
            await db.commit()

        await ctx.send(f'Stripped {len(roles_to_strip)} dangerous roles from {member.mention}. Use `!unjail` to restore them.')

    @bot.command(name='unjail', description='Restore roles removed by !strip')
    @commands.has_permissions(manage_roles=True)
    async def unjail(ctx, member: discord.Member):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT id, role_ids FROM jail_records WHERE guild_id=? AND user_id=? ORDER BY jailed_at DESC LIMIT 1',
                                  (ctx.guild.id, member.id))
            record = await cur.fetchone()
            if not record:
                await ctx.send('No jail record found for that user')
                return
            record_id, role_ids = record
            role_ids = [int(rid) for rid in role_ids.split(',') if rid]
            roles_to_restore = [ctx.guild.get_role(rid) for rid in role_ids if ctx.guild.get_role(rid)]

            if roles_to_restore:
                try:
                    await member.add_roles(*roles_to_restore, reason='Restored stripped roles')
                except discord.Forbidden:
                    await ctx.send('I cannot restore roles to that member')
                    return

            jail_role = discord.utils.get(ctx.guild.roles, name='Jailed')
            if jail_role:
                try:
                    await member.remove_roles(jail_role, reason='Removing jailed role')
                except Exception:
                    pass

            await db.execute('DELETE FROM jail_records WHERE id=?', (record_id,))
            await db.commit()
            await ctx.send(f'Restored roles for {member.mention}')
    
    @bot.tree.command(name='cleanup', description='Delete bot and your messages')
    @app_commands.describe(amount='Amount (default 50)')
    @app_commands.checks.has_permissions(manage_messages=True)
    async def cleanup_slash(interaction: discord.Interaction, amount: int = 50):
        deleted = await interaction.channel.purge(limit=amount, check=lambda m: m.author.bot or m.author == interaction.user)
        await interaction.response.send_message(f'Deleted {len(deleted)} messages', ephemeral=True)
    
    @bot.command(name='slowmode')
    @commands.has_permissions(manage_channels=True)
    async def slowmode(ctx, seconds: int = 0):
        try:
            await ctx.channel.edit(slowmode_delay=seconds)
            await ctx.send(f'Slowmode set to {seconds}s')
        except:
            await ctx.send('Cannot set slowmode')
    
    @bot.tree.command(name='slowmode', description='Set slowmode')
    @app_commands.describe(seconds='Slowmode delay in seconds')
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode_slash(interaction: discord.Interaction, seconds: int = 0):
        try:
            await interaction.channel.edit(slowmode_delay=seconds)
            await interaction.response.send_message(f'Slowmode set to {seconds}s')
        except:
            await interaction.response.send_message('Cannot set slowmode')
    
    @bot.command(name='lock')
    @commands.has_permissions(manage_channels=True)
    async def lock(ctx):
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
            await ctx.send('🔒 Channel locked!')
        except discord.Forbidden:
            await ctx.send('I do not have permission to lock this channel')
    
    @bot.tree.command(name='lock', description='Lock the channel')
    @app_commands.checks.has_permissions(manage_channels=True)
    async def lock_slash(interaction: discord.Interaction):
        try:
            await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=False)
            await interaction.response.send_message('🔒 Channel locked!')
        except discord.Forbidden:
            await interaction.response.send_message('I do not have permission to lock this channel')
    
    @bot.command(name='unlock')
    @commands.has_permissions(manage_channels=True)
    async def unlock(ctx):
        try:
            await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=None)
            await ctx.send('🔓 Channel unlocked!')
        except discord.Forbidden:
            await ctx.send('I do not have permission to unlock this channel')
    
    @bot.tree.command(name='unlock', description='Unlock the channel')
    @app_commands.checks.has_permissions(manage_channels=True)
    async def unlock_slash(interaction: discord.Interaction):
        try:
            await interaction.channel.set_permissions(interaction.guild.default_role, send_messages=None)
            await interaction.response.send_message('🔓 Channel unlocked!')
        except discord.Forbidden:
            await interaction.response.send_message('I do not have permission to unlock this channel')
    
    @bot.command(name='slowmode_disable')
    @commands.has_permissions(manage_channels=True)
    async def slowmode_disable(ctx):
        try:
            await ctx.channel.edit(slowmode_delay=0)
            await ctx.send('Slowmode disabled')
        except:
            await ctx.send('Cannot disable slowmode')
    
    @bot.tree.command(name='slowmode_disable', description='Disable slowmode')
    @app_commands.checks.has_permissions(manage_channels=True)
    async def slowmode_disable_slash(interaction: discord.Interaction):
        try:
            await interaction.channel.edit(slowmode_delay=0)
            await interaction.response.send_message('Slowmode disabled')
        except:
            await interaction.response.send_message('Cannot disable slowmode')
