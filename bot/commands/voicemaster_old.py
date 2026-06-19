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
        await conn.commit()


def _row_to_dict(row):
    return dict(row) if row is not None else None


async def _get_config(guild_id: int):
    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        cur = await conn.execute('SELECT * FROM voicemaster_config WHERE guild_id=?', (guild_id,))
        return _row_to_dict(await cur.fetchone())


async def _save_config(guild_id: int, hub_id: int, interface_id: int, category_id: int | None, default_name: str, join_role_id: int | None):
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute(
            'REPLACE INTO voicemaster_config (guild_id, hub_channel_id, interface_channel_id, category_id, default_name, join_role_id) VALUES (?, ?, ?, ?, ?, ?)',
            (guild_id, hub_id, interface_id, category_id, default_name, join_role_id)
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
    async def claim_button(self, button: discord.ui.Button, interaction: discord.Interaction):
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
    async def lock_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await self._respond_no_room(interaction)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message('Only the room owner or a server admin can lock this room.', ephemeral=True)
        await _update_room(room['channel_id'], locked=1)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.response.send_message('Room locked.', ephemeral=True)

    @discord.ui.button(label='Unlock', style=discord.ButtonStyle.success, custom_id='voicemaster:unlock')
    async def unlock_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await self._respond_no_room(interaction)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message('Only the room owner or a server admin can unlock this room.', ephemeral=True)
        await _update_room(room['channel_id'], locked=0)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.response.send_message('Room unlocked.', ephemeral=True)

    @discord.ui.button(label='Hide', style=discord.ButtonStyle.secondary, custom_id='voicemaster:hide')
    async def hide_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await self._respond_no_room(interaction)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message('Only the room owner or a server admin can hide this room.', ephemeral=True)
        await _update_room(room['channel_id'], hidden=1)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.response.send_message('Room hidden.', ephemeral=True)

    @discord.ui.button(label='Reveal', style=discord.ButtonStyle.secondary, custom_id='voicemaster:reveal')
    async def reveal_button(self, button: discord.ui.Button, interaction: discord.Interaction):
        room = await _get_room_by_member(interaction.user)
        if not room:
            return await self._respond_no_room(interaction)
        if room['owner_id'] != interaction.user.id and not interaction.user.guild_permissions.manage_roles:
            return await interaction.response.send_message('Only the room owner or a server admin can reveal this room.', ephemeral=True)
        await _update_room(room['channel_id'], hidden=0)
        channel = interaction.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await interaction.response.send_message('Room revealed.', ephemeral=True)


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
        await _delete_room(room.id)
        try:
            await room.delete()
        except Exception:
            pass
        return

    # Do not announce room creation in the interface channel to keep the panel clean.


async def _cleanup_room(channel: discord.VoiceChannel):
    room = await _get_room(channel.id)
    if not room:
        return
    if len(channel.members) == 0:
        await _delete_room(channel.id)
        try:
            await channel.delete()
        except Exception:
            pass


async def setup(bot: commands.Bot):
    await _init_db()
    bot.add_view(VoiceMasterInterface(timeout=None))

    @bot.event
    async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        guild = member.guild
        if guild is None:
            return
        config = await _get_config(guild.id)
        if not config:
            return

        if before.channel and before.channel.id != (after.channel.id if after.channel else None):
            await _cleanup_room(before.channel)

        if after.channel and after.channel.id == config['hub_channel_id']:
            await _create_temp_room(member, config)

        await _ensure_join_role(member, config)

    @bot.group(name='voicemaster', invoke_without_command=True)
    async def voicemaster(ctx):
        await ctx.send('Use `voicemaster setup` to configure the hub, or `voicemaster claim` while in a room.')

    @voicemaster.command(name='setup')
    @commands.has_permissions(manage_roles=True)
    async def setup_cmd(ctx):
        guild = ctx.guild
        if guild is None:
            await ctx.send('This command can only be run in a server.')
            return

        config = await _get_config(guild.id)
        if config and config.get('hub_channel_id'):
            await ctx.send('Voice master is already set up in this server.')
            return

        # find or create the dedicated category
        category = get(guild.categories, name=CATEGORY_NAME)
        if category is None:
            category = await guild.create_category(CATEGORY_NAME)

        hub_channel = await guild.create_voice_channel(HUB_CHANNEL_NAME, category=category)
        interface_channel = await guild.create_text_channel(INTERFACE_CHANNEL_NAME, category=category)

        # prevent regular members from sending messages in the interface channel
        try:
            await interface_channel.set_permissions(guild.default_role, send_messages=False)
        except Exception:
            pass

        await _save_config(guild.id, hub_channel.id, interface_channel.id, category.id if category else None, DEFAULT_ROOM_TEMPLATE, None)

        embed = discord.Embed(
            title='Voice Master Setup Complete',
            description='A Join to Create hub and an interface channel have been created inside the dedicated category.',
            color=discord.Color.green()
        )
        embed.add_field(name='Hub', value=hub_channel.mention, inline=False)
        embed.add_field(name='Interface', value=interface_channel.mention, inline=False)
        embed.add_field(name='Note', value='The interface channel has been locked for regular members; admins can use the buttons or text commands.', inline=False)

        # send a richer interface message with interactive buttons
        view = VoiceMasterInterface()
        await interface_channel.send(embed=_build_interface_embed({'hub_channel_id': hub_channel.id, 'default_name': DEFAULT_ROOM_TEMPLATE}), view=view)
        await ctx.send('Voice Master setup complete. The hub and interface channels were created in the category "join 2 create".')

    @voicemaster.command(name='category')
    @commands.has_permissions(manage_roles=True)
    async def category_cmd(ctx, category: discord.CategoryChannel = None):
        if category is None:
            await ctx.send('Please provide a category mention or ID.')
            return
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], category.id, config['default_name'], config['join_role_id'])
        await ctx.send(f'New voice room category set to {category.name}.')

    @voicemaster.group(name='default', invoke_without_command=True)
    @commands.has_permissions(manage_roles=True)
    async def default_group(ctx):
        await ctx.send('Use `voicemaster default name <template>` to set the room name template.')

    @default_group.command(name='name')
    @commands.has_permissions(manage_roles=True)
    async def default_name_cmd(ctx, *, template: str):
        if not template:
            await ctx.send('Please provide a room name template. Use `{user.display_name}` or `{user}`.')
            return
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], config['category_id'], template, config['join_role_id'])
        await ctx.send(f'Default room template set to: {template}')

    @voicemaster.command(name='joinrole')
    @commands.has_permissions(manage_roles=True)
    async def joinrole_cmd(ctx, role: discord.Role = None):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        await _save_config(ctx.guild.id, config['hub_channel_id'], config['interface_channel_id'], config['category_id'], config['default_name'], role.id if role else None)
        await ctx.send(f'Join role updated: {role.name if role else "cleared"}.')

    @voicemaster.command(name='claim')
    async def claim_cmd(ctx):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to claim ownership.')
            return
        if room['owner_id'] == ctx.author.id:
            await ctx.send('You already own this room.')
            return
        owner_member = ctx.guild.get_member(room['owner_id']) if room.get('owner_id') else None
        if owner_member and owner_member in ctx.author.voice.channel.members:
            await ctx.send('The current owner is still in the room.')
            return
        await _update_room(ctx.author.voice.channel.id, owner_id=ctx.author.id)
        await ctx.send('You are now the owner of this room.')

    @voicemaster.command(name='status')
    async def status_cmd(ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        lines = [f'Hub: <#{config["hub_channel_id"]}>', f'Interface: <#{config["interface_channel_id"]}>']
        if config.get('category_id'):
            lines.append(f'Category: <#{config["category_id"]}>')
        if config.get('default_name'):
            lines.append(f'Default name: {config["default_name"]}')
        if config.get('join_role_id'):
            role = ctx.guild.get_role(config['join_role_id'])
            lines.append(f'Join role: {role.name if role else "(missing role)"}')
        await ctx.send('\n'.join(lines))

    @voicemaster.command(name='lock')
    async def lock_cmd(ctx):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can lock this room.')
            return
        await _update_room(room['channel_id'], locked=1)
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send('Room locked.')

    @voicemaster.command(name='unlock')
    async def unlock_cmd(ctx):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can unlock this room.')
            return
        await _update_room(room['channel_id'], locked=0)
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send('Room unlocked.')

    @voicemaster.command(name='hide')
    async def hide_cmd(ctx):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can hide this room.')
            return
        await _update_room(room['channel_id'], hidden=1)
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send('Room hidden.')

    @voicemaster.command(name='reveal')
    async def reveal_cmd(ctx):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can reveal this room.')
            return
        await _update_room(room['channel_id'], hidden=0)
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send('Room revealed.')

    @voicemaster.command(name='limit')
    async def limit_cmd(ctx, size: int = 0):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can set a limit.')
            return
        if size < 0 or size > 99:
            await ctx.send('Please provide a valid limit between 0 and 99.')
            return
        await _update_room(room['channel_id'], limit_count=size)
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send(f'Room limit set to {size}.')

    @voicemaster.command(name='permit')
    async def permit_cmd(ctx, member: discord.Member = None):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can permit users.')
            return
        if member is None:
            await ctx.send('Mention a member to allow them into the room.')
            return
        permitted = _parse_permitted(room['permitted'])
        permitted.append(member.id)
        await _update_room(room['channel_id'], permitted=_format_permitted(permitted))
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send(f'{member.mention} is now permitted to join the room.')

    @voicemaster.command(name='unpermit')
    async def unpermit_cmd(ctx, member: discord.Member = None):
        room = await _get_room_by_member(ctx.author)
        if not room:
            await ctx.send('You must be in a Voice Master room to use this command.')
            return
        if room['owner_id'] != ctx.author.id and not ctx.author.guild_permissions.manage_roles:
            await ctx.send('Only the room owner or a server admin can remove permitted users.')
            return
        if member is None:
            await ctx.send('Mention a member to remove from the permit list.')
            return
        permitted = _parse_permitted(room['permitted'])
        if member.id not in permitted:
            await ctx.send('That member is not currently permitted.')
            return
        permitted = [uid for uid in permitted if uid != member.id]
        await _update_room(room['channel_id'], permitted=_format_permitted(permitted))
        channel = ctx.guild.get_channel(room['channel_id'])
        await _apply_room_settings(channel, await _get_room(room['channel_id']))
        await ctx.send(f'{member.mention} has been removed from the permit list.')

    @voicemaster.command(name='remove')
    @commands.has_permissions(manage_roles=True)
    async def remove_cmd(ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        hub = ctx.guild.get_channel(config['hub_channel_id'])
        interface = ctx.guild.get_channel(config['interface_channel_id'])
        if hub:
            try:
                await hub.delete()
            except Exception:
                pass
        if interface:
            try:
                await interface.delete()
            except Exception:
                pass
        await _save_config(ctx.guild.id, None, None, None, DEFAULT_ROOM_TEMPLATE, None)
        await ctx.send('Voice Master configuration has been removed. Existing temporary rooms will remain until empty.')

    @voicemaster.command(name='disable')
    @commands.has_permissions(manage_roles=True)
    async def disable_cmd(ctx):
        config = await _get_config(ctx.guild.id)
        if not config:
            await ctx.send('Voice Master is not set up yet.')
            return
        hub = ctx.guild.get_channel(config['hub_channel_id'])
        interface = ctx.guild.get_channel(config['interface_channel_id'])
        if hub:
            try:
                await hub.delete()
            except Exception:
                pass
        if interface:
            try:
                await interface.delete()
            except Exception:
                pass
        await _save_config(ctx.guild.id, None, None, None, DEFAULT_ROOM_TEMPLATE, None)
        await ctx.send('Voice Master has been disabled. You can now run `voicemaster setup` again to reconfigure it.')
