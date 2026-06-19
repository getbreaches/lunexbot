from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def setup(bot: commands.Bot):
    """Role commands: role add/remove, autorole, reaction roles, button roles."""
    
    @bot.command(name='role_add')
    @commands.has_permissions(manage_roles=True)
    async def role_add(ctx, member: discord.Member, role: discord.Role):
        try:
            await member.add_roles(role)
            await ctx.send(f'Added {role.mention} to {member.mention}')
        except discord.Forbidden:
            await ctx.send('Cannot add this role')
    
    @bot.tree.command(name='role_add', description='Add role to member')
    @app_commands.describe(member='Member', role='Role to add')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_add_slash(interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        try:
            await member.add_roles(role)
            await interaction.response.send_message(f'Added {role.mention} to {member.mention}')
        except discord.Forbidden:
            await interaction.response.send_message('Cannot add this role')
    
    @bot.command(name='role_remove')
    @commands.has_permissions(manage_roles=True)
    async def role_remove(ctx, member: discord.Member, role: discord.Role):
        try:
            await member.remove_roles(role)
            await ctx.send(f'Removed {role.mention} from {member.mention}')
        except discord.Forbidden:
            await ctx.send('Cannot remove this role')
    
    @bot.tree.command(name='role_remove', description='Remove role from member')
    @app_commands.describe(member='Member', role='Role to remove')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_remove_slash(interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        try:
            await member.remove_roles(role)
            await interaction.response.send_message(f'Removed {role.mention} from {member.mention}')
        except discord.Forbidden:
            await interaction.response.send_message('Cannot remove this role')
    
    @bot.command(name='role_create')
    @commands.has_permissions(manage_roles=True)
    async def role_create(ctx, name: str, color: str = None, hoist: bool = False):
        try:
            role_color = discord.Color.from_str(color) if color else discord.Color.default()
            role = await ctx.guild.create_role(name=name, color=role_color, hoist=hoist)
            await ctx.send(f'Created role {role.mention}')
        except:
            await ctx.send('Cannot create role')
    
    @bot.tree.command(name='role_create', description='Create a new role')
    @app_commands.describe(name='Role name', color='Color (hex)', hoist='Hoist role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_create_slash(interaction: discord.Interaction, name: str, color: str = None, hoist: bool = False):
        try:
            role_color = discord.Color.from_str(color) if color else discord.Color.default()
            role = await interaction.guild.create_role(name=name, color=role_color, hoist=hoist)
            await interaction.response.send_message(f'Created role {role.mention}')
        except:
            await interaction.response.send_message('Cannot create role')
    
    @bot.command(name='role_delete')
    @commands.has_permissions(manage_roles=True)
    async def role_delete(ctx, role: discord.Role):
        try:
            await role.delete()
            await ctx.send(f'Deleted role {role.name}')
        except:
            await ctx.send('Cannot delete role')
    
    @bot.tree.command(name='role_delete', description='Delete a role')
    @app_commands.describe(role='Role to delete')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_delete_slash(interaction: discord.Interaction, role: discord.Role):
        try:
            await role.delete()
            await interaction.response.send_message(f'Deleted role {role.name}')
        except:
            await interaction.response.send_message('Cannot delete role')
    
    @bot.command(name='role_color')
    @commands.has_permissions(manage_roles=True)
    async def role_color(ctx, role: discord.Role, color: str):
        try:
            role_color = discord.Color.from_str(color)
            await role.edit(color=role_color)
            await ctx.send(f'Changed {role.mention} color')
        except:
            await ctx.send('Invalid color')
    
    @bot.tree.command(name='role_color', description='Change role color')
    @app_commands.describe(role='Role', color='Color (hex)')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_color_slash(interaction: discord.Interaction, role: discord.Role, color: str):
        try:
            role_color = discord.Color.from_str(color)
            await role.edit(color=role_color)
            await interaction.response.send_message(f'Changed {role.mention} color')
        except:
            await interaction.response.send_message('Invalid color')
    
    @bot.command(name='role_hoist')
    @commands.has_permissions(manage_roles=True)
    async def role_hoist(ctx, role: discord.Role):
        try:
            await role.edit(hoist=not role.hoist)
            await ctx.send(f'Toggled hoist for {role.mention}')
        except:
            await ctx.send('Cannot edit role')
    
    @bot.tree.command(name='role_hoist', description='Toggle role hoist')
    @app_commands.describe(role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_hoist_slash(interaction: discord.Interaction, role: discord.Role):
        try:
            await role.edit(hoist=not role.hoist)
            await interaction.response.send_message(f'Toggled hoist for {role.mention}')
        except:
            await interaction.response.send_message('Cannot edit role')
    
    @bot.command(name='role_mentionable')
    @commands.has_permissions(manage_roles=True)
    async def role_mentionable(ctx, role: discord.Role):
        try:
            await role.edit(mentionable=not role.mentionable)
            await ctx.send(f'Toggled mention for {role.mention}')
        except:
            await ctx.send('Cannot edit role')
    
    @bot.tree.command(name='role_mentionable', description='Toggle role mention')
    @app_commands.describe(role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_mentionable_slash(interaction: discord.Interaction, role: discord.Role):
        try:
            await role.edit(mentionable=not role.mentionable)
            await interaction.response.send_message(f'Toggled mention for {role.mention}')
        except:
            await interaction.response.send_message('Cannot edit role')
    
    @bot.command(name='role_rename')
    @commands.has_permissions(manage_roles=True)
    async def role_rename(ctx, role: discord.Role, name: str):
        try:
            await role.edit(name=name)
            await ctx.send(f'Renamed role to {name}')
        except:
            await ctx.send('Cannot rename role')
    
    @bot.tree.command(name='role_rename', description='Rename a role')
    @app_commands.describe(role='Role', name='New name')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def role_rename_slash(interaction: discord.Interaction, role: discord.Role, name: str):
        try:
            await role.edit(name=name)
            await interaction.response.send_message(f'Renamed role to {name}')
        except:
            await interaction.response.send_message('Cannot rename role')
    
    @bot.command(name='roleinfo')
    async def roleinfo(ctx, role: discord.Role):
        embed = discord.Embed(title=f'Role: {role.name}', color=role.color)
        embed.add_field(name='ID', value=role.id)
        embed.add_field(name='Color', value=str(role.color))
        embed.add_field(name='Members', value=len(role.members))
        embed.add_field(name='Position', value=role.position)
        embed.add_field(name='Created', value=role.created_at.strftime('%Y-%m-%d'))
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='roleinfo', description='Get role info')
    @app_commands.describe(role='Role')
    async def roleinfo_slash(interaction: discord.Interaction, role: discord.Role):
        embed = discord.Embed(title=f'Role: {role.name}', color=role.color)
        embed.add_field(name='ID', value=role.id)
        embed.add_field(name='Color', value=str(role.color))
        embed.add_field(name='Members', value=len(role.members))
        embed.add_field(name='Position', value=role.position)
        embed.add_field(name='Created', value=role.created_at.strftime('%Y-%m-%d'))
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='autorole_add')
    @commands.has_permissions(manage_roles=True)
    async def autorole_add(ctx, role: discord.Role):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoroles(guild_id, role_id) VALUES(?,?)', (ctx.guild.id, role.id))
            await db.commit()
        await ctx.send(f'Added {role.mention} to autoroles')
    
    @bot.tree.command(name='autorole_add', description='Add autorole')
    @app_commands.describe(role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def autorole_add_slash(interaction: discord.Interaction, role: discord.Role):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO autoroles(guild_id, role_id) VALUES(?,?)', (interaction.guild.id, role.id))
            await db.commit()
        await interaction.response.send_message(f'Added {role.mention} to autoroles')
    
    @bot.command(name='autorole_remove')
    @commands.has_permissions(manage_roles=True)
    async def autorole_remove(ctx, role: discord.Role):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM autoroles WHERE guild_id=? AND role_id=?', (ctx.guild.id, role.id))
            await db.commit()
        await ctx.send(f'Removed {role.mention} from autoroles')
    
    @bot.tree.command(name='autorole_remove', description='Remove autorole')
    @app_commands.describe(role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def autorole_remove_slash(interaction: discord.Interaction, role: discord.Role):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM autoroles WHERE guild_id=? AND role_id=?', (interaction.guild.id, role.id))
            await db.commit()
        await interaction.response.send_message(f'Removed {role.mention} from autoroles')
    
    @bot.command(name='autorole_list')
    async def autorole_list(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT role_id FROM autoroles WHERE guild_id=?', (ctx.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await ctx.send('No autoroles configured')
        else:
            roles = [ctx.guild.get_role(rid[0]).mention for rid in rows if ctx.guild.get_role(rid[0])]
            await ctx.send(f'Autoroles: {", ".join(roles)}')
    
    @bot.tree.command(name='autorole_list', description='List autoroles')
    async def autorole_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT role_id FROM autoroles WHERE guild_id=?', (interaction.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message('No autoroles configured')
        else:
            roles = [interaction.guild.get_role(rid[0]).mention for rid in rows if interaction.guild.get_role(rid[0])]
            await interaction.response.send_message(f'Autoroles: {", ".join(roles)}')
    
    @bot.command(name='autorole_clear')
    @commands.has_permissions(manage_roles=True)
    async def autorole_clear(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM autoroles WHERE guild_id=?', (ctx.guild.id,))
            await db.commit()
        await ctx.send('Cleared all autoroles')
    
    @bot.tree.command(name='autorole_clear', description='Clear all autoroles')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def autorole_clear_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('DELETE FROM autoroles WHERE guild_id=?', (interaction.guild.id,))
            await db.commit()
        await interaction.response.send_message('Cleared all autoroles')

    @bot.event
    async def on_member_join(member: discord.Member):
        if not member.guild:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT role_id FROM autoroles WHERE guild_id=?', (member.guild.id,))
            rows = await cur.fetchall()
        if not rows:
            return
        roles_to_add = [member.guild.get_role(rid[0]) for rid in rows if member.guild.get_role(rid[0])]
        if roles_to_add:
            try:
                await member.add_roles(*roles_to_add, reason='Autorole assignment')
            except discord.Forbidden:
                pass
            except Exception:
                pass

    @bot.event
    async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
        if payload.guild_id is None or payload.user_id == bot.user.id:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT role_id FROM reaction_roles WHERE guild_id=? AND message_id=? AND emoji=?',
                (payload.guild_id, payload.message_id, str(payload.emoji))
            )
            rows = await cur.fetchall()
        if not rows:
            return
        guild = bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member:
            return
        roles = [guild.get_role(rid[0]) for rid in rows]
        roles = [role for role in roles if role]
        if roles:
            try:
                await member.add_roles(*roles, reason='Reaction role added')
            except Exception:
                pass

    @bot.event
    async def on_raw_reaction_remove(payload: discord.RawReactionActionEvent):
        if payload.guild_id is None or payload.user_id == bot.user.id:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT role_id FROM reaction_roles WHERE guild_id=? AND message_id=? AND emoji=?',
                (payload.guild_id, payload.message_id, str(payload.emoji))
            )
            rows = await cur.fetchall()
        if not rows:
            return
        guild = bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member:
            return
        roles = [guild.get_role(rid[0]) for rid in rows]
        roles = [role for role in roles if role]
        if roles:
            try:
                await member.remove_roles(*roles, reason='Reaction role removed')
            except Exception:
                pass

    @bot.command(name='reactionrole_add')
    @commands.has_permissions(manage_roles=True)
    async def reactionrole_add(ctx, message: str, emoji: str, role: discord.Role):
        try:
            parts = message.split('/')
            msg_id = int(parts[-1])
            ch_id = int(parts[-2])
            channel = bot.get_channel(ch_id)
            if not channel:
                await ctx.send('Cannot find channel')
                return
            msg = await channel.fetch_message(msg_id)
            
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute('INSERT INTO reaction_roles(guild_id, message_id, emoji, role_id) VALUES(?,?,?,?)',
                               (ctx.guild.id, msg_id, emoji, role.id))
                await db.commit()
            
            await msg.add_reaction(emoji)
            await ctx.send(f'Added reaction role')
        except:
            await ctx.send('Invalid message link format')
    
    @bot.tree.command(name='reactionrole_add', description='Add reaction role')
    @app_commands.describe(message='Message link', emoji='Emoji', role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def reactionrole_add_slash(interaction: discord.Interaction, message: str, emoji: str, role: discord.Role):
        try:
            parts = message.split('/')
            msg_id = int(parts[-1])
            ch_id = int(parts[-2])
            channel = bot.get_channel(ch_id)
            if not channel:
                await interaction.response.send_message('Cannot find channel')
                return
            msg = await channel.fetch_message(msg_id)
            
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute('INSERT INTO reaction_roles(guild_id, message_id, emoji, role_id) VALUES(?,?,?,?)',
                               (interaction.guild.id, msg_id, emoji, role.id))
                await db.commit()
            
            await msg.add_reaction(emoji)
            await interaction.response.send_message(f'Added reaction role')
        except:
            await interaction.response.send_message('Invalid message link format')
    
    @bot.command(name='buttonrole_add')
    @commands.has_permissions(manage_roles=True)
    async def buttonrole_add(ctx, message: str, label: str, role: discord.Role):
        try:
            parts = message.split('/')
            msg_id = int(parts[-1])
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute('INSERT INTO button_roles(guild_id, message_id, button_label, role_id) VALUES(?,?,?,?)',
                               (ctx.guild.id, msg_id, label, role.id))
                await db.commit()
            await ctx.send(f'Added button role')
        except:
            await ctx.send('Cannot add button role')
    
    @bot.tree.command(name='buttonrole_add', description='Add button role')
    @app_commands.describe(message='Message link', label='Button label', role='Role')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def buttonrole_add_slash(interaction: discord.Interaction, message: str, label: str, role: discord.Role):
        try:
            parts = message.split('/')
            msg_id = int(parts[-1])
            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute('INSERT INTO button_roles(guild_id, message_id, button_label, role_id) VALUES(?,?,?,?)',
                               (interaction.guild.id, msg_id, label, role.id))
                await db.commit()
            await interaction.response.send_message(f'Added button role')
        except:
            await interaction.response.send_message('Cannot add button role')
    
    @bot.command(name='boosterrole', description='Set booster-only role')
    @commands.has_permissions(manage_roles=True)
    async def boosterrole(ctx, role: discord.Role = None):
        async with aiosqlite.connect(DB_PATH) as db:
            if role:
                await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, setting_key, setting_value) VALUES(?,?,?)',
                               (ctx.guild.id, 'booster_role', str(role.id)))
                await db.commit()
                await ctx.send(f'Set booster role to {role.mention}')
            else:
                cur = await db.execute('SELECT setting_value FROM guild_settings WHERE guild_id=? AND setting_key=?',
                                      (ctx.guild.id, 'booster_role'))
                row = await cur.fetchone()
                if row:
                    role_id = int(row[0])
                    role = ctx.guild.get_role(role_id)
                    await ctx.send(f'Booster role is {role.mention if role else "unknown"}')
                else:
                    await ctx.send('No booster role set')
    
    @bot.tree.command(name='boosterrole', description='Set booster-only role')
    @app_commands.describe(role='Role for boosters (optional)')
    @app_commands.checks.has_permissions(manage_roles=True)
    async def boosterrole_slash(interaction: discord.Interaction, role: discord.Role = None):
        async with aiosqlite.connect(DB_PATH) as db:
            if role:
                await db.execute('INSERT OR REPLACE INTO guild_settings(guild_id, setting_key, setting_value) VALUES(?,?,?)',
                               (interaction.guild.id, 'booster_role', str(role.id)))
                await db.commit()
                await interaction.response.send_message(f'Set booster role to {role.mention}')
            else:
                cur = await db.execute('SELECT setting_value FROM guild_settings WHERE guild_id=? AND setting_key=?',
                                      (interaction.guild.id, 'booster_role'))
                row = await cur.fetchone()
                if row:
                    role_id = int(row[0])
                    role = interaction.guild.get_role(role_id)
                    await interaction.response.send_message(f'Booster role is {role.mention if role else "unknown"}')
                else:
                    await interaction.response.send_message('No booster role set')
