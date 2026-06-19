from discord.ext import commands
import discord
from discord import app_commands
import aiosqlite
import os

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def setup(bot: commands.Bot):
    """Utility commands: help, ping, invite, userinfo, serverinfo, etc."""
    
    @bot.command(name='invite', description='Get bot invite link')
    async def invite(ctx):
        link = discord.utils.oauth_url(bot.user.id, permissions=discord.Permissions(administrator=True))
        await ctx.send(f'Invite me: {link}')
    
    @bot.tree.command(name='invite', description='Get bot invite link')
    async def invite_slash(interaction: discord.Interaction):
        link = discord.utils.oauth_url(bot.user.id, permissions=discord.Permissions(administrator=True))
        await interaction.response.send_message(f'Invite me: {link}')
    
    @bot.command(name='userinfo', description='Get user info')
    async def userinfo(ctx, user: discord.User = None):
        user = user or ctx.author
        embed = discord.Embed(title=f'User Info: {user}', color=discord.Color.blue())
        embed.add_field(name='ID', value=user.id)
        embed.add_field(name='Created', value=user.created_at.strftime('%Y-%m-%d'))
        embed.add_field(name='Bot', value=user.bot)
        embed.set_thumbnail(url=user.avatar)
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='userinfo', description='Get user info')
    @app_commands.describe(user='User to get info about (optional)')
    async def userinfo_slash(interaction: discord.Interaction, user: discord.User = None):
        user = user or interaction.user
        embed = discord.Embed(title=f'User Info: {user}', color=discord.Color.blue())
        embed.add_field(name='ID', value=user.id)
        embed.add_field(name='Created', value=user.created_at.strftime('%Y-%m-%d'))
        embed.add_field(name='Bot', value=user.bot)
        embed.set_thumbnail(url=user.avatar)
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='serverinfo', description='Get server info')
    async def serverinfo(ctx):
        guild = ctx.guild
        embed = discord.Embed(title=f'Server: {guild.name}', color=discord.Color.blue())
        embed.add_field(name='Members', value=guild.member_count)
        embed.add_field(name='Channels', value=len(guild.channels))
        embed.add_field(name='Roles', value=len(guild.roles))
        embed.add_field(name='Owner', value=guild.owner)
        embed.set_thumbnail(url=guild.icon)
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='serverinfo', description='Get server info')
    async def serverinfo_slash(interaction: discord.Interaction):
        guild = interaction.guild
        embed = discord.Embed(title=f'Server: {guild.name}', color=discord.Color.blue())
        embed.add_field(name='Members', value=guild.member_count)
        embed.add_field(name='Channels', value=len(guild.channels))
        embed.add_field(name='Roles', value=len(guild.roles))
        embed.add_field(name='Owner', value=guild.owner)
        embed.set_thumbnail(url=guild.icon)
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='avatar', description='Get user avatar')
    async def avatar(ctx, user: discord.User = None):
        user = user or ctx.author
        await ctx.send(user.avatar)
    
    @bot.tree.command(name='avatar', description='Get user avatar')
    @app_commands.describe(user='User avatar to view (optional)')
    async def avatar_slash(interaction: discord.Interaction, user: discord.User = None):
        user = user or interaction.user
        await interaction.response.send_message(user.avatar)
    
    @bot.command(name='permissions', description='Check user permissions')
    async def permissions(ctx, user: discord.Member = None):
        user = user or ctx.author
        if isinstance(user, discord.User):
            await ctx.send('Can only check permissions for server members')
            return
        perms = ', '.join([p[0] for p in user.guild_permissions if p[1]]) or 'No special permissions'
        embed = discord.Embed(title=f'Permissions: {user.display_name}', color=discord.Color.blue())
        embed.add_field(name='Permissions', value=(perms[:1000] if len(perms) > 0 else 'None'), inline=False)
        embed.set_footer(text=f'User ID: {user.id}')
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='permissions', description='Check user permissions')
    @app_commands.describe(user='User to check (optional)')
    async def permissions_slash(interaction: discord.Interaction, user: discord.Member = None):
        user = user or interaction.user
        if isinstance(user, discord.User):
            await interaction.response.send_message('Can only check permissions for server members')
            return
        perms = ', '.join([p[0] for p in user.guild_permissions if p[1]]) or 'No special permissions'
        embed = discord.Embed(title=f'Permissions: {user.display_name}', color=discord.Color.blue())
        embed.add_field(name='Permissions', value=(perms[:1000] if len(perms) > 0 else 'None'), inline=False)
        embed.set_footer(text=f'User ID: {user.id}')
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='banner', description='View a user banner')
    async def banner(ctx, user: discord.User = None):
        user = user or ctx.author
        # Some user fields (like banner) require fetching the full user from API
        try:
            if not user.banner:
                try:
                    user = await bot.fetch_user(user.id)
                except Exception:
                    pass
            if getattr(user, 'banner', None):
                await ctx.send(user.banner)
                return
        except Exception:
            pass
        await ctx.send('User has no banner')
    
    @bot.tree.command(name='banner', description='View a user banner')
    @app_commands.describe(user='User banner to view (optional)')
    async def banner_slash(interaction: discord.Interaction, user: discord.User = None):
        user = user or interaction.user
        try:
            if not user.banner:
                try:
                    user = await bot.fetch_user(user.id)
                except Exception:
                    pass
            if getattr(user, 'banner', None):
                await interaction.response.send_message(user.banner)
                return
        except Exception:
            pass
        await interaction.response.send_message('User has no banner')
    
    @bot.command(name='serveravatar', description='View member server avatar')
    async def serveravatar(ctx, member: discord.Member = None):
        member = member or ctx.author
        if isinstance(member, discord.User):
            await ctx.send('Can only check server avatars for members')
            return
        if member.guild_avatar:
            await ctx.send(member.guild_avatar)
        else:
            await ctx.send('Member has no server avatar')
    
    @bot.tree.command(name='serveravatar', description='View member server avatar')
    @app_commands.describe(member='Member to check (optional)')
    async def serveravatar_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        if isinstance(member, discord.User):
            await interaction.response.send_message('Can only check server avatars for members')
            return
        if member.guild_avatar:
            await interaction.response.send_message(member.guild_avatar)
        else:
            await interaction.response.send_message('Member has no server avatar')
    
    @bot.command(name='serverbanner', description='View server banner')
    async def serverbanner(ctx, server: str = None):
        if server:
            try:
                guild_id = int(server)
                guild = bot.get_guild(guild_id)
                if guild and guild.banner:
                    await ctx.send(guild.banner)
                else:
                    await ctx.send('Server not found or has no banner')
            except:
                await ctx.send('Invalid server')
        else:
            if ctx.guild.banner:
                await ctx.send(ctx.guild.banner)
            else:
                await ctx.send('Server has no banner')
    
    @bot.tree.command(name='serverbanner', description='View server banner')
    @app_commands.describe(server='Server ID to check (optional)')
    async def serverbanner_slash(interaction: discord.Interaction, server: str = None):
        if server:
            try:
                guild_id = int(server)
                guild = bot.get_guild(guild_id)
                if guild and guild.banner:
                    await interaction.response.send_message(guild.banner)
                else:
                    await interaction.response.send_message('Server not found or has no banner')
            except:
                await interaction.response.send_message('Invalid server')
        else:
            if interaction.guild.banner:
                await interaction.response.send_message(interaction.guild.banner)
            else:
                await interaction.response.send_message('Server has no banner')
    
    @bot.command(name='botinfo', description='Get bot info')
    async def botinfo(ctx):
        embed = discord.Embed(title='Bot Info', color=discord.Color.blue())
        embed.add_field(name='Name', value=bot.user.name)
        embed.add_field(name='ID', value=bot.user.id)
        embed.add_field(name='Servers', value=len(bot.guilds))
        embed.add_field(name='Users', value=sum(g.member_count for g in bot.guilds))
        embed.set_thumbnail(url=bot.user.avatar)
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='botinfo', description='Get bot info')
    async def botinfo_slash(interaction: discord.Interaction):
        embed = discord.Embed(title='Bot Info', color=discord.Color.blue())
        embed.add_field(name='Name', value=bot.user.name)
        embed.add_field(name='ID', value=bot.user.id)
        embed.add_field(name='Servers', value=len(bot.guilds))
        embed.add_field(name='Users', value=sum(g.member_count for g in bot.guilds))
        embed.set_thumbnail(url=bot.user.avatar)
        await interaction.response.send_message(embed=embed)

    @bot.command(name='guildicon', description='Show server icon')
    async def guildicon(ctx):
        guild = ctx.guild
        if guild.icon:
            embed = discord.Embed(title='Server Icon', color=discord.Color.blue())
            embed.set_image(url=guild.icon)
            await ctx.send(embed=embed)
        else:
            await ctx.send('This server has no icon')

    @bot.command(name='support', description='Get support server invite')
    async def support(ctx):
        await ctx.send('Support server: https://discord.gg/Wha6xNQEkm')

    @bot.command(name='donate', description='Get a donation link')
    async def donate(ctx):
        await ctx.send('Donate: https://buymeacoffee.com/lunex')

    @bot.command(name='setup', description='Show bot setup instructions')
    async def setup(ctx):
        embed = discord.Embed(title='Bot Setup', color=discord.Color.blue())
        embed.add_field(name='Help', value='Use `!help` to browse commands', inline=False)
        embed.add_field(name='Support', value='Use `!support` for the support server', inline=False)
        embed.add_field(name='Donate', value='Use `!donate` to support the bot', inline=False)
        embed.add_field(name='Prefix', value='Use `!prefix <new>` to change prefix', inline=False)
        embed.add_field(name='Tickets', value='If enabled, use `!tickets_setup` then `!ticket_panel`', inline=False)
        await ctx.send(embed=embed)

    @bot.command(name='uptime', description='Show bot uptime')
    async def uptime(ctx):
        started = getattr(ctx.bot, 'started_at', None)
        if not started:
            await ctx.send('Uptime information is not available yet')
            return
        delta = discord.utils.utcnow() - started
        days, remainder = divmod(int(delta.total_seconds()), 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)
        await ctx.send(f'Uptime: {days}d {hours}h {minutes}m {seconds}s')

    @bot.command(name='nickname', aliases=['nick'], description='Change a user nickname')
    @commands.has_permissions(manage_nicknames=True)
    async def nickname(ctx, member: discord.Member = None, *, new_nick: str = None):
        member = member or ctx.author
        if not new_nick:
            await ctx.send('Please provide a nickname')
            return
        try:
            await member.edit(nick=new_nick)
            await ctx.send(f'Nickname updated for {member.mention}')
        except discord.Forbidden:
            await ctx.send('I do not have permission to change that nickname')
        except Exception as e:
            await ctx.send(f'Failed to update nickname: {e}')

    @bot.tree.command(name='nickname', description='Change a user nickname')
    @app_commands.describe(member='Member to rename', new_nick='New nickname')
    @app_commands.checks.has_permissions(manage_nicknames=True)
    async def nickname_slash(interaction: discord.Interaction, member: discord.Member = None, new_nick: str = None):
        member = member or interaction.user
        if not new_nick:
            await interaction.response.send_message('Please provide a nickname.', ephemeral=True)
            return
        try:
            await member.edit(nick=new_nick)
            await interaction.response.send_message(f'Nickname updated for {member.mention}')
        except discord.Forbidden:
            await interaction.response.send_message('I do not have permission to change that nickname.', ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f'Failed to update nickname: {e}', ephemeral=True)

    @bot.command(name='cmds', description='List all commands')
    async def cmds(ctx):
        cmds = [c.name for c in bot.tree.get_commands()]
        await ctx.send(f'{len(cmds)} commands available. Use `/help` for details.')
    
    @bot.tree.command(name='cmds', description='List all commands')
    async def cmds_slash(interaction: discord.Interaction):
        cmds = [c.name for c in bot.tree.get_commands()]
        await interaction.response.send_message(f'{len(cmds)} commands available. Use `/help` for details.')
    
    @bot.command(name='emoji', description='View custom emojis in server')
    async def emoji(ctx):
        emojis = ctx.guild.emojis
        if not emojis:
            await ctx.send('No custom emojis')
        else:
            await ctx.send(f'Custom emojis ({len(emojis)}): {" ".join(str(e) for e in emojis[:20])}')
    
    @bot.tree.command(name='emoji', description='View custom emojis in server')
    async def emoji_slash(interaction: discord.Interaction):
        emojis = interaction.guild.emojis
        if not emojis:
            await interaction.response.send_message('No custom emojis')
        else:
            await interaction.response.send_message(f'Custom emojis ({len(emojis)}): {" ".join(str(e) for e in emojis[:20])}')
    
    @bot.command(name='stickers', description='View stickers in server')
    async def stickers(ctx):
        stickers = ctx.guild.stickers
        if not stickers:
            await ctx.send('No stickers')
        else:
            await ctx.send(f'Stickers ({len(stickers)}): {", ".join(s.name for s in stickers[:10])}')
    
    @bot.tree.command(name='stickers', description='View stickers in server')
    async def stickers_slash(interaction: discord.Interaction):
        stickers = interaction.guild.stickers
        if not stickers:
            await interaction.response.send_message('No stickers')
        else:
            await interaction.response.send_message(f'Stickers ({len(stickers)}): {", ".join(s.name for s in stickers[:10])}')
    
    @bot.command(name='roles', description='List server roles')
    async def roles(ctx):
        roles = ctx.guild.roles
        if not roles:
            await ctx.send('No roles in this server')
            return
        display_roles = [r for r in roles if r.name != "@everyone"]
        if not display_roles:
            await ctx.send('No roles to display')
            return
        display = display_roles[-20:]
        lines = []
        for r in display:
            member_count = len(r.members)
            color_hex = f"#{r.color.value:06X}" if getattr(r, 'color', None) is not None else '#000000'
            lines.append(f"**{r.name}** — Members: {member_count} — Color: {color_hex} — ID: `{r.id}`")
        embed = discord.Embed(title=f'Roles ({len(display_roles)})', description='\n'.join(lines), color=discord.Color.blue())
        embed.set_footer(text='Showing last 20 roles — names, member counts and colors')
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='roles', description='List server roles')
    async def roles_slash(interaction: discord.Interaction):
        roles = interaction.guild.roles
        if not roles:
            await interaction.response.send_message('No roles in this server')
            return
        display_roles = [r for r in roles if r.name != "@everyone"]
        if not display_roles:
            await interaction.response.send_message('No roles to display')
            return
        display = display_roles[-20:]
        lines = []
        for r in display:
            member_count = len(r.members)
            color_hex = f"#{r.color.value:06X}" if getattr(r, 'color', None) is not None else '#000000'
            lines.append(f"**{r.name}** — Members: {member_count} — Color: {color_hex} — ID: `{r.id}`")
        embed = discord.Embed(title=f'Roles ({len(display_roles)})', description='\n'.join(lines), color=discord.Color.blue())
        embed.set_footer(text='Showing last 20 roles — names, member counts and colors')
        await interaction.response.send_message(embed=embed)
    
    @bot.command(name='prefix', description='Set server prefix')
    async def prefix_cmd(ctx, new_prefix: str = None):
        from .. import db
        if not ctx.author.guild_permissions.manage_guild:
            await ctx.send('You need manage server permissions')
            return
        if new_prefix is None:
            current = await db.get_guild_prefix(DB_PATH, ctx.guild.id)
            await ctx.send(f'Current prefix: `{current}`')
        elif len(new_prefix) > 3:
            await ctx.send('Prefix must be 3 characters or less')
        else:
            await db.set_guild_prefix(DB_PATH, ctx.guild.id, new_prefix)
            await ctx.send(f'Prefix changed to `{new_prefix}`')
    
    @bot.tree.command(name='prefix', description='Set server prefix')
    @app_commands.describe(new_prefix='New prefix (optional)')
    async def prefix_slash(interaction: discord.Interaction, new_prefix: str = None):
        from .. import db
        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message('You need manage server permissions', ephemeral=True)
            return
        if new_prefix is None:
            current = await db.get_guild_prefix(DB_PATH, interaction.guild.id)
            await interaction.response.send_message(f'Current prefix: `{current}`')
        elif len(new_prefix) > 3:
            await interaction.response.send_message('Prefix must be 3 characters or less')
        else:
            await db.set_guild_prefix(DB_PATH, interaction.guild.id, new_prefix)
            await interaction.response.send_message(f'Prefix changed to `{new_prefix}`')
    
    @bot.command(name='guildsplash', description='Show server splash image')
    async def guildsplash(ctx):
        guild = ctx.guild
        if guild.splash:
            embed = discord.Embed(title='Server Splash', color=discord.Color.blue())
            embed.set_image(url=guild.splash)
            await ctx.send(embed=embed)
        else:
            await ctx.send('This server has no splash image')
    
    @bot.tree.command(name='guildsplash', description='Show server splash image')
    async def guildsplash_slash(interaction: discord.Interaction):
        guild = interaction.guild
        if guild.splash:
            embed = discord.Embed(title='Server Splash', color=discord.Color.blue())
            embed.set_image(url=guild.splash)
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message('This server has no splash image')
    
    @bot.command(name='guildbanner', description='Show server banner')
    async def guildbanner(ctx):
        guild = ctx.guild
        if guild.banner:
            embed = discord.Embed(title='Server Banner', color=discord.Color.blue())
            embed.set_image(url=guild.banner)
            await ctx.send(embed=embed)
        else:
            await ctx.send('This server has no banner')
    
    @bot.tree.command(name='guildbanner', description='Show server banner')
    async def guildbanner_slash(interaction: discord.Interaction):
        guild = interaction.guild
        if guild.banner:
            embed = discord.Embed(title='Server Banner', color=discord.Color.blue())
            embed.set_image(url=guild.banner)
            await interaction.response.send_message(embed=embed)
        else:
            await interaction.response.send_message('This server has no banner')
    
    @bot.command(name='vanity', description='Show server vanity URL')
    async def vanity(ctx):
        guild = ctx.guild
        if guild.vanity_url:
            await ctx.send(f'Vanity URL: {guild.vanity_url}')
        else:
            await ctx.send('This server has no vanity URL')
    
    @bot.tree.command(name='vanity', description='Show server vanity URL')
    async def vanity_slash(interaction: discord.Interaction):
        guild = interaction.guild
        if guild.vanity_url:
            await interaction.response.send_message(f'Vanity URL: {guild.vanity_url}')
        else:
            await interaction.response.send_message('This server has no vanity URL')
    
    @bot.command(name='customize', description='Customize bot prefix/settings')
    async def customize(ctx):
        embed = discord.Embed(title='Bot Customization', color=discord.Color.blue())
        embed.add_field(name='Commands', value='`!prefix <new>` - Change server prefix\n`!setup` - Show setup guide', inline=False)
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='customize', description='Customize bot settings')
    async def customize_slash(interaction: discord.Interaction):
        embed = discord.Embed(title='Bot Customization', color=discord.Color.blue())
        embed.add_field(name='Commands', value='`!prefix <new>` - Change server prefix\n`!setup` - Show setup guide', inline=False)
        await interaction.response.send_message(embed=embed)
