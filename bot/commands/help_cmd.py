import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional

CATEGORY_LABELS = {
    'utility': 'Utility',
    'moderation': 'Moderation',
    'economy': 'Economy',
    'roles': 'Roles',
    'confessions_tickets': 'Confessions/Tickets',
    'fun': 'Fun',
    'advanced': 'Advanced',
    'api_commands': 'API Commands',
    'level_misc': 'Level/Misc',
    'ping': 'Ping',
    'help_cmd': 'Help',
    'giveaway': 'Giveaway',
    'stubs': 'Other',
}

COMMANDS_PER_FIELD = 6


def resolve_category(cmd: commands.Command) -> str:
    module_name = getattr(cmd.callback, '__module__', '')
    if module_name.startswith('bot.commands.'):
        key = module_name.split('.')[-1]
        return CATEGORY_LABELS.get(key, key.replace('_', ' ').title())
    # If the command is a subcommand (e.g. "giveaway start"), map by root command name
    qname = getattr(cmd, 'qualified_name', None)
    if qname and ' ' in qname:
        root = qname.split(' ')[0]
        if root in CATEGORY_LABELS:
            return CATEGORY_LABELS[root]
    if cmd.cog_name:
        return cmd.cog_name
    return 'General'


def get_command_description(cmd: commands.Command) -> str:
    return getattr(cmd, 'description', None) or cmd.help or cmd.short_doc or 'No description available.'


def format_command_usage(ctx, cmd: commands.Command) -> str:
    usage = f'{ctx.prefix}{cmd.qualified_name}'
    if cmd.signature:
        usage += f' {cmd.signature}'
    return f'`{usage}`'


def build_help_pages(ctx, commands_list: list[commands.Command]) -> tuple[list[str], dict[str, list[discord.Embed]]]:
    categories: dict[str, list[tuple[str, str]]] = {}
    for cmd_obj in commands_list:
        category = resolve_category(cmd_obj)
        description = get_command_description(cmd_obj)
        # store the Command object so we can access signature/qualified_name later
        categories.setdefault(category, []).append((cmd_obj, description))

    sorted_categories = sorted(categories.keys(), key=lambda name: list(CATEGORY_LABELS.values()).index(name) if name in CATEGORY_LABELS.values() else len(CATEGORY_LABELS) + 1)
    category_pages: dict[str, list[discord.Embed]] = {}

    for category in sorted_categories:
        entries = categories[category]
        pages: list[discord.Embed] = []
        field_texts: list[str] = []
        for cmd_obj, description in entries:
            sig = getattr(cmd_obj, 'signature', '')
            usage = f'{ctx.prefix}{cmd_obj.qualified_name}'
            if sig:
                usage = f'{usage} {sig}'
            # include aliases/abbreviations inline with the command listing
            aliases = getattr(cmd_obj, 'aliases', None) or []
            alias_text = ''
            if aliases:
                alias_text = '\n' + ' '.join(f'`{a}`' for a in aliases)
            field_texts.append(f'**`{usage}`**\n{description}{alias_text}')

        for start in range(0, len(field_texts), COMMANDS_PER_FIELD):
            chunk = field_texts[start:start + COMMANDS_PER_FIELD]
            page = discord.Embed(
                title=f'{category} Commands',
                description='Browse commands below. Use the dropdown to switch categories.',
                color=discord.Color.blurple(),
            )
            page.add_field(name='Commands', value='\n\n'.join(chunk), inline=False)
            page.set_footer(text=f'Page {len(pages) + 1}/{(len(field_texts) - 1) // COMMANDS_PER_FIELD + 1}')
            pages.append(page)

        category_pages[category] = pages

    return sorted_categories, category_pages


def build_command_help(ctx, cmd: commands.Command) -> discord.Embed:
    embed = discord.Embed(
        title=f'Help: {ctx.prefix}{cmd.qualified_name}',
        color=discord.Color.blurple(),
        description=get_command_description(cmd),
    )
    embed.add_field(name='Usage', value=format_command_usage(ctx, cmd), inline=False)
    if cmd.aliases:
        # also include abbreviations in the description for visibility
        abbrev_line = 'Abbreviations: ' + ', '.join(f'`{alias}`' for alias in cmd.aliases)
        embed.description = (embed.description or '') + '\n\n' + abbrev_line
        embed.add_field(name='Aliases', value=', '.join(f'`{alias}`' for alias in cmd.aliases), inline=False)
    category = resolve_category(cmd)
    embed.add_field(name='Category', value=category, inline=False)
    return embed


class HelpMenu(discord.ui.View):
    def __init__(self, ctx, categories: list[str], category_pages: dict[str, list[discord.Embed]]):
        super().__init__(timeout=180)
        self.ctx = ctx
        self.categories = categories
        self.category_pages = category_pages
        self.current_category_index = 0
        self.current_page_index = 0

        options = [discord.SelectOption(label=category, description=f'{len(category_pages[category])} page(s)') for category in categories]
        self.category_select = discord.ui.Select(
            placeholder='Choose a command category',
            options=options,
            custom_id='help_category_select',
            min_values=1,
            max_values=1,
        )
        self.category_select.callback = self.select_callback
        self.add_item(self.category_select)

    def current_embed(self) -> discord.Embed:
        category = self.categories[self.current_category_index]
        pages = self.category_pages[category]
        embed = pages[self.current_page_index]
        embed.colour = discord.Color.blurple()
        embed.set_footer(text=f'Category: {category} • Page {self.current_page_index + 1}/{len(pages)}')
        return embed

    async def update_message(self, interaction: discord.Interaction):
        await interaction.response.edit_message(embed=self.current_embed(), view=self)

    async def select_callback(self, interaction: discord.Interaction):
        selected = self.category_select.values[0]
        self.current_category_index = self.categories.index(selected)
        self.current_page_index = 0
        await self.update_message(interaction)

    @discord.ui.button(label='Previous', style=discord.ButtonStyle.secondary)
    async def previous(self, interaction: discord.Interaction, button: discord.ui.Button):
        category = self.categories[self.current_category_index]
        pages = self.category_pages[category]
        self.current_page_index = (self.current_page_index - 1) % len(pages)
        await self.update_message(interaction)

    @discord.ui.button(label='Next', style=discord.ButtonStyle.secondary)
    async def next(self, interaction: discord.Interaction, button: discord.ui.Button):
        category = self.categories[self.current_category_index]
        pages = self.category_pages[category]
        self.current_page_index = (self.current_page_index + 1) % len(pages)
        await self.update_message(interaction)

    @discord.ui.button(label='All Categories', style=discord.ButtonStyle.success)
    async def reset(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_category_index = 0
        self.current_page_index = 0
        await self.update_message(interaction)


async def send_help_response(source, bot, command: Optional[str] = None):
    is_interaction = isinstance(source, discord.Interaction)
    if command:
        prefix_cmd = bot.get_command(command)
        app_cmd = bot.tree.get_command(command) if hasattr(bot, 'tree') else None

        if prefix_cmd:
            embed = build_command_help(source if not is_interaction else source, prefix_cmd)
        elif app_cmd:
            embed = discord.Embed(
                title=f'Slash Help: /{app_cmd.name}',
                color=discord.Color.blurple(),
                description=app_cmd.description or 'No description available.',
            )
            embed.add_field(name='Usage', value=f'`/{app_cmd.name}`', inline=False)
        else:
            reply = f'No command named `{command}` found.'
            if is_interaction:
                await source.response.send_message(reply, ephemeral=True)
            else:
                await source.reply(reply)
            return

        if is_interaction:
            await source.response.send_message(embed=embed, ephemeral=True)
        else:
            await source.reply(embed=embed)
        return

    # Include top-level commands and their subcommands so grouped commands appear individually
    commands_list: list[commands.Command] = []
    for c in bot.commands:
        if c.hidden or not c.enabled:
            continue
        commands_list.append(c)
        # include subcommands (Group commands)
        for sub in getattr(c, 'commands', []):
            if sub.hidden or not sub.enabled:
                continue
            commands_list.append(sub)
    categories, category_pages = build_help_pages(source, commands_list)
    if not categories:
        reply = 'No commands are available.'
        if is_interaction:
            await source.response.send_message(reply, ephemeral=True)
        else:
            await source.reply(reply)
        return

    view = HelpMenu(source, categories, category_pages)
    if is_interaction:
        await source.response.send_message(embed=view.current_embed(), view=view, ephemeral=True)
    else:
        await source.reply(embed=view.current_embed(), view=view)


async def setup(bot: commands.Bot):
    @bot.command(name='help', description='Show bot help menu')
    async def help_cmd(ctx, *, command: str = None):
        await send_help_response(ctx, bot, command)

    @bot.tree.command(name='help', description='Show bot help')
    @app_commands.describe(command='Optional command to get help for')
    async def help_slash(interaction: discord.Interaction, command: Optional[str] = None):
        await send_help_response(interaction, bot, command)
