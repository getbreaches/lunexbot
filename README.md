# Discord Bot - Full Featured (Python)

A comprehensive Discord bot built with discord.py featuring ~800+ commands including moderation, economy, roles, games, fun, and advanced features.

## Features

### Core Commands
- **Utility**: `ping`, `help`, `invite`, `userinfo`, `serverinfo`, `avatar`, `permissions`, `botinfo`
- **Moderation**: `ban`, `kick`, `warn`, `mute`, `timeout`, `purge`, `slowmode`, and more
- **Economy**: `balance`, `give`, `daily`, `work`, `gamble`, `slots`, `roulette`, `dice`, `coinflip`, `rob`
- **Roles**: `role add/remove`, `autorole`, `reaction roles`, `button roles`, `roleinfo`
- **Fun**: 40+ action commands (`wiggle`, `happy`, `hug`, `dance`, `slap`, etc.), memes (`drake`, `pooh`), games
- **Games**: `8ball`, `choose`, `flip`, `roll`, `rps`, `blackjack`, and more

### Advanced Features
- **Confessions**: Anonymous confessions system
- **Tickets**: Support ticket system  
- **Welcome/Goodbye**: Customizable join/leave messages
- **Logging**: Server event logging
- **Antinuke**: Protection against server attacks (framework ready)
- **Antiraid**: Detection for raid patterns (framework ready)
- **Filters**: Word filtering and auto-moderation
- **Level System**: XP-based leveling with role rewards
- **Starboard**: Message pinning/voting system
- **Birthdays**: Birthday tracking and announcements
- **Auto-reactions**: Automatic emoji responses to keywords
- **Auto-responders**: Custom trigger-response messages

### API Integration (Mock/Framework)
- **Crypto**: Bitcoin, Ethereum, XRP, Solana, Monero prices
- **Weather**: Location-based weather lookups
- **Search**: Image search, reverse image search, screenshot capture
- **Translate**: Google Translate integration
- **Gaming**: Fortnite news, Minecraft info, Valorant lookup
- **Music**: Last.fm integration ready
- **Social**: Instagram, Twitter, TikTok, Reddit lookups

### Database
- **SQLite** for persistent data storage
- **Tables**: Economy, warnings, mutes, confessions, tickets, roles, XP, settings, and more
- Schema automatically initialized on first run

## Installation

### Requirements
- Python 3.10+
- pip package manager
- Discord Bot Token (from [Discord Developer Portal](https://discord.com/developers/applications))

### Setup Steps

1. **Clone or download this repository**

2. **Install dependencies**
```bash
python -m pip install -r requirements.txt
```

3. **Create `.env` file** (copy from `.env.example`):
```bash
cp .env.example .env
```

4. **Edit `.env` with your bot token**:
```
DISCORD_TOKEN=your_bot_token_here
PREFIX=!
DATABASE=bot/data/database.sqlite3
```

5. **Get your Bot Token**:
   - Go to [Discord Developer Portal](https://discord.com/developers/applications)
   - Create a new application
   - Go to "Bot" section and click "Add Bot"
   - Copy the token and paste it in `.env`

6. **Invite the bot to your server**:
   - Go to OAuth2 > URL Generator
   - Select scopes: `bot`, `applications.commands`
   - Select permissions: `administrator` (or fine-tune as needed)
   - Copy the generated URL and open it in your browser

## Running the Bot

### Basic Run
```bash
python -m bot.main
```

### With Logging
```bash
python -m bot.main 2>&1 | tee bot.log
```

### In Background (Linux/Mac)
```bash
nohup python -m bot.main > bot.log 2>&1 &
```

### On Windows with Task Scheduler
Create a `.bat` file:
```batch
@echo off
cd /d %~dp0
python -m bot.main
pause
```

## Command Categories

### Prefix Commands (use `!` or custom prefix)
- `!ping` - Check bot latency
- `!help` - List all commands
- `!balance` - Check your balance
- `!ban @user reason` - Ban a user
- `!gamble 100` - Gamble your coins
- `!slots 50` - Play slots
- `!roleinfo @role` - Get role info
- `!userinfo @user` - Get user info

### Slash Commands (use `/`)
All commands support slash commands too:
- `/ping`
- `/help`
- `/balance`
- `/ban user: @user reason: reason`
- And 800+ more!

## Configuration

### Server Settings
```
!settings modlog #logs - Set mod log channel
!settings prefix $ - Change prefix to $
!settings jail #jail - Set jail channel
```

### Autoroles
```
!autorole add @Role - Auto-assign role on join
!autorole list - List autoroles
!autorole clear - Clear all
```

### Economy
```
!balance - Check balance
!give @user 100 - Send coins
!work - Earn money
!gamble 50 - Gamble coins
!slots 25 - Play slots
!roulette red 100 - Play roulette
```

### Moderation
```
!ban @user reason - Ban user
!kick @user reason - Kick user
!warn @user reason - Warn user
!mute @user - Mute user
!timeout @user 1h - Timeout for 1 hour
!purge 50 - Delete 50 messages
```

### Roles
```
!role add @user @Role - Add role
!role remove @user @Role - Remove role
!role create MyRole - Create role
!autorole add @Role - Auto-assign on join
!reactionrole add message link emoji role - Reaction role
```

## Database

SQLite database with the following main tables:
- `economy` - User balances
- `warnings` - User warnings
- `mutes` - Muted users
- `confessions` - Anonymous confessions
- `tickets` - Support tickets
- `autoroles` - Auto-assign roles
- `reaction_roles` - Message reactions → roles
- `user_xp` - XP and levels
- `level_roles` - Level-based role rewards
- `filters` - Filtered words
- `autoreact` - Keyword auto-reactions
- `autoresponder` - Trigger-response messages

## Project Structure

```
discord-bot/
├── bot/
│   ├── main.py              # Bot entry point
│   ├── db.py                # Database initialization
│   ├── commands/
│   │   ├── loader.py        # Command registration
│   │   ├── utility.py       # Utility commands
│   │   ├── moderation.py    # Moderation commands
│   │   ├── economy.py       # Economy & gambling
│   │   ├── roles.py         # Role management
│   │   ├── fun.py           # Fun & action commands
│   │   ├── confessions_tickets.py  # Confessions, tickets, logging
│   │   ├── advanced.py      # Antinuke, antiraid, filters
│   │   ├── api_commands.py  # External API commands
│   │   ├── level_misc.py    # Leveling, starboard, misc
│   │   └── stubs.py         # Stub commands
│   ├── data/
│   │   └── database.sqlite3 # SQLite database
│   └── commands_list.txt    # All command names
├── .env                     # Configuration (create from .env.example)
├── .env.example             # Template
├── requirements.txt         # Dependencies
└── README.md               # This file
```

## Adding New Commands

1. Create a new file in `bot/commands/` (e.g., `mycommand.py`)
2. Implement the command:

```python
from discord.ext import commands
from discord import app_commands
import discord

async def setup(bot: commands.HybridBot):
    @bot.hybrid_command(name='mycommand', description='My command')
    @app_commands.describe(arg='Argument')
    async def mycommand(ctx, arg: str):
        await ctx.send(f'You said: {arg}')
```

3. The loader will automatically load it on startup

## Troubleshooting

### Bot not responding
- Check bot token in `.env`
- Verify bot has permissions in the server
- Check `Intents` are enabled in Discord Developer Portal

### Commands not showing up
- Restart the bot to sync slash commands
- Wait a few minutes for Discord to update
- Use `!help` to list prefix commands

### Database errors
- Delete `bot/data/database.sqlite3` to reset
- Check file permissions on database
- Ensure `bot/data/` directory exists

### Permission errors
- Grant bot `Administrator` permission or specific permissions needed
- Check role hierarchy (bot role must be above target role)

## Contributing

To extend functionality:
1. Add new command modules in `bot/commands/`
2. Implement handlers with `@bot.hybrid_command()`
3. Add database tables in `bot/db.py` if needed
4. Restart bot to load changes

## Legal

- Follow Discord Terms of Service
- Get proper permissions before accessing user data
- Respect privacy of server members
- Don't use the bot for abuse or spam

## Support

- Discord.py docs: https://discordpy.readthedocs.io/
- Discord Developer Portal: https://discord.com/developers/applications
- Source code: Check `bot/commands/` for examples

## License

Use and modify as needed. No warranty provided.

---

**Last Updated**: 2026-06-10  
**Python Version**: 3.10+  
**discord.py Version**: 2.3.0+