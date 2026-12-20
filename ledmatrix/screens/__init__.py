"""Screens, grouped by category:

    general/            text, world map, Bible verse, world clocks, daily learning,
                        space launches, software updates, device status
    convenience/        weather, weather radar, severe weather alerts, traffic, calendar
    finance/            stocks, market movers, crypto
    entertainment/      spotify, steam
    fun/                pixel art, horse/duck race, virtual pet
    sports/             team scores (any league), all scores in a league, tennis, team news
    sports/football/    Packers live scoreboard, red zone, playoff picture, college scores

registry.py has every name you can put in config.toml's [[screens]] list.
"""

from .base import AnimatedScreen, Screen

__all__ = ["Screen", "AnimatedScreen"]
