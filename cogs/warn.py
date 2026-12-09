import discord
from discord import app_commands
from discord.utils import format_dt
from discord.ext import commands

import re
from datetime import datetime, timedelta

from utils.helpers import check_staff_target, is_staff, check_top_role_target, post_action_log, DurationTransformer, handle_honeypot_action, get_user_warning_count, get_guild_id_from_warn_id, get_all_user_warnings, is_guild_invite_whitelisted, handle_warn_automated_action, get_latest_user_warning, does_warn_exist, safe_message_delete, generate_appeal_embed, send_dm_message
from utils.enums import ActionType, LogChannelType
from utils.channels import get_log_channel, get_honeypot_channel
import utils.database as database
class Warn(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.describe(user="The user to warn", reason="The reason to warn the user", skip_action="If the automated action that the warn should apply should be skipped")
    @app_commands.command(name="warn", description="Warn a user. Notifys them via DMs (if possible)")
    async def warn_member_command(self, interaction: discord.Interaction, user: discord.User, reason: str, skip_action: bool = False):
        if await check_top_role_target(interaction=interaction, author=interaction.user, target=user) or await check_staff_target(interaction, user):
            return
        await interaction.response.defer()
        result = await database.execute(query="INSERT INTO warnings (user_id, issuer_id, reason, guild_id) VALUES (?, ?, ?, ?)", parameters=(user.id, interaction.user.id, reason, interaction.guild.id))
        # todo: explain what each warn does
        if isinstance(user, discord.Member):
            information_embed = discord.Embed(
                title=f"You were warned in {interaction.guild.name}.",
                description=f"Reason: {reason}",
                color=discord.Color.red()
            )
            appeals_embed = await generate_appeal_embed(guild_id=interaction.guild.id)
            await send_dm_message(member=user, guild=interaction.guild, embeds=[information_embed, appeals_embed])
        warn_count = await get_user_warning_count(user_id=user.id, guild_id=interaction.guild.id)
        if not skip_action:
            await handle_warn_automated_action(guild=interaction.guild, user=user, warn_count=warn_count)
        await interaction.followup.send(f"{user.mention} ({user.id}) warned. They have been warned {warn_count} times.")
        warn_id = (await get_latest_user_warning(user_id=user.id, guild_id=interaction.guild.id))[0]
        await post_action_log(target=user, action=ActionType.Warn, channel=await get_log_channel(guild=interaction.guild, log_channel_type=LogChannelType.ModLogs), color=discord.Color.orange(), author=interaction.user, reason=f"{reason} (**Warn #{warn_count} | ID {warn_id}**)")

    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.describe(warn_id="The ID of the warn to remove, you can get this via using /warn-list on a user.", reason="Reason for removing the warn")
    @app_commands.command(name="warn-remove", description="Remove a warn from a user")
    async def warn_remove_command(self, interaction: discord.Interaction, warn_id: int, reason: str):
        if not await does_warn_exist(warn_id=warn_id):
            raise ValueError(f"Warn {warn_id} does not exist.")
        warn_guild_id = await get_guild_id_from_warn_id(warn_id=warn_id)
        if warn_guild_id != interaction.guild.id:
            raise ValueError("This warn does not belong to this server.")
        await database.execute(query="DELETE FROM warnings WHERE warn_id = ?", parameters=(warn_id,))
        await interaction.response.send_message(f"Successfully removed warn {warn_id}!")
        await post_action_log(action=ActionType.WarnRemove, channel=await get_log_channel(guild=interaction.guild, log_channel_type=LogChannelType.ModLogs), color=discord.Color.orange(), author=interaction.user, reason=f"{reason}\n(**Warn ID: {warn_id}**)")
    
    @app_commands.guild_only()
    @app_commands.describe(user="The user whos warns to check, if not yourself.")
    @app_commands.command(name="warn-list", description="Check your (or another user)'s warns")
    async def list_warns_command(self, interaction: discord.Interaction, user: discord.User = None, ephemeral: bool = False):
        if user == None: # why not
            user = interaction.user
        if not is_staff(member=interaction.user) and user.id != interaction.user.id:
            await interaction.response.send_message("This commmand can only be used on yourself.", ephemeral=True)
            return

        if await get_user_warning_count(user_id=user.id, guild_id=interaction.guild.id) < 1:
            await interaction.response.send_message(f"No warns found for user {user.mention} ({user.id}).", ephemeral=ephemeral)
            return
        
        embed = discord.Embed()
        embed.set_author(name=f"Warns for {user} ({user.id})", icon_url=user.display_avatar.url)
        warnings = await get_all_user_warnings(user_id=user.id, guild_id=interaction.guild.id)
        for count, (warn_id, user_id, issuer_id, reason, guild_id, timestamp) in enumerate(warnings, start=1):
            value = f"Warning ID: {warn_id}\n"
            value += f"Guild ID: {guild_id}\n"
            value += f"Reason: {reason}\n"
            if is_staff(member=interaction.user):
                value += f"Issuer: <@{issuer_id}>"

            embed.add_field(name=f"{count}: <t:{int(datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S').timestamp())}>", value=value)
        await interaction.response.send_message(embeds=[embed], ephemeral=ephemeral)

async def setup(bot: commands.Bot):
    await bot.add_cog(Warn(bot))