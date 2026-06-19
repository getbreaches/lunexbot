from discord.ext import commands
from discord import app_commands
import discord
import aiosqlite
import os
import random
from datetime import datetime, timedelta

DB_PATH = os.getenv('DATABASE', 'bot/data/database.sqlite3')

async def get_balance(user_id: int, guild_id: int = None) -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute('SELECT balance FROM economy WHERE user_id=?', (user_id,))
        row = await cur.fetchone()
        return row[0] if row else 0

async def add_balance(user_id: int, amount: int, guild_id: int = None, transaction_type: str = None, reason: str = None):
    """Add/remove balance and optionally log the transaction."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute('INSERT OR IGNORE INTO economy(user_id, balance) VALUES(?,0)', (user_id,))
        await db.execute('UPDATE economy SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
        
        # Log transaction if type is provided
        if transaction_type and guild_id:
            await db.execute(
                'INSERT INTO economy_transactions(guild_id, user_id, transaction_type, amount, reason) VALUES(?,?,?,?,?)',
                (guild_id, user_id, transaction_type, amount, reason or 'No reason')
            )
        await db.commit()

async def setup(bot: commands.Bot):
    """Economy commands: balance, give, gamble, slots, roulette, work, rob, etc."""
    
    @bot.command(name='balance')
    async def balance(ctx, user: discord.User = None):
        user = user or ctx.author
        bal = await get_balance(user.id)
        await ctx.send(f'{user.mention} balance: {bal} coins')

    @bot.command(name='set_balance')
    async def set_balance(ctx, user: discord.User, amount: int):
        # Owner-only command
        owner_id = 1315159331087585301
        if ctx.author.id != owner_id:
            await ctx.send('Only the bot owner can use this command')
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR IGNORE INTO economy(user_id, balance) VALUES(?,0)', (user.id,))
            await db.execute('UPDATE economy SET balance = ? WHERE user_id = ?', (int(amount), user.id))
            await db.commit()
        await ctx.send(f"Set balance for {user.mention} to {int(amount)} coins")
    
    @bot.tree.command(name='balance', description='Check your balance')
    @app_commands.describe(user='User to check (optional)')
    async def balance_slash(interaction: discord.Interaction, user: discord.User = None):
        user = user or interaction.user
        bal = await get_balance(user.id)
        await interaction.response.send_message(f'{user.mention} balance: {bal} coins')

    @bot.tree.command(name='set_balance', description='Set a user balance (owner only)')
    @app_commands.describe(user='Target user', amount='New balance')
    async def set_balance_slash(interaction: discord.Interaction, user: discord.User, amount: int):
        owner_id = 1315159331087585301
        if interaction.user.id != owner_id:
            await interaction.response.send_message('Only the bot owner can use this command', ephemeral=True)
            return
        async with aiosqlite.connect(DB_PATH) as db:
            await db.execute('INSERT OR IGNORE INTO economy(user_id, balance) VALUES(?,0)', (user.id,))
            await db.execute('UPDATE economy SET balance = ? WHERE user_id = ?', (int(amount), user.id))
            await db.commit()
        await interaction.response.send_message(f'Set balance for {user.mention} to {int(amount)} coins')
    
    @bot.command(name='give')
    async def give(ctx, member: discord.Member, amount: int):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        sender_bal = await get_balance(ctx.author.id)
        if sender_bal < amount:
            await ctx.send('Not enough balance')
            return
        await add_balance(ctx.author.id, -amount, ctx.guild.id, 'transfer', f'Sent to {member.name}')
        await add_balance(member.id, amount, ctx.guild.id, 'transfer', f'Received from {ctx.author.name}')
        await ctx.send(f'Gave {amount} coins to {member.mention}')
    
    @bot.tree.command(name='give', description='Give money to someone')
    @app_commands.describe(member='Member to give to', amount='Amount to give')
    async def give_slash(interaction: discord.Interaction, member: discord.Member, amount: int):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        sender_bal = await get_balance(interaction.user.id)
        if sender_bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        await add_balance(interaction.user.id, -amount, interaction.guild.id, 'transfer', f'Sent to {member.name}')
        await add_balance(member.id, amount, interaction.guild.id, 'transfer', f'Received from {interaction.user.name}')
        await interaction.response.send_message(f'Gave {amount} coins to {member.mention}')
    
    @bot.command(name='transfer')
    async def transfer(ctx, user: discord.User, amount: int):
        if not isinstance(user, discord.Member):
            member = ctx.guild.get_member(user.id)
            if not member:
                await ctx.send('User is not a member of this server')
                return
        else:
            member = user
        await give(ctx, member, amount)
    
    @bot.tree.command(name='transfer', description='Transfer money to someone')
    @app_commands.describe(user='User to transfer to', amount='Amount to transfer')
    async def transfer_slash(interaction: discord.Interaction, user: discord.User, amount: int):
        if not isinstance(user, discord.Member):
            member = interaction.guild.get_member(user.id)
            if not member:
                await interaction.response.send_message('User is not a member of this server')
                return
        else:
            member = user
        await give_slash(interaction, member, amount)
    
    @bot.command(name='daily')
    async def daily(ctx):
        await add_balance(ctx.author.id, 100, ctx.guild.id, 'daily', 'Daily reward claimed')
        await ctx.send(f'Claimed daily reward! +100 coins')
    
    @bot.tree.command(name='daily', description='Claim daily reward')
    async def daily_slash(interaction: discord.Interaction):
        await add_balance(interaction.user.id, 100, interaction.guild.id, 'daily', 'Daily reward claimed')
        await interaction.response.send_message(f'Claimed daily reward! +100 coins')
    
    @bot.command(name='work')
    @commands.cooldown(1, 1800, commands.BucketType.user)
    async def work(ctx, job: str = None):
        earnings = random.randint(50, 200)
        await add_balance(ctx.author.id, earnings, ctx.guild.id, 'work', f'Work income')
        await ctx.send(f'You worked and earned {earnings} coins!')
    
    @bot.tree.command(name='work', description='Work to earn money')
    @app_commands.describe(job='Job type (optional)')
    async def work_slash(interaction: discord.Interaction, job: str = None):
        earnings = random.randint(50, 200)
        await add_balance(interaction.user.id, earnings, interaction.guild.id, 'work', f'Work income')
        await interaction.response.send_message(f'You worked and earned {earnings} coins!')
    
    @bot.command(name='gamble')
    async def gamble(ctx, amount: int):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        if random.random() > 0.5:
            await add_balance(ctx.author.id, amount, ctx.guild.id, 'gamble_win', f'Won {amount} coins')
            await ctx.send(f'You won! +{amount} coins')
        else:
            await add_balance(ctx.author.id, -amount, ctx.guild.id, 'gamble_loss', f'Lost {amount} coins')
            await ctx.send(f'You lost! -{amount} coins')
    
    @bot.tree.command(name='gamble', description='Gamble your money')
    @app_commands.describe(amount='Amount to gamble')
    async def gamble_slash(interaction: discord.Interaction, amount: int):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        if random.random() > 0.5:
            await add_balance(interaction.user.id, amount, interaction.guild.id, 'gamble_win', f'Won {amount} coins')
            await interaction.response.send_message(f'You won! +{amount} coins')
        else:
            await add_balance(interaction.user.id, -amount, interaction.guild.id, 'gamble_loss', f'Lost {amount} coins')
            await interaction.response.send_message(f'You lost! -{amount} coins')
    
    @bot.command(name='slots')
    async def slots(ctx, amount: int = 10):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        
        symbols = ['🍎', '🍊', '🍋', '🍌', '🍇']
        roll = [random.choice(symbols) for _ in range(3)]
        result = ' '.join(roll)
        
        if roll[0] == roll[1] == roll[2]:
            winnings = amount * 5
            await add_balance(ctx.author.id, winnings, ctx.guild.id, 'slots_win', f'Slots jackpot!')
            await ctx.send(f'{result}\nJackpot! You won {winnings} coins!')
        elif roll[0] == roll[1] or roll[1] == roll[2]:
            winnings = amount * 2
            await add_balance(ctx.author.id, winnings, ctx.guild.id, 'slots_win', f'Slots win')
            await ctx.send(f'{result}\nYou won {winnings} coins!')
        else:
            await add_balance(ctx.author.id, -amount, ctx.guild.id, 'slots_loss', f'Slots loss')
            await ctx.send(f'{result}\nYou lost {amount} coins')
    
    @bot.tree.command(name='slots', description='Play slots')
    @app_commands.describe(amount='Amount to bet (default 10)')
    async def slots_slash(interaction: discord.Interaction, amount: int = 10):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        
        symbols = ['🍎', '🍊', '🍋', '🍌', '🍇']
        roll = [random.choice(symbols) for _ in range(3)]
        result = ' '.join(roll)
        
        if roll[0] == roll[1] == roll[2]:
            winnings = amount * 5
            await add_balance(interaction.user.id, winnings, interaction.guild.id, 'slots_win', f'Slots jackpot!')
            await interaction.response.send_message(f'{result}\nJackpot! You won {winnings} coins!')
        elif roll[0] == roll[1] or roll[1] == roll[2]:
            winnings = amount * 2
            await add_balance(interaction.user.id, winnings, interaction.guild.id, 'slots_win', f'Slots win')
            await interaction.response.send_message(f'{result}\nYou won {winnings} coins!')
        else:
            await add_balance(interaction.user.id, -amount, interaction.guild.id, 'slots_loss', f'Slots loss')
            await interaction.response.send_message(f'{result}\nYou lost {amount} coins')
    
    @bot.command(name='roulette')
    async def roulette(ctx, bet_type: str, amount: int = 10):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        
        spin = random.randint(0, 36)
        is_red = spin in [1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]
        is_black = spin in [2,4,6,8,10,11,13,15,17,20,22,24,26,28,29,31,33,35]
        is_even = spin % 2 == 0
        is_odd = spin % 2 == 1
        
        won = False
        if bet_type == 'red' and is_red:
            won = True
        elif bet_type == 'black' and is_black:
            won = True
        elif bet_type == 'green' and spin == 0:
            won = True
        elif bet_type == 'odd' and is_odd:
            won = True
        elif bet_type == 'even' and is_even:
            won = True
        
        if won:
            winnings = amount * 2
            await add_balance(ctx.author.id, winnings, ctx.guild.id, 'roulette_win', f'Roulette spin: {spin}')
            await ctx.send(f'🎰 Spin: {spin}\nYou won {winnings} coins!')
        else:
            await add_balance(ctx.author.id, -amount, ctx.guild.id, 'roulette_loss', f'Roulette spin: {spin}')
            await ctx.send(f'🎰 Spin: {spin}\nYou lost {amount} coins')
    
    @bot.tree.command(name='roulette', description='Play roulette')
    @app_commands.describe(bet_type='red/black/green/odd/even', amount='Amount to bet (default 10)')
    async def roulette_slash(interaction: discord.Interaction, bet_type: str, amount: int = 10):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        
        spin = random.randint(0, 36)
        is_red = spin in [1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]
        is_black = spin in [2,4,6,8,10,11,13,15,17,20,22,24,26,28,29,31,33,35]
        is_even = spin % 2 == 0
        is_odd = spin % 2 == 1
        
        won = False
        if bet_type == 'red' and is_red:
            won = True
        elif bet_type == 'black' and is_black:
            won = True
        elif bet_type == 'green' and spin == 0:
            won = True
        elif bet_type == 'odd' and is_odd:
            won = True
        elif bet_type == 'even' and is_even:
            won = True
        
        if won:
            winnings = amount * 2
            await add_balance(interaction.user.id, winnings, interaction.guild.id, 'roulette_win', f'Roulette spin: {spin}')
            await interaction.response.send_message(f'🎰 Spin: {spin}\nYou won {winnings} coins!')
        else:
            await add_balance(interaction.user.id, -amount, interaction.guild.id, 'roulette_loss', f'Roulette spin: {spin}')
            await interaction.response.send_message(f'🎰 Spin: {spin}\nYou lost {amount} coins')
    
    @bot.command(name='dice')
    async def dice(ctx, amount: int = 10):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        
        player_roll = random.randint(1, 6)
        bot_roll = random.randint(1, 6)
        
        if player_roll > bot_roll:
            await add_balance(ctx.author.id, amount, ctx.guild.id, 'dice_win', f'Rolled {player_roll} vs {bot_roll}')
            await ctx.send(f'You rolled {player_roll}, bot rolled {bot_roll}. You won {amount} coins!')
        elif bot_roll > player_roll:
            await add_balance(ctx.author.id, -amount, ctx.guild.id, 'dice_loss', f'Rolled {player_roll} vs {bot_roll}')
            await ctx.send(f'You rolled {player_roll}, bot rolled {bot_roll}. You lost {amount} coins')
        else:
            await ctx.send(f'You rolled {player_roll}, bot rolled {bot_roll}. It\'s a tie!')
    
    @bot.tree.command(name='dice', description='Roll dice')
    @app_commands.describe(amount='Amount to bet (default 10)')
    async def dice_slash(interaction: discord.Interaction, amount: int = 10):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        
        player_roll = random.randint(1, 6)
        bot_roll = random.randint(1, 6)
        
        if player_roll > bot_roll:
            await add_balance(interaction.user.id, amount, interaction.guild.id, 'dice_win', f'Rolled {player_roll} vs {bot_roll}')
            await interaction.response.send_message(f'You rolled {player_roll}, bot rolled {bot_roll}. You won {amount} coins!')
        elif bot_roll > player_roll:
            await add_balance(interaction.user.id, -amount, interaction.guild.id, 'dice_loss', f'Rolled {player_roll} vs {bot_roll}')
            await interaction.response.send_message(f'You rolled {player_roll}, bot rolled {bot_roll}. You lost {amount} coins')
        else:
            await interaction.response.send_message(f'You rolled {player_roll}, bot rolled {bot_roll}. It\'s a tie!')
    
    @bot.command(name='coinflip')
    async def coinflip(ctx, side: str, amount: int = 10):
        if amount <= 0:
            await ctx.send('Amount must be positive')
            return
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        if side not in ['heads', 'tails']:
            await ctx.send('Choose heads or tails')
            return
        
        result = random.choice(['heads', 'tails'])
        if result == side:
            await add_balance(ctx.author.id, amount, ctx.guild.id, 'coinflip_win', f'Coinflip {result}')
            await ctx.send(f'🪙 Result: {result}\nYou won {amount} coins!')
        else:
            await add_balance(ctx.author.id, -amount, ctx.guild.id, 'coinflip_loss', f'Coinflip {result}')
            await ctx.send(f'🪙 Result: {result}\nYou lost {amount} coins')
    
    @bot.tree.command(name='coinflip', description='Flip a coin and bet')
    @app_commands.describe(side='heads or tails', amount='Amount to bet (default 10)')
    async def coinflip_slash(interaction: discord.Interaction, side: str, amount: int = 10):
        if amount <= 0:
            await interaction.response.send_message('Amount must be positive')
            return
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        if side not in ['heads', 'tails']:
            await interaction.response.send_message('Choose heads or tails')
            return
        
        result = random.choice(['heads', 'tails'])
        if result == side:
            await add_balance(interaction.user.id, amount, interaction.guild.id, 'coinflip_win', f'Coinflip {result}')
            await interaction.response.send_message(f'🪙 Result: {result}\nYou won {amount} coins!')
        else:
            await add_balance(interaction.user.id, -amount, interaction.guild.id, 'coinflip_loss', f'Coinflip {result}')
            await interaction.response.send_message(f'🪙 Result: {result}\nYou lost {amount} coins')
    
    @bot.command(name='rob')
    async def rob(ctx, user: discord.User):
        if user == ctx.author:
            await ctx.send('Cannot rob yourself')
            return
        victim_bal = await get_balance(user.id)
        if victim_bal == 0:
            await ctx.send(f'{user.mention} has no coins')
            return
        
        amount = random.randint(1, min(100, victim_bal))
        if random.random() > 0.5:
            await add_balance(ctx.author.id, amount, ctx.guild.id, 'rob_success', f'Robbed {user.name}')
            await add_balance(user.id, -amount, ctx.guild.id, 'rob_victim', f'Robbed by {ctx.author.name}')
            await ctx.send(f'Successfully robbed {user.mention} of {amount} coins!')
        else:
            await ctx.send(f'Failed to rob {user.mention}')
    
    @bot.tree.command(name='rob', description='Rob another user')
    @app_commands.describe(user='User to rob')
    async def rob_slash(interaction: discord.Interaction, user: discord.User):
        if user == interaction.user:
            await interaction.response.send_message('Cannot rob yourself')
            return
        victim_bal = await get_balance(user.id)
        if victim_bal == 0:
            await interaction.response.send_message(f'{user.mention} has no coins')
            return
        
        amount = random.randint(1, min(100, victim_bal))
        if random.random() > 0.5:
            await add_balance(interaction.user.id, amount, interaction.guild.id, 'rob_success', f'Robbed {user.name}')
            await add_balance(user.id, -amount, interaction.guild.id, 'rob_victim', f'Robbed by {interaction.user.name}')
            await interaction.response.send_message(f'Successfully robbed {user.mention} of {amount} coins!')
        else:
            await interaction.response.send_message(f'Failed to rob {user.mention}')
    
    @bot.command(name='blackjack')
    async def blackjack(ctx, amount: int = 10):
        await ctx.send(f'Blackjack game for {amount} coins (not fully implemented yet)')
    
    @bot.tree.command(name='blackjack', description='Play blackjack')
    @app_commands.describe(amount='Bet amount (default 10)')
    async def blackjack_slash(interaction: discord.Interaction, amount: int = 10):
        await interaction.response.send_message(f'Blackjack game for {amount} coins (not fully implemented yet)')
    
    @bot.command(name='deposit')
    async def deposit(ctx, amount: int):
        bal = await get_balance(ctx.author.id)
        if bal < amount:
            await ctx.send('Not enough balance')
            return
        await ctx.send(f'Deposited {amount} coins')
    
    @bot.tree.command(name='deposit', description='Deposit to bank')
    @app_commands.describe(amount='Amount to deposit')
    async def deposit_slash(interaction: discord.Interaction, amount: int):
        bal = await get_balance(interaction.user.id)
        if bal < amount:
            await interaction.response.send_message('Not enough balance')
            return
        await interaction.response.send_message(f'Deposited {amount} coins')
    
    @bot.command(name='withdraw')
    async def withdraw(ctx, amount: int):
        await ctx.send(f'Withdrew {amount} coins')
    
    @bot.tree.command(name='withdraw', description='Withdraw from bank')
    @app_commands.describe(amount='Amount to withdraw')
    async def withdraw_slash(interaction: discord.Interaction, amount: int):
        await interaction.response.send_message(f'Withdrew {amount} coins')
    
    @bot.command(name='transactions')
    async def transactions(ctx, user: discord.User = None):
        user = user or ctx.author
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT transaction_type, amount, reason, timestamp FROM economy_transactions WHERE user_id=? ORDER BY timestamp DESC LIMIT 10',
                (user.id,)
            )
            rows = await cur.fetchall()
        
        if not rows:
            await ctx.send(f'No transactions for {user.mention}')
        else:
            embed = discord.Embed(title=f'Transactions: {user.name}', color=discord.Color.gold())
            for i, (txn_type, amount, reason, timestamp) in enumerate(rows[:10], 1):
                embed.add_field(
                    name=f'{i}. {txn_type}',
                    value=f'**{amount:+}** coins - {reason}\n{timestamp}',
                    inline=False
                )
            await ctx.send(embed=embed)
    
    @bot.tree.command(name='transactions', description='View your transaction history')
    @app_commands.describe(user='User to check (optional)')
    async def transactions_slash(interaction: discord.Interaction, user: discord.User = None):
        user = user or interaction.user
        async with aiosqlite.connect(DB_PATH) as db:
            cur = await db.execute(
                'SELECT transaction_type, amount, reason, timestamp FROM economy_transactions WHERE user_id=? ORDER BY timestamp DESC LIMIT 10',
                (user.id,)
            )
            rows = await cur.fetchall()
        
        if not rows:
            await interaction.response.send_message(f'No transactions for {user.mention}')
        else:
            embed = discord.Embed(title=f'Transactions: {user.name}', color=discord.Color.gold())
            for i, (txn_type, amount, reason, timestamp) in enumerate(rows[:10], 1):
                embed.add_field(
                    name=f'{i}. {txn_type}',
                    value=f'**{amount:+}** coins - {reason}\n{timestamp}',
                    inline=False
                )
            await interaction.response.send_message(embed=embed)
