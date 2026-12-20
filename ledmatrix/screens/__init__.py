"""Screens, grouped by category:

    general/            text, world day/night map, Bible verse of the day
    convenience/        weather, traffic, calendar, 3D printer
    finance/            stocks
    entertainment/      spotify, steam
    sports/             shared: team scores (any league), team news, logos/colors
    sports/football/    red zone, playoff picture, college scores
    sports/baseball/    (teams use sports/team.py; see registry.py)

See registry.py for the names you can put in SCREENS (run.py).
"""

from .base import Screen
from .convenience.calendar import CalendarScreen
from .convenience.printer import PrinterScreen
from .convenience.traffic import TrafficScreen
from .convenience.weather import WeatherScreen
from .entertainment.spotify import SpotifyScreen
from .entertainment.steam import SteamSalesScreen
from .finance.stocks import StocksScreen
from .general.bible import BibleVerseScreen
from .general.text import TextScreen
from .general.worldmap import WorldMapScreen
from .sports.football.college import CollegeScoresScreen
from .sports.football.playoffs import PlayoffScreen
from .sports.football.redzone import RedZoneScreen
from .sports.news import TeamNewsScreen
from .sports.team import TeamScreen

__all__ = [
    "Screen", "TextScreen", "WorldMapScreen", "BibleVerseScreen", "PrinterScreen", "WeatherScreen", "TrafficScreen", "CalendarScreen", "StocksScreen",
    "SpotifyScreen", "SteamSalesScreen", "TeamScreen", "TeamNewsScreen", "PlayoffScreen",
    "RedZoneScreen", "CollegeScoresScreen",
]
