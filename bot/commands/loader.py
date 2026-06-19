import os
import discord
from discord.ext import commands
from discord import app_commands
import importlib
import logging

logger = logging.getLogger('bot.commands')

# Patch permission checks so administrator implies all required permissions.
# discord.py checks exact permission flags, but Discord admin should bypass
# specific permission checks like manage_guild, manage_roles, etc.
_original_has_permissions = commands.has_permissions
_original_app_has_permissions = app_commands.checks.has_permissions


def _has_permissions_with_admin(**perms):
    invalid = set(perms) - set(discord.Permissions.VALID_FLAGS)
    if invalid:
        raise TypeError(f'Invalid permission(s): {", ".join(invalid)}')

    def predicate(ctx):
        permissions = ctx.permissions
        missing = []
        for perm, value in perms.items():
            actual = getattr(permissions, perm)
            if actual == value:
                continue
            if value and getattr(permissions, 'administrator', False):
                continue
            missing.append(perm)
        if not missing:
            return True
        raise commands.MissingPermissions(missing)

    return commands.check(predicate)


def _app_has_permissions_with_admin(**perms):
    invalid = perms.keys() - discord.Permissions.VALID_FLAGS.keys()
    if invalid:
        raise TypeError(f'Invalid permission(s): {", ".join(invalid)}')

    def predicate(interaction):
        permissions = interaction.permissions
        missing = []
        for perm, value in perms.items():
            actual = getattr(permissions, perm)
            if actual == value:
                continue
            if value and getattr(permissions, 'administrator', False):
                continue
            missing.append(perm)
        if not missing:
            return True
        raise app_commands.MissingPermissions(missing)

    return app_commands.check(predicate)


commands.has_permissions = _has_permissions_with_admin
app_commands.checks.has_permissions = _app_has_permissions_with_admin

HERE = os.path.dirname(__file__)
COMMANDS_TXT = os.path.join(HERE, '..', 'commands_list.txt')

def _wrap_send_method(orig_send):
    async def wrapped(self, *args, **kwargs):
        if args and isinstance(args[0], str) and 'embed' not in kwargs:
            kwargs['embed'] = discord.Embed(description=args[0], color=discord.Color.blurple())
            args = args[1:]
        elif 'content' in kwargs and isinstance(kwargs['content'], str) and 'embed' not in kwargs:
            kwargs['embed'] = discord.Embed(description=kwargs.pop('content'), color=discord.Color.blurple())
        return await orig_send(self, *args, **kwargs)
    return wrapped

def _enable_auto_embed_responses():
    if getattr(commands.Context, '_embed_send_wrapped', False):
        return
    commands.Context._embed_send_wrapped = True

    if hasattr(commands.Context, 'send'):
        commands.Context._original_send = commands.Context.send
        commands.Context.send = _wrap_send_method(commands.Context._original_send)

    if hasattr(commands.Context, 'reply'):
        commands.Context._original_reply = commands.Context.reply
        commands.Context.reply = _wrap_send_method(commands.Context._original_reply)

    if hasattr(discord.InteractionResponse, 'send_message'):
        discord.InteractionResponse._original_send_message = discord.InteractionResponse.send_message
        discord.InteractionResponse.send_message = _wrap_send_method(discord.InteractionResponse._original_send_message)

    if hasattr(discord.Interaction, 'followup'):
        followup_type = type(discord.Interaction.followup)
        if hasattr(followup_type, 'send') and not getattr(followup_type, '_embed_send_wrapped', False):
            followup_type._embed_send_wrapped = True
            followup_type._original_send = followup_type.send
            followup_type.send = _wrap_send_method(followup_type._original_send)

def _disable_direct_slash_decorators(bot: commands.Bot):
    if hasattr(bot.tree, '_original_command'):
        return

    def no_op_command(*args, **kwargs):
        def decorator(func):
            return func
        return decorator

    bot.tree._original_command = bot.tree.command
    bot.tree.command = no_op_command


def _enable_safe_global_slash_registration(bot: commands.Bot):
    if hasattr(bot.tree, '_safe_global_slash'):
        return

    original_add_command = bot.tree.add_command
    original_command = bot.tree.command

    def add_command(command, *args, **kwargs):
        try:
            return original_add_command(command, *args, **kwargs)
        except app_commands.CommandLimitReached:
            logger.warning('Global slash command limit reached, skipping %r', getattr(command, 'name', repr(command)))
            return command
        except app_commands.CommandAlreadyRegistered:
            return command

    def command(*args, **kwargs):
        decorator = original_command(*args, **kwargs)

        def safe_decorator(func):
            try:
                return decorator(func)
            except app_commands.CommandLimitReached:
                logger.warning('Global slash command limit reached for %r, skipping slash decorator.', func.__name__)
                return func
            except app_commands.CommandAlreadyRegistered:
                return func

        return safe_decorator

    bot.tree.add_command = add_command
    bot.tree.command = command
    bot.tree._safe_global_slash = True


def _scope_slash_commands_to_guild(bot: commands.Bot, guild_id: int):
    if hasattr(bot.tree, '_guild_scoped_command'):
        return

    original_add_command = bot.tree.add_command
    original_command = bot.tree.command
    guild_obj = discord.Object(id=guild_id)

    def add_command(command, *args, **kwargs):
        if 'guild' not in kwargs and 'guilds' not in kwargs:
            kwargs['guild'] = guild_obj
        try:
            return original_add_command(command, *args, **kwargs)
        except app_commands.CommandLimitReached:
            logger.warning('Slash command limit reached for guild %s, skipping %r', guild_id, command.name)
            return command
        except app_commands.CommandAlreadyRegistered:
            return command

    def command(*args, **kwargs):
        if 'guild' not in kwargs and 'guilds' not in kwargs:
            kwargs['guild'] = guild_obj
        decorator = original_command(*args, **kwargs)

        def safe_decorator(func):
            try:
                return decorator(func)
            except app_commands.CommandLimitReached:
                logger.warning('Slash command limit reached for guild %s, skipping slash decorator for %r', guild_id, func.__name__)
                return func
            except app_commands.CommandAlreadyRegistered:
                return func

        return safe_decorator

    bot.tree.add_command = add_command
    bot.tree.command = command
    bot.tree._guild_scoped_command = guild_id



async def register_commands(bot: commands.Bot):
    """Load all command modules and register stubs for unlisted commands."""
    _enable_auto_embed_responses()
    
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    dev_guild = os.getenv('DEV_GUILD')
    if slash_enabled:
        _enable_safe_global_slash_registration(bot)
        if dev_guild:
            try:
                guild_id = int(dev_guild.strip())
                _scope_slash_commands_to_guild(bot, guild_id)
                logger.info('Guild-scoped slash commands enabled for dev guild %s.', guild_id)
            except Exception:
                logger.warning('Invalid DEV_GUILD value %r. Using default slash behavior.', dev_guild)
        else:
            logger.info('Slash commands enabled globally. This also allows slash command usage in DMs. If you need more than 100 app commands, set DEV_GUILD to a guild ID.')
    else:
        _disable_direct_slash_decorators(bot)

    # Priority order: core utilities, moderation, economy, roles, fun, etc.
    module_priority = [
        'utility',      # ping, help, invite, userinfo, user utilities
        'moderation',   # ban, kick, warn, mute, timeout, etc.
        'level_misc',   # level/xp, quote, starboard, birthdays
        'invites',      # invite tracker and admin invite commands
        'help_cmd',     # help command
        'ping',         # simple ping test
        'economy',      # balance, give, gamble, slots, etc.
        'roles',        # role management, autorole, reaction roles
        'confessions_tickets',  # confessions, tickets, logging, welcome/goodbye
        'fun',          # fun commands, memes, games
        'advanced',     # antinuke, antiraid, filters, settings
        'voicemaster',  # temporary voice channel hub and room management
        'giveaway',     # giveaways: start, end, reroll, list
        'music',        # music (Lavalink/Wavelink)
        'stubs',        # catch-all stubs for remaining commands
    ]
    
    loaded_commands = set()
    
    # Load modules in priority order
    for modname_short in module_priority:
        modname = f'bot.commands.{modname_short}'
        try:
            mod = importlib.import_module(modname)
            if hasattr(mod, 'setup'):
                await mod.setup(bot)
                # Track which commands were loaded
                for cmd in bot.commands:
                    loaded_commands.add(cmd.name)
                logger.info(f'Loaded command module: {modname_short}')
        except Exception as e:
            logger.error(f'Failed loading {modname}: {e}', exc_info=True)
    
    # Ensure every command has a help/description fallback.
    for cmd in bot.commands:
        if not getattr(cmd, 'description', None) and not getattr(cmd, 'help', None):
            cmd.help = cmd.callback.__doc__ or f'{cmd.name.replace("_", " ").capitalize()} command.'

    # Add automatic abbreviations/aliases for prefix commands.
    existing_names = {cmd.name for cmd in bot.commands}
    existing_aliases = {alias for cmd in bot.commands for alias in getattr(cmd, 'aliases', ())}

    def _alias_candidates(name: str) -> list[str]:
        candidates: list[str] = []
        parts = name.split('_')
        if len(parts) > 1:
            joined = ''.join(parts)
            if joined != name:
                candidates.append(joined)
            acronym = ''.join(part[0] for part in parts if part)
            if len(acronym) > 1:
                candidates.append(acronym)
        # Try progressively longer unique prefixes for every command
        max_prefix = min(6, len(name))
        for length in range(2, max_prefix):
            candidates.append(name[:length])
        # Add some hard-coded convenient aliases for large modules
        if name == 'voicemaster':
            candidates.extend(['vc', 'vm'])
        if name == 'giveaway':
            candidates.append('gw')
        if name.startswith('ticket'):
            candidates.append('tk')
        if name.startswith('confessions'):
            candidates.append('cf')
        return candidates

    for cmd in bot.commands:
        if not getattr(cmd, 'aliases', None):
            cmd.aliases = []
        new_aliases: list[str] = []
        for alias in _alias_candidates(cmd.name):
            if alias == cmd.name:
                continue
            if alias in existing_names or alias in existing_aliases:
                continue
            new_aliases.append(alias)
            existing_aliases.add(alias)
        if new_aliases:
            cmd.aliases = list(cmd.aliases) + new_aliases
            # Register aliases in bot command mapping so they are invokable
            try:
                for alias in new_aliases:
                    if alias not in bot.all_commands:
                        bot.all_commands[alias] = cmd
            except Exception:
                # fall back silently if bot internals are different
                pass

    logger.info(f'Total prefix commands registered: {len(bot.commands)}')
    if slash_enabled:
        try:
            wrapper_count = await _register_slash_wrappers(bot)
            logger.info(f'Slash command wrapper registration enabled, added {wrapper_count} wrappers.')
        except Exception as e:
            logger.error(f'Failed to register slash wrappers: {e}', exc_info=True)
    else:
        logger.info('Running in prefix-only mode: slash commands disabled.')


async def _register_slash_wrappers(bot: commands.Bot):
    from discord import app_commands

    async def _convert_arg(guild, val, pconverter):
        # Best-effort conversions based on annotation or converter class name
        if val is None:
            return None
        # ints
        try:
            if pconverter in (int, float) or getattr(pconverter, '__name__', '').lower() in ('int', 'float'):
                return int(val) if pconverter is int or getattr(pconverter, '__name__', '').lower() == 'int' else float(val)
        except Exception:
            pass

        name = getattr(pconverter, '__name__', '') or getattr(type(pconverter), '__name__', '')
        lname = name.lower()

        if 'member' in lname or 'user' in lname:
            try:
                if val.isdigit():
                    return guild.get_member(int(val))
                if val.startswith('<@'):
                    vid = ''.join(ch for ch in val if ch.isdigit())
                    return guild.get_member(int(vid))
                for m in guild.members:
                    if m.name == val or f'{m.name}#{m.discriminator}' == val:
                        return m
            except Exception:
                return None

        if 'role' in lname:
            try:
                if val.isdigit():
                    return guild.get_role(int(val))
                for r in guild.roles:
                    if r.name == val:
                        return r
            except Exception:
                return None

        if 'bool' in lname:
            v = val.lower()
            if v in ('true', 'yes', '1', 'on'):
                return True
            if v in ('false', 'no', '0', 'off'):
                return False

        # fallback: raw string
        return val

    def _make_callback(cmd: commands.Command):
        """Create a slash callback with proper parameter names (not generic 'args')."""
        try:
            sig = cmd.clean_params
        except AttributeError:
            sig = {}
        
        # If no parameters, create a simple no-arg callback
        if not sig:
            async def _slash_no_args(interaction: discord.Interaction):
                await interaction.response.defer()
                
                class _Ctx:
                    def __init__(self, inter):
                        self.interaction = inter
                        self.author = inter.user
                        self.guild = inter.guild
                        self.channel = inter.channel
                        self.bot = inter.client

                    async def send(self, *a, **k):
                        allowed = k.pop('allowed_mentions', discord.AllowedMentions.none())
                        if len(a) >= 1 and isinstance(a[0], str):
                            desc = a[0]
                            emb = discord.Embed(description=desc)
                            if interaction.response.is_done():
                                return await interaction.followup.send(embed=emb, allowed_mentions=allowed)
                            return await interaction.response.send_message(embed=emb, allowed_mentions=allowed)
                        if interaction.response.is_done():
                            return await interaction.followup.send(*a, allowed_mentions=allowed, **k)
                        return await interaction.response.send_message(*a, allowed_mentions=allowed, **k)

                    async def reply(self, *a, **k):
                        return await self.send(*a, **k)

                ctx = _Ctx(interaction)
                try:
                    await cmd.callback(ctx)
                except Exception as e:
                    try:
                        await ctx.send(f'Error: {e}')
                    except:
                        pass
            
            return _slash_no_args
        
        # Build function definition with proper parameter names using exec
        param_names = list(sig.keys())
        param_defs = ', '.join([f'{pname}: str = ""' for pname in param_names])
        
        func_code = f'''
async def _slash_with_params(interaction: discord.Interaction, {param_defs}):
    await interaction.response.defer()
    
    class _Ctx:
        def __init__(self, inter):
            self.interaction = inter
            self.author = inter.user
            self.guild = inter.guild
            self.channel = inter.channel
            self.bot = inter.client

        async def send(self, *a, **k):
            allowed = k.pop('allowed_mentions', discord.AllowedMentions.none())
            if len(a) >= 1 and isinstance(a[0], str):
                desc = a[0]
                emb = discord.Embed(description=desc)
                if interaction.response.is_done():
                    return await interaction.followup.send(embed=emb, allowed_mentions=allowed)
                return await interaction.response.send_message(embed=emb, allowed_mentions=allowed)
            if interaction.response.is_done():
                return await interaction.followup.send(*a, allowed_mentions=allowed, **k)
            return await interaction.response.send_message(*a, allowed_mentions=allowed, **k)

        async def reply(self, *a, **k):
            return await self.send(*a, **k)

    ctx = _Ctx(interaction)
    
    # Convert and prepare arguments
    import shlex
    from_slash = {{{", ".join([f"'{pname}': {pname}" for pname in param_names])}}}
    params = []
    
    for pname, pconverter in _cmd_params.items():
        val = from_slash.get(pname, '')
        if not val:
            params.append(None)
        else:
            conv = await _convert_arg_inner(interaction.guild, val, pconverter)
            params.append(conv)
    
    try:
        await _cmd_callback(ctx, *params)
    except Exception as e:
        try:
            await ctx.send(f'Error: {{e}}')
        except:
            pass
'''
        
        namespace = {
            'discord': discord,
            '_cmd_callback': cmd.callback,
            '_cmd_params': sig,
            '_convert_arg_inner': _convert_arg,
        }
        
        exec(func_code, namespace)
        return namespace['_slash_with_params']

    added_wrappers = 0
    guild_obj = None
    guild_id = getattr(bot.tree, '_guild_scoped_command', None)
    if guild_id is not None:
        guild_obj = discord.Object(id=guild_id)

    def _existing_app_command(name: str):
        if guild_obj is not None:
            return bot.tree.get_command(name, guild=guild_obj)
        return bot.tree.get_command(name)

    def _get_existing_app_command_count():
        if guild_obj is not None and hasattr(bot.tree, '_guild_commands'):
            return len(bot.tree._guild_commands.get(guild_id, {}))
        if hasattr(bot.tree, '_commands') and bot.tree._commands is not None:
            return len(bot.tree._commands)
        return 0

    existing_app_command_count = _get_existing_app_command_count()
    # Add slash commands for each prefix command
    for cmd in list(bot.commands):
        if existing_app_command_count >= 100:
            break
        # use qualified name to include group/subcommand (space -> underscore)
        name = cmd.qualified_name.replace(' ', '_')
        # Skip if an app command with same name exists
        existing = _existing_app_command(name)
        if existing:
            continue
        callback = _make_callback(cmd)
        desc = (cmd.help or cmd.short_doc or cmd.callback.__doc__ or 'Prefix command converted to slash')[:100]
        app_cmd = app_commands.Command(name=name, description=desc, callback=callback)
        try:
            bot.tree.add_command(app_cmd)
            added_wrappers += 1
            existing_app_command_count += 1
        except app_commands.CommandLimitReached:
            break
        except app_commands.CommandAlreadyRegistered:
            continue
    return added_wrappers
