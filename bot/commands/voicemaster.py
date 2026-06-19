import os
import logging
import discord
from discord.utils import get
from discord.ext import commands
import aiosqlite

logger = logging.getLogger('bot.commands.voicemaster')
DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')
DEFAULT_ROOM_TEMPLATE = "{user.display_name}'s Room"
HUB_CHANNEL_NAME = 'Join to Create'
INTERFACE_CHANNEL_NAME = 'interface'
CATEGORY_NAME = 'join 2 create'

async def _init_db():
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute('''
        CREATE TABLE IF NOT EXISTS voicemaster_config (
            guild_id INTEGER PRIMARY KEY,
            hub_channel_id INTEGER,
            interface_channel_id INTEGER,
            interface_message_id INTEGER,
            category_id INTEGER,
            default_name TEXT,
            join_role_id INTEGER
        );
        ''')
        await conn.execute('''
        CREATE TABLE IF NOT EXISTS voicemaster_rooms (
            channel_id INTEGER PRIMARY KEY,
            guild_id INTEGER,
            owner_id INTEGER,
            locked INTEGER DEFAULT 0,
            hidden INTEGER DEFAULT 0,
            limit_count INTEGER DEFAULT 0,
            permitted TEXT DEFAULT ''
        );
        ''')
        # Add missing column for legacy databases
        try:
            await conn.execute('ALTER TABLE voicemaster_config ADD COLUMN interface_message_id INTEGER')
        except Exception:
            pass
        await conn.commit()


def _row_to_dict(row):
    return dict(row) if row is not None else None


async def _get_config(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM voicemaster_config WHERE guild_id=?', (guild_id,))
        return _row_to_dict(await cur.fetchone())


async def _save_config(guild_id: int, hub_id: int, interface_id: int, interface_message_id: int | None, category_id: int | None, default_name: str, join_role_id: int | None):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            'REPLACE INTO voicemaster_config (guild_id, hub_channel_id, interface_channel_id, interface_message_id, category_id, default_name, join_role_id) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (guild_id, hub_id, interface_id, interface_message_id, category_id, default_name, join_role_id)
        )
        await conn.commit()


async def _get_room(channel_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM voicemaster_rooms WHERE channel_id=?', (channel_id,))
        return _row_to_dict(await cur.fetchone())


async def _save_room(channel_id: int, guild_id: int, owner_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            'REPLACE INTO voicemaster_rooms (channel_id, guild_id, owner_id, locked, hidden, limit_count, permitted) VALUES (?, ?, ?, 0, 0, 0, ?)',
            (channel_id, guild_id, owner_id, '')
        )
        await conn.commit()


async def _delete_room(channel_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute('DELETE FROM voicemaster_rooms WHERE channel_id=?', (channel_id,))
        await conn.commit()


async def _update_room(channel_id: int, **fields):
    if not fields:
        return
    keys = ', '.join(f"{k}=?" for k in fields)
    values = [fields[k] for k in fields]
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(f'UPDATE voicemaster_rooms SET {keys} WHERE channel_id=?', (*values, channel_id))
        await conn.commit()


def _parse_permitted(value: str) -> list[int]:
    if not value:
        return []
    return [int(x) for x in value.split(',') if x.strip().isdigit()]


def _format_permitted(ids: list[int]) -> str:
    return ','.join(str(x) for x in sorted(set(ids)))


async def _get_room_by_member(member: discord.Member):
    if member.voice and member.voice.channel:
        return await _get_room(member.voice.channel.id)
    return None


async def _ensure_join_role(member: discord.Member, config: dict):
    if not config or not config.get('join_role_id'):
        return
    role = member.guild.get_role(config['join_role_id'])
    if not role:
        return
    in_vm_room = False
    if member.voice and member.voice.channel:
        room = await _get_room(member.voice.channel.id)
        in_vm_room = room is not None
    if in_vm_room:
        if role not in member.roles:
            try:
                await member.add_roles(role)
            except Exception:
                pass
    else:
        if role in member.roles:
            try:
                await member.remove_roles(role)
            except Exception:
                pass


async def _apply_room_settings(channel: discord.VoiceChannel, room: dict):
    if channel is None or room is None:
        return
    guild = channel.guild
    everyone = guild.default_role
    locked = bool(room['locked'])
    hidden = bool(room['hidden'])
    permitted_ids = _parse_permitted(room['permitted'])
    owner = guild.get_member(room['owner_id']) if room.get('owner_id') else None

    await channel.set_permissions(everyone, connect=not locked, view_channel=not hidden)
    if owner:
        await channel.set_permissions(owner, connect=True, view_channel=True)
    for permitted_id in permitted_ids:
        member = guild.get_member(permitted_id)
        if member:
            await channel.set_permissions(member, connect=True, view_channel=True)

    if room['limit_count'] and int(room['limit_count']) > 0:
        try:
            await channel.edit(user_limit=int(room['limit_count']))
        except Exception:
            pass
    else:
        try:
            await channel.edit(user_limit=0)
        except Exception:
            pass


def _build_interface_embed(config: dict) -> discord.Embed:
    embed = discord.Embed(
        title='Voice Master Control Panel',
        description='join the join 2 create channel to create your own vc use the buttons to configure ur vc channel',
        color=discord.Color.blurple()
    )
    embed.add_field(name='Hub Channel', value=f'<#{config["hub_channel_id"]}>', inline=False)
    embed.add_field(name='Default Room Name', value=config.get('default_name', DEFAULT_ROOM_TEMPLATE), inline=False)
    embed.add_field(
        name='Quick Actions',
        value='Use the buttons below to Claim, Lock/Unlock, or Hide/Reveal your room. For limits and permits use text commands in your room.',
        inline=False
    )
    embed.set_footer(text='Admins can change settings with: voicemaster setup / voicemaster category / voicemaster default name / voicemaster joinrole')
    return embed


class VoiceMasterInterface(discord.ui.View):
    def __init__(self, timeout: int | None = None):
        super().__init__(timeout=timeout)

    async def _respond_no_room(self, interaction: discord.Interaction):
        await interaction.response.send_message('You must be in a Voice Master room to use this button.', ephemeral=True)

    @discord.ui.button(label='Claim', style=discord.ButtonStyle.primary, custom_id='voicemaster:claim')
    async def claim_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await self._respond_no_room(interaction)
        if room['owner_id'] == interaction.user.id:
            return await interaction.response.send_message('You already own this room.', ephemeral=True)
        owner_member = interaction.guild.get_member(room['owner_id']) if room.get('owner_id') else None
        if owner_member and owner_member in interaction.user.voice.channel.members:
            return await interaction.response.send_message('The current owner is still in the room.', ephemeral=True)
        await _update_room(interaction.user.voice.channel.id, owner_id=interaction.user.id)
        await interaction.response.send_message('You are now the owner of this room.', ephemeral=True)

    @discord.ui.button(label='Lock', style=discord.ButtonStyle.danger, custom_id='voicemaster:lock')
    async def lock_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await interaction.followup.send('You must be in a Voice Master room to use this button.', ephemeral=True)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.followup.send('Only the room owner or a server admin can lock this room.', ephemeral=True)
        await _update_room(room['channel_id'], locked=1)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.followup.send('Room locked.', ephemeral=True)

    @discord.ui.button(label='Unlock', style=discord.ButtonStyle.success, custom_id='voicemaster:unlock')
    async def unlock_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await interaction.followup.send('You must be in a Voice Master room to use this button.', ephemeral=True)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.followup.send('Only the room owner or a server admin can unlock this room.', ephemeral=True)
        await _update_room(room['channel_id'], locked=0)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.followup.send('Room unlocked.', ephemeral=True)

    @discord.ui.button(label='Hide', style=discord.ButtonStyle.secondary, custom_id='voicemaster:hide')
    async def hide_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await interaction.followup.send('You must be in a Voice Master room to use this button.', ephemeral=True)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.followup.send('Only the room owner or a server admin can hide this room.', ephemeral=True)
        await _update_room(room['channel_id'], hidden=1)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.followup.send('Room hidden.', ephemeral=True)

    @discord.ui.button(label='Reveal', style=discord.ButtonStyle.secondary, custom_id='voicemaster:reveal')
    async def reveal_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await interaction.followup.send('You must be in a Voice Master room to use this button.', ephemeral=True)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.followup.send('Only the room owner or a server admin can reveal this room.', ephemeral=True)
        await _update_room(room['channel_id'], hidden=0)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.followup.send('Room revealed.', ephemeral=True)


async def _create_temp_room(member: discord.Member, config: dict):
    if not member.guild:
        return
    guild = member.guild
    category = guild.get_channel(config['category_id']) if config.get('category_id') else None
    room_name = config.get('default_name', DEFAULT_ROOM_TEMPLATE).format(user=member)
    room = await guild.create_voice_channel(room_name, category=category)
    await _save_room(room.id, guild.id, member.id)
    await _apply_room_settings(room, await _get_room(room.id))
    await _ensure_join_role(member, config)
    try:
        await member.move_to(room)
    except Exception:
        pass


async def setup(bot: commands.Bot):
    await _init_db()
    # Register persistent VoiceMasterInterface so buttons remain active across restarts
    try:
        bot.add_view(VoiceMasterInterface(timeout=None))
    except Exception:
        pass

    @bot.group(name='voicemaster', invoke_without_command=True, aliases=['vc'])
    @commands.has_permissions(manage_guild=True)
    async def voicemaster(ctx):
        config = await _get_config(ctx.guild.id)
        if config:
            embed = _build_interface_embed(config)
            await ctx.send(embed=embed)
        else:
            await ctx.send('VoiceMaster is not set up. Use `voicemaster setup` to initialize.')

    @voicemaster.command(name='setup', help='Set up Voice Master')
    @commands.has_permissions(manage_guild=True)
    async def voicemaster_setup(ctx):
        config = await _get_config(ctx.guild.id)
        if config:
            await ctx.send('VoiceMaster is already set up. Use `voicemaster disable` if you need to reset.')
            return
        
        category = await ctx.guild.create_category(CATEGORY_NAME)
        hub = await ctx.guild.create_voice_channel(HUB_CHANNEL_NAME, category=category)
        interface = await ctx.guild.create_text_channel(INTERFACE_CHANNEL_NAME, category=category)
        
        await interface.set_permissions(ctx.guild.default_role, send_messages=False)
        
        embed = _build_interface_embed({'hub_channel_id': hub.id, 'default_name': DEFAULT_ROOM_TEMPLATE})
        view = VoiceMasterInterface(timeout=None)
        panel_msg = await interface.send(embed=embed, view=view)

        # Save config including the interface message id
        await _save_config(ctx.guild.id, hub.id, interface.id, panel_msg.id, category.id, DEFAULT_ROOM_TEMPLATE, None)
        await ctx.send(f'VoiceMaster set up! Hub: {hub.mention}, Interface: {interface.mention}')

    @voicemaster.command(name='disable', help='Disable Voice Master (can re-run setup)')
    @commands.has_permissions(manage_guild=True)
    async def voicemaster_disable(ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('VoiceMaster is not set up.')
            return
        
        async with aiosqlite.connect(DB_PATH) as conn:
            await conn.execute('DELETE FROM voicemaster_config WHERE guild_id=?', (ctx.guild.id,))
            await conn.execute('DELETE FROM voicemaster_rooms WHERE guild_id=?', (ctx.guild.id,))
            await conn.commit()
        
        await ctx.send('VoiceMaster disabled. You can run `voicemaster setup` again to re-enable.')

    @voicemaster.command(name='category', help='Set the category for temporary voice channels')
    @commands.has_permissions(manage_guild=True)
    async def voicemaster_category(ctx, category: discord.CategoryChannel):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('VoiceMaster is not set up.')
            return
        
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], config.get('interface_message_id'), category.id, config.get('default_name', DEFAULT_ROOM_TEMPLATE), config.get('join_role_id'))
        await ctx.send(f'Category set to {category.mention}')

    @voicemaster.command(name='default_name', help='Set the default room name template')
    @commands.has_permissions(manage_guild=True)
    async def voicemaster_default_name(ctx, *, template: str):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('VoiceMaster is not set up.')
            return
        
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], config.get('interface_message_id'), config.get('category_id'), template, config.get('join_role_id'))
        await ctx.send(f'Default name set to: {template}')

    @voicemaster.command(name='joinrole', help='Set a role to assign/remove when joining/leaving VoiceMaster rooms')
    @commands.has_permissions(manage_guild=True)
    async def voicemaster_joinrole(ctx, role: discord.Role):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('VoiceMaster is not set up.')
            return
        
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], config.get('interface_message_id'), config.get('category_id'), config.get('default_name', DEFAULT_ROOM_TEMPLATE), role.id)
        await ctx.send(f'Join role set to {role.mention}')

    @bot.event
    async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        config = await _get_config(member.guild.id)
        if not config:
            return
        
        hub_channel = member.guild.get_channel(config['hub_channel_id'])
        if not hub_channel:
            return
        
        if not before.channel and after.channel and after.channel.id == hub_channel.id:
            await _create_temp_room(member, config)
        
        if before.channel and not after.channel:
            room = await _get_room(before.channel.id)
            if room and len(before.channel.members) == 0:
                try:
                    await before.channel.delete()
                except Exception:
                    pass
                await _delete_room(before.channel.id)
            if room:
                await _ensure_join_role(member, config)

        if before.channel and after.channel and before.channel != after.channel:
            old_room = await _get_room(before.channel.id)
            new_room = await _get_room(after.channel.id)
            if new_room:
                await _ensure_join_role(member, config)
            if old_room and len(before.channel.members) == 0:
                try:
                    await before.channel.delete()
                except Exception:
                    pass
                await _delete_room(before.channel.id)
            if old_room:
                await _ensure_join_role(member, config)

    @bot.event
    async def on_raw_reaction_add(payload: discord.RawReactionActionEvent):
        # Handle reactions on the interface message for controls (👑 Claim, 🔒 Lock, 🔓 Unlock, 🙈 Hide, 👀 Reveal)
        if payload.guild_id is None:
            return
        if payload.user_id == bot.user.id:
            return

        cfg = await _get_config(payload.guild_id)
        if not cfg:
            return
        interface_msg_id = cfg.get('interface_message_id')
        interface_channel_id = cfg.get('interface_channel_id')
        if not interface_msg_id or payload.message_id != interface_msg_id:
            return

        emoji = getattr(payload.emoji, 'name', None) or str(payload.emoji)
        guild = bot.get_guild(payload.guild_id)
        if not guild:
            return
        member = guild.get_member(payload.user_id)
        if not member or member.bot:
            return

        # fetch room for the reacting member (must be in a VM room for many actions)
        room = await _get_room_by_member(member)

        # Helper to send feedback; try DM else channel
        async def feedback(text: str):
            try:
                await member.send(text)
            except Exception:
                try:
                    ch = guild.get_channel(interface_channel_id)
                    if ch:
                        await ch.send(f'{member.mention} {text}')
                except Exception:
                    pass

        if emoji == '👑':
            if not room:
                await feedback('You must be in a Voice Master room to claim it.')
                return
            if room.get('owner_id') == member.id:
                await feedback('You already own this room.')
                return
            owner_member = guild.get_member(room.get('owner_id')) if room.get('owner_id') else None
            if owner_member and owner_member in member.voice.channel.members:
                await feedback('The current owner is still in the room.')
                return
            await _update_room(member.voice.channel.id, owner_id=member.id)
            await _apply_room_settings(member.voice.channel, await _get_room(member.voice.channel.id))
            await feedback('You are now the owner of this room.')
            return

        if emoji in ('🔒', '🔓', '🙈', '👀'):
            if not room:
                await feedback('You must be in a Voice Master room to use this action.')
                return
            if room.get('owner_id') != member.id and not member.guild_permissions.manage_roles:
                await feedback('Only the room owner or a server admin can perform this action.')
                return

            if emoji == '🔒':
                await _update_room(room['channel_id'], locked=1)
            elif emoji == '🔓':
                await _update_room(room['channel_id'], locked=0)
            elif emoji == '🙈':
                await _update_room(room['channel_id'], hidden=1)
            elif emoji == '👀':
                await _update_room(room['channel_id'], hidden=0)

            channel = guild.get_channel(room['channel_id'])
            await _apply_room_settings(channel, await _get_room(room['channel_id']))
            await feedback('Action applied to your room.')
