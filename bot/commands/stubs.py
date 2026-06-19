from discord.ext import commands
from discord import app_commands
import discord
import os

async def setup(bot: commands.Bot):
    """Comprehensive stub commands covering all remaining categories."""
    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *args, **kwargs: lambda fn: fn)
    
    music_cmds = [
        'nowplaying', 'fm', 'soundcloud',
        'top', 'track', 'artist', 'album', 'playlist', 'plays', 'taste', 'collage'
    ]
    
    misc_cmds = [
        'afk', 'changelog', 'topgg', 'vote'
    ]
    
    all_stub_cmds = music_cmds + misc_cmds
    
    for cmd_name in all_stub_cmds:
        if bot.get_command(cmd_name):
            continue

        # Create prefix command version
        async def stub_cmd(ctx, _name: str = cmd_name):
            await ctx.send(f'`{_name}` is available but not fully implemented yet. Use `help` for more info.')
        
        stub_cmd.__name__ = f'{cmd_name}_prefix'
        bot.add_command(commands.Command(stub_cmd, name=cmd_name, help=f'Stub command for {cmd_name}'))

        if bot.tree.get_command(cmd_name):
            continue

        # Create slash command version if explicitly enabled
        try:
            async def _build_stub_slash(_name: str):
                @maybe_slash(name=cmd_name, description=f'{cmd_name} command (stub)')
                async def stub_slash(interaction: discord.Interaction, _name: str = _name):
                    await interaction.response.send_message(f'`{_name}` is available but not fully implemented yet. Use `/help` for more info.')
                return stub_slash

            stub_slash = await _build_stub_slash(cmd_name)
            stub_slash.__name__ = f'{cmd_name}_slash'
        except app_commands.CommandLimitReached:
            continue
