"""Automatic Discord roles that mirror each member's FACEIT level (1-10)."""
import logging

import discord

log = logging.getLogger("roles")

# FACEIT level colors
LEVEL_COLORS = {
    1: 0xEEEEEE,
    2: 0x1CE400, 3: 0x1CE400,
    4: 0xFFC800, 5: 0xFFC800, 6: 0xFFC800, 7: 0xFFC800,
    8: 0xFF6309, 9: 0xFF6309,
    10: 0xFE1F00,
}


def role_name(level: int) -> str:
    return f"FACEIT Livello {level}"


def old_role_name(level: int) -> str:
    return f"FACEIT Level {level}"


async def ensure_roles(guild: discord.Guild) -> dict[int, discord.Role]:
    """Create the 10 level roles if missing (highest level on top). Returns {level: role}."""
    # Remove roles from the old English naming
    for level in range(1, 11):
        old = discord.utils.get(guild.roles, name=old_role_name(level))
        if old:
            try:
                await old.delete(reason="FACEIT level roles renamed")
            except discord.HTTPException:
                pass
    roles = {}
    created = False
    for level in range(1, 11):
        role = discord.utils.get(guild.roles, name=role_name(level))
        if role is None:
            role = await guild.create_role(
                name=role_name(level), colour=discord.Colour(LEVEL_COLORS[level]),
                reason="FACEIT level roles",
            )
            created = True
        roles[level] = role
    if not created:
        return roles
    # Keep them ordered 10 above 9 above ... 1, just below the bot's own top role.
    try:
        top = guild.me.top_role.position
        positions = {roles[lvl]: max(top - 1 - (10 - lvl), 1) for lvl in range(1, 11)}
        await guild.edit_role_positions(positions=positions, reason="FACEIT level roles order")
    except discord.HTTPException as ex:
        log.warning("could not reorder level roles in %s: %s", guild.id, ex)
    return roles


async def apply_level(guild: discord.Guild, member: discord.Member, level: int | None,
                      roles: dict[int, discord.Role]):
    """Give the member exactly the role for `level` (or none if level is None)."""
    want = roles.get(level) if level else None
    remove = [r for r in member.roles if r in roles.values() and r != want]
    if remove:
        await member.remove_roles(*remove, reason="FACEIT level changed")
    if want and want not in member.roles:
        await member.add_roles(want, reason="FACEIT level")
