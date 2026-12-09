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

class Invite(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.describe(guild_id="The ID of the guild/server to whitelist invites for")
    @app_commands.command(name="whitelist-guild-invite", description="Whitelist invites for a guild/server")
    async def whitelist_guild_invite_command(self, interaction: discord.Interaction, guild_id: str):
        guild_id = int(guild_id)
        if await is_guild_invite_whitelisted(guild_id=guild_id, whitelisted_in_guild_id=interaction.guild.id):
            raise ValueError("This guild invite is already whitelisted.")
        await database.execute(query="INSERT INTO whitelisted_guilds (guild_id, adder_id, guild_whitelisted_in) VALUES (?, ?, ?)", parameters=(guild_id, interaction.user.id, interaction.guild.id))
        await interaction.response.send_message(f"Successfully whitelisted guild {guild_id} for invites!")

    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.describe(guild_id="The ID of the guild/server to unwhitelist invites for")
    @app_commands.command(name="unwhitelist-guild-invite", description="Unwhitelist invites for a guild/server")
    async def unwhitelist_guild_invite_command(self, interaction: discord.Interaction, guild_id: str):
        guild_id = int(guild_id)
        if not await is_guild_invite_whitelisted(guild_id=guild_id, whitelisted_in_guild_id=interaction.guild.id):
            raise ValueError("This guild invite is not whitelisted.")
        await database.execute(query="DELETE FROM whitelisted_guilds WHERE guild_id = ? AND guild_whitelisted_in = ?", parameters=(guild_id, interaction.guild.id))
        await interaction.response.send_message(f"Successfully unwhitelisted guild {guild_id} for invites!")

    @app_commands.default_permissions(moderate_members=True)
    @app_commands.guild_only()
    @app_commands.command(
        name="whitelisted-guild-invites",
        description="View whitelisted guild/server invites",
    )
    async def get_whitelisted_guild_invites(
        self, interaction: discord.Interaction
    ):
        rows = await database.fetch_all(
            query=(
                "SELECT guild_id, adder_id, timestamp FROM whitelisted_guilds "
                "WHERE guild_whitelisted_in = ?"
            ),
            parameters=(interaction.guild.id,),
        )
        if not rows:
            await interaction.response.send_message(
                "No whitelisted guild invites could be found!",
                ephemeral=True,
            )
            return
        embed = discord.Embed(
            title=f"Whitelisted guild invites for {interaction.guild.name}",
            color=discord.Color.blurple(),
        )
        lines = []
        for count, (guild_id, adder_id, timestamp) in enumerate(rows, start=1):
            guild = self.bot.get_guild(guild_id)
            guild_label = (
                f"**{guild.name}** (`{guild_id}`)" if guild else f"`{guild_id}`"
            )
            timestamp = int(
                datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S").timestamp()
            )
            lines.append(
                f"{count}. {guild_label}, added by <@{adder_id}> on <t:{timestamp}:d>"
            )
        embed.description = "\n".join(lines)
        await interaction.response.send_message(embed=embed, ephemeral=True)
async def setup(bot: commands.Bot):
    await bot.add_cog(Invite(bot))