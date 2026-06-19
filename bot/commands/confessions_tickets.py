from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os
import asyncio
from typing import Optional

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')
import logging

logger = logging.getLogger('bot.commands.confessions_tickets')

def get_color(color_name: str) -> discord.Color:
    """Convert color name to discord.Color."""
    colors = {
        'red': discord.Color.red(),
        'blue': discord.Color.blue(),
        'green': discord.Color.green(),
        'yellow': discord.Color.yellow(),
        'purple': discord.Color.purple(),
        'pink': discord.Color.from_rgb(255, 192, 203),
        'orange': discord.Color.orange(),
        'white': discord.Color.from_rgb(255, 255, 255),
    }
    return colors.get(color_name.lower(), discord.Color.blue())

async def _get_valid_open_ticket(guild: discord.Guild, user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT channel_id FROM tickets WHERE guild_id=? AND user_id=? AND status='open'", (guild.id, user_id))
        rows = await cur.fetchall()
        if not rows:
            return None
        for row in rows:
            channel_id = row[0]
            if guild.get_channel(channel_id):
                return channel_id
            await db.execute('UPDATE tickets SET status=? WHERE guild_id=? AND user_id=? AND channel_id=?', ('closed', guild.id, user_id, channel_id))
        await db.commit()
    return None

class TicketPanel:
    """Legacy placeholder - panels now use reactions instead of UI buttons."""
    pass


class TicketPanelView(discord.ui.View):
    """Persistent ticket panel with a Create Ticket button."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label='Create ticket', style=discord.ButtonStyle.primary, custom_id='ticket:create')
    async def create_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        user = interaction.user

        # Load config
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT category_id, support_role_id FROM ticket_config WHERE guild_id=?', (guild.id,))
            cfg = await cur.fetchone()
        if not cfg or not cfg[0]:
            return await interaction.followup.send('❌ Ticket system not configured. Ask an admin to run `!tickets_setup`', ephemeral=True)

        category_id, support_role_id = cfg
        category = guild.get_channel(category_id) if category_id else None
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        if support_role_id:
            support_role = guild.get_role(support_role_id)
            if support_role:
                overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        existing = await _get_valid_open_ticket(guild, user.id)
        if existing:
            chan = guild.get_channel(existing)
            return await interaction.followup.send(f'❌ You already have an open ticket: {chan.mention if chan else "(channel)"}', ephemeral=True)

        try:
            ticket_channel = await guild.create_text_channel(f'ticket-{user.id}', category=category, overwrites=overwrites)
        except Exception:
            return await interaction.followup.send('❌ Failed to create ticket channel (missing permissions?)', ephemeral=True)

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO tickets(guild_id, user_id, channel_id, reason) VALUES(?,?,?,?)', (guild.id, user.id, ticket_channel.id, 'Created from panel'))
            await db.commit()

        # send welcome embed
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (guild.id,))
            embed_config = await cur.fetchone()

        if embed_config:
            welcome_title = embed_config[4] or 'Ticket Created'
            welcome_desc = embed_config[5] or 'Welcome to your support ticket'
            welcome_color = get_color(embed_config[6] or 'green')
        else:
            welcome_title = 'Ticket Created'
            welcome_desc = 'Welcome to your support ticket'
            welcome_color = discord.Color.green()

        embed = discord.Embed(title=welcome_title, description=welcome_desc, color=welcome_color)
        embed.add_field(name='User', value=user.mention, inline=False)
        embed.add_field(name='Reason', value='Created from panel', inline=False)
        embed.add_field(name='Created', value=discord.utils.format_dt(discord.utils.utcnow(), style='F'), inline=False)

        close_view = TicketCloseView()
        await ticket_channel.send(embed=embed, view=close_view)
        await interaction.followup.send(f'✅ Ticket created: {ticket_channel.mention}', ephemeral=True)

class TicketModal(discord.ui.Modal, title='Create Support Ticket'):
    """Modal for creating a ticket."""
    reason = discord.ui.TextInput(label='Ticket Reason', placeholder='Describe your issue...', max_length=500)

    def __init__(self, bot):
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction):
        reason = str(self.reason)
        guild = interaction.guild
        
        # Get ticket config
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT category_id, support_role_id FROM ticket_config WHERE guild_id=?', (guild.id,))
            config = await cur.fetchone()
        
        if not config or not config[0]:
            await interaction.response.send_message('❌ Ticket system not configured. Ask admins to run `/tickets_setup`', ephemeral=True)
            return

        category_id, support_role_id = config
        category = guild.get_channel(category_id)
        
        if not category:
            await interaction.response.send_message('❌ Ticket category not found', ephemeral=True)
            return

        existing = await _get_valid_open_ticket(guild, interaction.user.id)
        if existing:
            chan = guild.get_channel(existing)
            return await interaction.response.send_message(f'❌ You already have an open ticket: {chan.mention if chan else "(channel)"}', ephemeral=True)

        # Create ticket channel
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        
        if support_role_id:
            support_role = guild.get_role(support_role_id)
            if support_role:
                overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        try:
            ticket_channel = await guild.create_text_channel(
                f'ticket-{interaction.user.id}',
                category=category,
                overwrites=overwrites
            )
        except discord.Forbidden:
            await interaction.response.send_message('❌ Missing permissions to create ticket channel', ephemeral=True)
            return

        # Store ticket in database
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO tickets(guild_id, user_id, channel_id, reason) VALUES(?,?,?,?)',
                           (guild.id, interaction.user.id, ticket_channel.id, reason))
            await db.commit()

        # Get custom embed settings
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (guild.id,))
            embed_config = await cur.fetchone()

        # Send welcome message in ticket (embed_config columns: 0=guild_id, 1=panel_title, 2=panel_description,
        # 3=panel_color, 4=welcome_title, 5=welcome_description, 6=welcome_color, 7=close_title, ...)
        if embed_config:
            welcome_title = embed_config[4] or 'Ticket Created'
            welcome_desc = embed_config[5] or 'Welcome to your support ticket'
            welcome_color = get_color(embed_config[6] or 'green')
        else:
            welcome_title = 'Ticket Created'
            welcome_desc = 'Welcome to your support ticket'
            welcome_color = discord.Color.green()

        embed = discord.Embed(
            title=welcome_title,
            description=welcome_desc,
            color=welcome_color
        )
        embed.add_field(name='User', value=interaction.user.mention, inline=False)
        embed.add_field(name='Reason', value=reason, inline=False)
        embed.add_field(name='Created', value=discord.utils.format_dt(interaction.created_at, style='F'), inline=False)

        close_view = TicketCloseView()
        await ticket_channel.send(embed=embed, view=close_view)

        await interaction.response.send_message(f'✅ Ticket created: {ticket_channel.mention}', ephemeral=True)

class TicketCloseView(discord.ui.View):
    """View for closing tickets."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label='Close Ticket', style=discord.ButtonStyle.red, custom_id='ticket_close_btn')
    async def close_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT user_id FROM tickets WHERE channel_id=?', (interaction.channel.id,))
            ticket = await cur.fetchone()

            if not ticket:
                await interaction.followup.send('❌ Ticket not found', ephemeral=True)
                return

            # fetch support role id from config
            cur = await db.execute('SELECT support_role_id FROM ticket_config WHERE guild_id=?', (interaction.guild.id,))
            cfg = await cur.fetchone()
            support_role_id = cfg[0] if cfg else None

            is_creator = ticket[0] == interaction.user.id
            is_staff = support_role_id and any(role.id == support_role_id for role in interaction.user.roles)

            if not (is_creator or is_staff or interaction.user.guild_permissions.manage_channels):
                await interaction.followup.send('❌ You cannot close this ticket', ephemeral=True)
                return

            # Update ticket status
            await db.execute('UPDATE tickets SET status=? WHERE channel_id=?', ('closed', interaction.channel.id))
            await db.commit()

        await interaction.followup.send('✅ Ticket will be deleted in 5 seconds...')
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason='Ticket closed')
        except Exception:
            # ignore deletion errors
            pass

async def setup(bot: commands.Bot):
    """Confessions and tickets system."""
    # Register persistent ticket panel view so button interactions persist across restarts
    try:
        bot.add_view(TicketPanelView())
        bot.add_view(TicketCloseView())
    except Exception:
        pass
    @bot.event
    async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
        # Handle ticket panel reactions (🎫)
        logger.debug('raw reaction add: guild=%s channel=%s message=%s user=%s emoji=%s', payload.guild_id, payload.channel_id, payload.message_id, payload.user_id, getattr(payload.emoji, 'name', None) or str(payload.emoji))
        if payload.guild_id is None:
            logger.debug('raw reaction missing guild_id')
            return
        if payload.user_id == bot.user.id:
            logger.debug('raw reaction by bot user; ignoring')
            return
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute('SELECT category_id, support_role_id, panel_message_id, panel_channel_id FROM ticket_config WHERE guild_id=?', (payload.guild_id,))
                cfg = await cur.fetchone()
        except Exception as e:
            logger.exception('Failed querying ticket_config for guild %s: %s', payload.guild_id, e)
            return

        if not cfg:
            logger.debug('No ticket_config for guild %s', payload.guild_id)
            return
        category_id, support_role_id, panel_message_id, panel_channel_id = cfg
        if not panel_message_id or payload.message_id != panel_message_id:
            logger.debug('Reaction message %s does not match stored panel_message_id %s', payload.message_id, panel_message_id)
            return

        # Only react to the ticket emoji
        emoji = getattr(payload.emoji, 'name', None) or str(payload.emoji)
        if emoji != '🎫':
            logger.debug('Ignored emoji %s on panel (expecting 🎫)', emoji)
            return

        guild = bot.get_guild(payload.guild_id)
        if not guild:
            logger.debug('Guild %s not found in cache', payload.guild_id)
            return
        member = guild.get_member(payload.user_id)
        if not member:
            try:
                member = await guild.fetch_member(payload.user_id)
            except Exception:
                try:
                    member = await bot.fetch_user(payload.user_id)
                except Exception:
                    member = None
        if not member or getattr(member, 'bot', False):
            logger.debug('Member %s not found or is bot', payload.user_id)
            return

        existing = await _get_valid_open_ticket(guild, member.id)
        if existing:
            chan = guild.get_channel(existing)
            try:
                if member:
                    await member.send(f'❌ You already have an open ticket: {chan.mention if chan else "(channel)"}')
            except Exception:
                pass
            return

        # Create ticket channel
        category = guild.get_channel(category_id) if category_id else None
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        if support_role_id:
            support_role = guild.get_role(support_role_id)
            if support_role:
                overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        try:
            ticket_channel = await guild.create_text_channel(f'ticket-{member.id}', category=category, overwrites=overwrites)
        except Exception:
            try:
                channel = guild.get_channel(panel_message_id)
            except Exception:
                channel = None
            return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO tickets(guild_id, user_id, channel_id, reason) VALUES(?,?,?,?)', (guild.id, member.id, ticket_channel.id, 'Created from panel'))
            await db.commit()

        embed = discord.Embed(title='Ticket Created', description=f'{member.mention} created a ticket. Support will be with you shortly.', color=discord.Color.green())
        close_view = TicketCloseView()
        await ticket_channel.send(embed=embed, view=close_view)
        try:
            user = guild.get_member(payload.user_id)
            if user:
                await user.send(f'Your ticket has been created: {ticket_channel.mention}')
        except Exception:
            pass

    @bot.event
    async def on_reaction_add(reaction: discord.Reaction, user: discord.User):
        # Fallback for cached message reactions
        if not reaction.message.guild:
            return
        try:
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute('SELECT panel_message_id FROM ticket_config WHERE guild_id=?', (reaction.message.guild.id,))
                row = await cur.fetchone()
        except Exception:
            return
        if not row:
            return
        panel_message_id = row[0]
        if reaction.message.id != panel_message_id:
            return
        emoji = getattr(reaction.emoji, 'name', None) or str(reaction.emoji)
        if emoji != '🎫':
            return
        if user.bot:
            return

        # quick feedback
        try:
            await reaction.message.add_reaction('✅')
        except Exception:
            pass

        guild = reaction.message.guild
        try:
            member = guild.get_member(user.id) or await guild.fetch_member(user.id)
        except Exception:
            return

        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT category_id, support_role_id FROM ticket_config WHERE guild_id=?', (guild.id,))
            cfg = await cur.fetchone()
        if not cfg:
            return
        existing = await _get_valid_open_ticket(guild, member.id)
        if existing:
            chan = guild.get_channel(existing)
            try:
                await member.send(f'❌ You already have an open ticket: {chan.mention if chan else "(channel)"}')
            except Exception:
                pass
            return
        category_id, support_role_id = cfg
        category = guild.get_channel(category_id) if category_id else None
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }
        if support_role_id:
            support_role = guild.get_role(support_role_id)
            if support_role:
                overwrites[support_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        try:
            ticket_channel = await guild.create_text_channel(f'ticket-{member.id}', category=category, overwrites=overwrites)
        except Exception:
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT INTO tickets(guild_id, user_id, channel_id, reason) VALUES(?,?,?,?)', (guild.id, member.id, ticket_channel.id, 'Created from panel'))
            await db.commit()
        embed = discord.Embed(title='Ticket Created', description=f'{member.mention} created a ticket. Support will be with you shortly.', color=discord.Color.green())
        close_view = TicketCloseView()
        await ticket_channel.send(embed=embed, view=close_view)
    
    # ========================= CONFESSIONS =========================
    
    @bot.command(name='confessions_add')
    @commands.has_permissions(manage_guild=True)
    async def confessions_add(ctx, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO confession_config(guild_id, channel_id) VALUES(?,?)',
                           (ctx.guild.id, channel.id))
            await db.commit()
        await ctx.send(f'✅ Confessions channel set to {channel.mention}')
    
    @bot.tree.command(name='confessions_add', description='Set confession channel')
    @app_commands.describe(channel='Channel for confessions')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def confessions_add_slash(interaction: discord.Interaction, channel: discord.TextChannel):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR REPLACE INTO confession_config(guild_id, channel_id) VALUES(?,?)',
                           (interaction.guild.id, channel.id))
            await db.commit()
        await interaction.response.send_message(f'✅ Confessions channel set to {channel.mention}')
    
    @bot.command(name='confessions_config')
    async def confessions_config(ctx):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT channel_id FROM confession_config WHERE guild_id=?', (ctx.guild.id,))
            row = await cur.fetchone()
        if row:
            channel = ctx.guild.get_channel(row[0])
            await ctx.send(f'Confessions channel: {channel.mention if channel else "deleted"}')
        else:
            await ctx.send('No confessions channel set')
    
    @bot.tree.command(name='confessions_config', description='View confession config')
    async def confessions_config_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT channel_id FROM confession_config WHERE guild_id=?', (interaction.guild.id,))
            row = await cur.fetchone()
        if row:
            channel = interaction.guild.get_channel(row[0])
            await interaction.response.send_message(f'Confessions channel: {channel.mention if channel else "deleted"}')
        else:
            await interaction.response.send_message('No confessions channel set')
    
    # ========================= TICKETS =========================
    
    @bot.command(name='tickets_setup')
    @commands.has_permissions(manage_guild=True)
    async def tickets_setup(ctx, category: discord.CategoryChannel = None, support_role: discord.Role = None):
        """Setup ticket system. Usage: !tickets_setup [category] [support_role]"""
        if not category:
            # Create default category
            try:
                category = await ctx.guild.create_category('Support Tickets')
            except discord.Forbidden:
                await ctx.send('❌ Missing permissions to create category')
                return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO ticket_config(guild_id, category_id, support_role_id) VALUES(?,?,?)',
                (ctx.guild.id, category.id, support_role.id if support_role else None)
            )
            await db.commit()

        await ctx.send(f'✅ Ticket system configured!\n📁 Category: {category.mention}\n👥 Support Role: {support_role.mention if support_role else "None"}')
    
    @bot.tree.command(name='tickets_setup', description='Setup ticket system')
    @app_commands.describe(category='Ticket category (creates new if not specified)', support_role='Support staff role (optional)')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def tickets_setup_slash(interaction: discord.Interaction, category: discord.CategoryChannel = None, support_role: discord.Role = None):
        await interaction.response.defer()
        
        if not category:
            try:
                category = await interaction.guild.create_category('Support Tickets')
            except discord.Forbidden:
                await interaction.followup.send('❌ Missing permissions to create category')
                return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(
                'INSERT OR REPLACE INTO ticket_config(guild_id, category_id, support_role_id) VALUES(?,?,?)',
                (interaction.guild.id, category.id, support_role.id if support_role else None)
            )
            await db.commit()

        await interaction.followup.send(f'✅ Ticket system configured!\n📁 Category: {category.mention}\n👥 Support Role: {support_role.mention if support_role else "None"}')
    
    @bot.command(name='ticket_panel')
    @commands.has_permissions(manage_guild=True)
    async def ticket_panel(ctx):
        """Send the ticket creation panel."""
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (ctx.guild.id,))
            embed_config = await cur.fetchone()

        if embed_config:
            panel_title = embed_config[1] or 'Support Tickets'
            panel_desc = embed_config[2] or 'React with 🎫 to create a support ticket'
            panel_color = get_color(embed_config[3] or 'blue')
        else:
            panel_title = 'Support Tickets'
            panel_desc = 'React with 🎫 to create a support ticket'
            panel_color = discord.Color.blue()

        embed = discord.Embed(title=panel_title, description=panel_desc, color=panel_color)
        # Visual menu-like fields to resemble the screenshot layout
        embed.add_field(name='🎫 Create Ticket', value='Click the button below to open a private support channel', inline=False)
        embed.add_field(name='ℹ️ Info', value='Provide details when prompted in the ticket channel', inline=False)
        embed.add_field(name='🕒 Response Time', value='Support will respond as soon as possible', inline=False)

        view = TicketPanelView()
        panel_msg = await ctx.send(embed=embed, view=view)
        logger.info('Posted ticket panel message %s in guild %s channel %s', panel_msg.id, ctx.guild.id, panel_msg.channel.id)

        # store panel message id in ticket_config while preserving existing category/role config
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT category_id, support_role_id FROM ticket_config WHERE guild_id=?', (ctx.guild.id,))
            prev = await cur.fetchone()
            category_id = prev[0] if prev else None
            support_role_id = prev[1] if prev else None
            await db.execute('INSERT OR REPLACE INTO ticket_config(guild_id, category_id, support_role_id, panel_message_id, panel_channel_id) VALUES(?,?,?,?,?)', (ctx.guild.id, category_id, support_role_id, panel_msg.id, panel_msg.channel.id))
            await db.commit()
    
    @bot.tree.command(name='ticket_panel', description='Send ticket creation panel')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ticket_panel_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (interaction.guild.id,))
            embed_config = await cur.fetchone()

        if embed_config:
            panel_title = embed_config[1] or 'Support Tickets'
            panel_desc = embed_config[2] or 'Click the button below to create a support ticket'
            panel_color = get_color(embed_config[3] or 'blue')
        else:
            panel_title = 'Support Tickets'
            panel_desc = 'Click the button below to create a support ticket'
            panel_color = discord.Color.blue()

        embed = discord.Embed(title=panel_title, description=panel_desc, color=panel_color)
        await interaction.response.defer()
        view = TicketPanelView()
        panel_msg = await interaction.followup.send(embed=embed, view=view)
        logger.info('Posted ticket panel message %s in guild %s channel %s (slash)', panel_msg.id, interaction.guild.id, panel_msg.channel.id)
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT category_id, support_role_id FROM ticket_config WHERE guild_id=?', (interaction.guild.id,))
            prev = await cur.fetchone()
            category_id = prev[0] if prev else None
            support_role_id = prev[1] if prev else None
            await db.execute('INSERT OR REPLACE INTO ticket_config(guild_id, category_id, support_role_id, panel_message_id, panel_channel_id) VALUES(?,?,?,?,?)', (interaction.guild.id, category_id, support_role_id, panel_msg.id, panel_msg.channel.id))
            await db.commit()
    
    @bot.command(name='ticket_close')
    async def ticket_close(ctx, reason: str = None):
        """Close a ticket (only in ticket channels)."""
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT user_id FROM tickets WHERE channel_id=?', (ctx.channel.id,))
            ticket = await cur.fetchone()
            
            if not ticket:
                await ctx.send('❌ This is not a ticket channel')
                return

            is_creator = ticket[0] == ctx.author.id
            if not (is_creator or ctx.author.guild_permissions.manage_channels):
                await ctx.send('❌ You cannot close this ticket')
                return

            await db.execute('UPDATE tickets SET status=? WHERE channel_id=?', ('closed', ctx.channel.id))
            await db.commit()

        await ctx.send('✅ Ticket will be deleted in 5 seconds...')
        await ctx.channel.delete(reason=f'Ticket closed by {ctx.author}')
    
    @bot.tree.command(name='ticket_close', description='Close a ticket')
    @app_commands.describe(reason='Reason for closing')
    async def ticket_close_slash(interaction: discord.Interaction, reason: str = None):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT user_id FROM tickets WHERE channel_id=?', (interaction.channel.id,))
            ticket = await cur.fetchone()
            
            if not ticket:
                await interaction.response.send_message('❌ This is not a ticket channel', ephemeral=True)
                return

            is_creator = ticket[0] == interaction.user.id
            if not (is_creator or interaction.user.guild_permissions.manage_channels):
                await interaction.response.send_message('❌ You cannot close this ticket', ephemeral=True)
                return

            await db.execute('UPDATE tickets SET status=? WHERE channel_id=?', ('closed', interaction.channel.id))
            await db.commit()

        await interaction.response.send_message('✅ Ticket will be deleted in 5 seconds...', ephemeral=True)
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason=f'Ticket closed by {interaction.user}')
        except Exception:
            pass
    
    @bot.command(name='ticket_list')
    @commands.has_permissions(manage_guild=True)
    async def ticket_list(ctx):
        """List all open tickets."""
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM tickets WHERE guild_id=? AND status=?', (ctx.guild.id, 'open'))
            tickets = await cur.fetchall()

        if not tickets:
            await ctx.send('No open tickets')
            return

        embed = discord.Embed(title=f'Open Tickets ({len(tickets)})', color=discord.Color.blue())
        for ticket in tickets:
            channel = ctx.guild.get_channel(ticket[3])
            user = ctx.bot.get_user(ticket[2])
            if channel and user:
                embed.add_field(name=channel.name, value=f'Creator: {user.mention}\nReason: {ticket[4] or "N/A"}', inline=False)
        
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='ticket_list', description='List all open tickets')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ticket_list_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM tickets WHERE guild_id=? AND status=?', (interaction.guild.id, 'open'))
            tickets = await cur.fetchall()

        if not tickets:
            await interaction.response.send_message('No open tickets')
            return

        embed = discord.Embed(title=f'Open Tickets ({len(tickets)})', color=discord.Color.blue())
        for ticket in tickets:
            channel = interaction.guild.get_channel(ticket[3])
            user = interaction.client.get_user(ticket[2])
            if channel and user:
                embed.add_field(name=channel.name, value=f'Creator: {user.mention}\nReason: {ticket[4] or "N/A"}', inline=False)
        
        await interaction.response.send_message(embed=embed)
    
    # ========================= TICKET EMBED CUSTOMIZATION =========================
    
    @bot.command(name='ticket_embed_customize')
    @commands.has_permissions(manage_guild=True)
    async def ticket_embed_customize(ctx, setting: str, *, value: str):
        """Customize ticket embeds.
        Settings: panel_title, panel_description, panel_color, welcome_title, welcome_description, welcome_color, close_title, close_description, close_color
        """
        valid_settings = ['panel_title', 'panel_description', 'panel_color', 'welcome_title', 'welcome_description', 'welcome_color', 'close_title', 'close_description', 'close_color']
        
        if setting not in valid_settings:
            await ctx.send(f'❌ Invalid setting. Valid options: {", ".join(valid_settings)}')
            return

        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(f'INSERT OR REPLACE INTO ticket_embeds(guild_id) VALUES(?)', (ctx.guild.id,))
            await db.execute(f'UPDATE ticket_embeds SET {setting}=? WHERE guild_id=?', (value, ctx.guild.id))
            await db.commit()

        await ctx.send(f'✅ Updated `{setting}` to `{value}`')
    
    @bot.tree.command(name='ticket_embed_customize', description='Customize ticket embed messages')
    @app_commands.describe(
        setting='Setting to customize',
        value='New value for the setting'
    )
    @app_commands.choices(setting=[
        app_commands.Choice(name='Panel Title', value='panel_title'),
        app_commands.Choice(name='Panel Description', value='panel_description'),
        app_commands.Choice(name='Panel Color', value='panel_color'),
        app_commands.Choice(name='Welcome Title', value='welcome_title'),
        app_commands.Choice(name='Welcome Description', value='welcome_description'),
        app_commands.Choice(name='Welcome Color', value='welcome_color'),
        app_commands.Choice(name='Close Title', value='close_title'),
        app_commands.Choice(name='Close Description', value='close_description'),
        app_commands.Choice(name='Close Color', value='close_color'),
    ])
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ticket_embed_customize_slash(interaction: discord.Interaction, setting: str, value: str):
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute(f'INSERT OR REPLACE INTO ticket_embeds(guild_id) VALUES(?)', (interaction.guild.id,))
            await db.execute(f'UPDATE ticket_embeds SET {setting}=? WHERE guild_id=?', (value, interaction.guild.id))
            await db.commit()

        await interaction.response.send_message(f'✅ Updated `{setting}` to `{value}`')
    
    @bot.command(name='ticket_embed_view')
    @commands.has_permissions(manage_guild=True)
    async def ticket_embed_view(ctx):
        """View current ticket embed customization."""
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (ctx.guild.id,))
            config = await cur.fetchone()

        if not config:
            await ctx.send('No custom embeds configured (using defaults)')
            return

        embed = discord.Embed(title='Ticket Embed Settings', color=discord.Color.blue())
        embed.add_field(name='Panel Title', value=config[1] or 'Not set', inline=False)
        embed.add_field(name='Panel Description', value=config[2] or 'Not set', inline=False)
        embed.add_field(name='Panel Color', value=config[3] or 'blue', inline=False)
        embed.add_field(name='Welcome Title', value=config[4] or 'Not set', inline=False)
        embed.add_field(name='Welcome Description', value=config[5] or 'Not set', inline=False)
        embed.add_field(name='Welcome Color', value=config[6] or 'green', inline=False)
        embed.add_field(name='Close Title', value=config[7] or 'Not set', inline=False)
        embed.add_field(name='Close Description', value=config[8] or 'Not set', inline=False)
        embed.add_field(name='Close Color', value=config[9] or 'red', inline=False)
        
        await ctx.send(embed=embed)
    
    @bot.tree.command(name='ticket_embed_view', description='View ticket embed customization')
    @app_commands.checks.has_permissions(manage_guild=True)
    async def ticket_embed_view_slash(interaction: discord.Interaction):
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute('SELECT * FROM ticket_embeds WHERE guild_id=?', (interaction.guild.id,))
            config = await cur.fetchone()

        if not config:
            await interaction.response.send_message('No custom embeds configured (using defaults)')
            return

        embed = discord.Embed(title='Ticket Embed Settings', color=discord.Color.blue())
        embed.add_field(name='Panel Title', value=config[1] or 'Not set', inline=False)
        embed.add_field(name='Panel Description', value=config[2] or 'Not set', inline=False)
        embed.add_field(name='Panel Color', value=config[3] or 'blue', inline=False)
        embed.add_field(name='Welcome Title', value=config[4] or 'Not set', inline=False)
        embed.add_field(name='Welcome Description', value=config[5] or 'Not set', inline=False)
        embed.add_field(name='Welcome Color', value=config[6] or 'green', inline=False)
        embed.add_field(name='Close Title', value=config[7] or 'Not set', inline=False)
        embed.add_field(name='Close Description', value=config[8] or 'Not set', inline=False)
        embed.add_field(name='Close Color', value=config[9] or 'red', inline=False)
        
        await interaction.response.send_message(embed=embed)
