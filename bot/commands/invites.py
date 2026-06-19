from discord.ext import commands
import discord
import aiosqlite
import os
import logging

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def _ensure_table():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('''
            CREATE TABLE IF NOT EXISTS guild_invites (
                guild_id INTEGER,
                user_id INTEGER,
                invites INTEGER DEFAULT 0,
                bonus INTEGER DEFAULT 0,
                fake INTEGER DEFAULT 0,
                PRIMARY KEY(guild_id, user_id)
            )
        ''')
        await db.execute('''
            CREATE TABLE IF NOT EXISTS invite_joins (
                guild_id INTEGER,
                joined_id INTEGER,
                inviter_id INTEGER,
                PRIMARY KEY(guild_id, joined_id)
            )
        ''')
        await db.commit()

async def _get_row(db, guild_id: int, user_id: int):
    cur = await db.execute('SELECT invites, bonus, fake FROM guild_invites WHERE guild_id=? AND user_id=?', (guild_id, user_id))
    row = await cur.fetchone()
    return row

async def _upsert(db, guild_id: int, user_id: int, invites: int, bonus: int, fake: int):
    await db.execute('INSERT OR REPLACE INTO guild_invites(guild_id, user_id, invites, bonus, fake) VALUES(?,?,?,?,?)', (guild_id, user_id, invites, bonus, fake))


def _get_total(invites: int, bonus: int, fake: int) -> int:
    return max(0, (invites or 0) + (bonus or 0) - (fake or 0))


async def setup(bot: commands.Bot):
    await _ensure_table()

    slash_enabled = os.getenv('ENABLE_SLASH_COMMANDS') == '1'
    maybe_slash = bot.tree.command if slash_enabled else (lambda *args, **kwargs: lambda fn: fn)

    def _is_admin(ctx):
        if isinstance(ctx, discord.Interaction):
            perm = ctx.user.guild_permissions
        else:
            perm = ctx.author.guild_permissions
        return perm.manage_guild or perm.administrator

    @bot.command(name='addinvites')
    async def addinvites(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            invites += amount
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Added {amount} invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='addinvites', description='Add invites to a user')
    async def addinvites_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            invites += amount
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Added {amount} invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='removeinvites')
    async def removeinvites(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            invites = max(0, invites - amount)
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Removed {amount} invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='removeinvites', description='Remove invites from a user')
    async def removeinvites_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            invites = max(0, invites - amount)
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Removed {amount} invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='addbonus')
    async def addbonus(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            bonus += amount
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Added {amount} bonus invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='addbonus', description='Add bonus invites to a user')
    async def addbonus_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            bonus += amount
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Added {amount} bonus invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='removebonus')
    async def removebonus(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            bonus = max(0, bonus - amount)
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Removed {amount} bonus invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='removebonus', description='Remove bonus invites from a user')
    async def removebonus_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            bonus = max(0, bonus - amount)
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Removed {amount} bonus invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='addfakeinvites')
    async def addfakeinvites(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            fake += amount
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Added {amount} fake invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='addfakeinvites', description='Add fake invites to a user')
    async def addfakeinvites_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            fake += amount
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Added {amount} fake invites to {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='removefakeinvites')
    async def removefakeinvites(ctx, member: discord.Member, amount: int):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            fake = max(0, fake - amount)
            await _upsert(db, ctx.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'Removed {amount} fake invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='removefakeinvites', description='Remove fake invites from a user')
    async def removefakeinvites_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
            fake = max(0, fake - amount)
            await _upsert(db, interaction.guild.id, member.id, invites, bonus, fake)
            await db.commit()
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'Removed {amount} fake invites from {member.mention}. Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @bot.command(name='resetinvites')
    async def resetinvites(ctx, member: discord.Member = None):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            if member is None:
                # reset all for guild
                await db.execute('DELETE FROM guild_invites WHERE guild_id=?', (ctx.guild.id,))
                await db.commit()
                await ctx.send('Reset all invites for this server.')
                return
            await _upsert(db, ctx.guild.id, member.id, 0, 0, 0)
            await db.commit()
        await ctx.send(f'Reset invites for {member.mention}.')

    @maybe_slash(name='resetinvites', description='Reset invites for a user or the whole server')
    async def resetinvites_slash(interaction: discord.Interaction, member: discord.Member = None):
        if not _is_admin(interaction):
            await interaction.response.send_message('You do not have permission to use this command.', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            if member is None:
                await db.execute('DELETE FROM guild_invites WHERE guild_id=?', (interaction.guild.id,))
                await db.commit()
                await interaction.response.send_message('Reset all invites for this server.')
                return
            await _upsert(db, interaction.guild.id, member.id, 0, 0, 0)
            await db.commit()
        await interaction.response.send_message(f'Reset invites for {member.mention}.')

    # expose a quick lookup command
    @bot.command(name='invites')
    async def invites_cmd(ctx, member: discord.Member = None):
        member = member or ctx.author
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, ctx.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
        total = _get_total(invites, bonus, fake)
        await ctx.send(f'{member.mention} — Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    @maybe_slash(name='invites', description='View a user\'s invite totals')
    async def invites_slash(interaction: discord.Interaction, member: discord.Member = None):
        member = member or interaction.user
        async with aiosqlite.connect(DB_PATH) as db:
            row = await _get_row(db, interaction.guild.id, member.id)
            if row:
                invites, bonus, fake = row
            else:
                invites = bonus = fake = 0
        total = _get_total(invites, bonus, fake)
        await interaction.response.send_message(f'{member.mention} — Invites: {invites} | Bonus: {bonus} | Fake: {fake} | Total: {total}')

    # build invite cache and listen for invite events so we can attribute joins
    bot.invite_uses = {}

    async def _populate_invite_cache():
        for guild in list(bot.guilds):
            try:
                invites = await guild.invites()
                bot.invite_uses[guild.id] = {inv.code: inv.uses for inv in invites}
            except Exception:
                bot.invite_uses[guild.id] = {}

    async def _on_ready():
        await _populate_invite_cache()

    async def _on_invite_create(invite: discord.Invite):
        bot.invite_uses.setdefault(invite.guild.id, {})[invite.code] = invite.uses

    async def _on_invite_delete(invite: discord.Invite):
        bot.invite_uses.setdefault(invite.guild.id, {}).pop(invite.code, None)

    async def _on_member_join(member: discord.Member):
        # try to determine which invite was used by comparing invite uses
        try:
            guild = member.guild
            new_invites = {}
            try:
                invites = await guild.invites()
                new_invites = {inv.code: inv.uses for inv in invites}
            except Exception:
                return

            old = bot.invite_uses.get(guild.id, {})
            used_inviter = None
            for code, uses in new_invites.items():
                if old.get(code, 0) < uses:
                    # find inviter object
                    for inv in invites:
                        if inv.code == code:
                            used_inviter = inv.inviter
                            break
                    break

            # update cache
            bot.invite_uses[guild.id] = new_invites

            if used_inviter is None:
                return

            # increment inviter's invites in DB
            async with aiosqlite.connect(DB_PATH) as db:
                row = await _get_row(db, guild.id, used_inviter.id)
                if row:
                    invites_c, bonus, fake = row
                else:
                    invites_c = bonus = fake = 0
                invites_c += 1
                await _upsert(db, guild.id, used_inviter.id, invites_c, bonus, fake)
                await db.commit()
                # record mapping so we can mark fake invites if the member leaves
                try:
                    await db.execute('INSERT OR REPLACE INTO invite_joins (guild_id, joined_id, inviter_id) VALUES (?, ?, ?)', (guild.id, member.id, used_inviter.id))
                    await db.commit()
                except Exception:
                    pass
        except Exception:
            return

    async def _on_member_remove(member: discord.Member):
        try:
            guild = member.guild
            async with aiosqlite.connect(DB_PATH) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute('SELECT inviter_id FROM invite_joins WHERE guild_id=? AND joined_id=?', (guild.id, member.id))
                row = await cur.fetchone()
                if not row:
                    return
                inviter_id = row[0]
                # remove mapping
                try:
                    await db.execute('DELETE FROM invite_joins WHERE guild_id=? AND joined_id=?', (guild.id, member.id))
                except Exception:
                    pass

                # decrement inviter's invites and increment fake
                r = await _get_row(db, guild.id, inviter_id)
                if r:
                    invites_c, bonus, fake = r
                else:
                    invites_c = bonus = fake = 0
                invites_c = max(0, (invites_c or 0) - 1)
                fake = (fake or 0) + 1
                await _upsert(db, guild.id, inviter_id, invites_c, bonus, fake)
                await db.commit()
        except Exception:
            return

    async def _auto_fix_fake_invites() -> dict:
        """Automatically detect and fix inflated fake counts from miscalculation.
        
        If a user has real invites but fake count makes their total 0 or negative, reset fake to 0.
        Returns mapping of {guild_id: count_fixed}
        """
        fixed = {}
        async with aiosqlite.connect(DB_PATH) as db:
            for guild in list(bot.guilds):
                try:
                    guild_fixed = 0
                    cur = await db.execute('SELECT user_id, invites, bonus, fake FROM guild_invites WHERE guild_id=?', (guild.id,))
                    rows = await cur.fetchall()
                    for row in rows:
                        user_id = row[0]
                        invites_c = row[1] or 0
                        bonus = row[2] or 0
                        fake = row[3] or 0
                        total = _get_total(invites_c, bonus, fake)
                        # If they have real invites but total is 0 or negative due to fake, reset fake
                        if (invites_c + bonus) > 0 and total <= 0 and fake > 0:
                            logging.info('Auto-fix: guild=%s user=%s had invites=%s bonus=%s fake=%s, resetting fake to 0', guild.id, user_id, invites_c, bonus, fake)
                            await _upsert(db, guild.id, user_id, invites_c, bonus, 0)
                            guild_fixed += 1
                    if guild_fixed > 0:
                        await db.commit()
                        fixed[guild.id] = guild_fixed
                except Exception:
                    continue
        return fixed

    @bot.command(name='reconcileinvites')
    async def reconcileinvites_cmd(ctx):
        if not _is_admin(ctx):
            await ctx.send('You do not have permission to use this command.')
            return
        msg = await ctx.send('Fixing inflated fake invite counts...')
        fixed = await _auto_fix_fake_invites()
        count = fixed.get(ctx.guild.id, 0)
        await msg.edit(content=f'Fixed {count} users in this guild. Fake invites that were blocking totals have been reset.')

    bot.add_listener(_on_ready, 'on_ready')
    bot.add_listener(_on_invite_create, 'on_invite_create')
    bot.add_listener(_on_invite_delete, 'on_invite_delete')
    bot.add_listener(_on_member_join, 'on_member_join')
    bot.add_listener(_on_member_remove, 'on_member_remove')
    # Populate cache now so we don't miss joins when setup runs during on_ready
    try:
        await _populate_invite_cache()
        # Auto-fix any inflated fake counts from miscalculation
        fixed = await _auto_fix_fake_invites()
        if fixed:
            logging.info('Invite auto-fix on startup: %s', fixed)
    except Exception:
        pass
