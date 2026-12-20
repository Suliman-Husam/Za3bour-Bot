#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static lifestyle catalogs for Za3bour (data only, no Discord/DB imports).

Titles are grouped by genre so every entry carries a real genre. The
selection weights live in bot.py and are NOT changed by adding titles.
"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Tuple

GAMES_BY_GENRE: Dict[str, Tuple[str, ...]] = {
    "Open World": (
        "Red Dead Redemption 2", "Grand Theft Auto V", "The Witcher 3: Wild Hunt",
        "Cyberpunk 2077", "Elden Ring", "The Elder Scrolls V: Skyrim",
        "The Legend of Zelda: Breath of the Wild", "Horizon Zero Dawn",
        "Assassin's Creed Odyssey", "Ghost of Tsushima",
    ),
    "RPG": (
        "Baldur's Gate 3", "Persona 5 Royal", "Final Fantasy VII Remake",
        "Mass Effect 2", "Dragon Age: Inquisition", "Fallout: New Vegas",
        "Divinity: Original Sin 2", "Disco Elysium", "Kingdom Come: Deliverance",
        "Dark Souls III",
    ),
    "Horror & Survival": (
        "Resident Evil 4", "Silent Hill 2", "Alien: Isolation", "Outlast",
        "Dead Space", "Subnautica", "The Forest", "Phasmophobia",
        "Amnesia: The Dark Descent", "Dying Light",
    ),
    "Action & Adventure": (
        "God of War", "The Last of Us Part I", "Uncharted 4: A Thief's End",
        "Marvel's Spider-Man 2", "Batman: Arkham Knight", "Metal Gear Solid V: The Phantom Pain",
        "Sekiro: Shadows Die Twice", "Devil May Cry 5", "Hitman 3", "Tomb Raider",
    ),
    "Indie & Platformer": (
        "Hades", "Hollow Knight", "Celeste", "Stardew Valley", "Undertale",
        "Ori and the Blind Forest", "Cuphead", "Dead Cells", "Slay the Spire",
        "Outer Wilds",
    ),
    "Strategy & Simulation": (
        "Civilization VI", "Total War: Warhammer III", "Factorio",
        "Cities: Skylines II", "Stellaris", "Age of Empires IV", "XCOM 2",
        "Frostpunk", "RimWorld", "Crusader Kings III",
    ),
    "FPS": (
        "Counter-Strike 2", "Valorant", "Overwatch 2", "Call of Duty: Warzone",
        "Apex Legends", "Battlefield 2042", "Rainbow Six Siege",
        "Escape from Tarkov", "Hunt: Showdown", "Team Fortress 2",
    ),
    "MOBA & Competitive Strategy": (
        "League of Legends", "Dota 2", "Heroes of the Storm", "StarCraft II",
        "Clash Royale", "Hearthstone", "Legends of Runeterra", "Smite",
        "Deadlock", "Marvel Rivals",
    ),
    "Battle Royale & Co-op": (
        "Fortnite", "PUBG: Battlegrounds", "Rust", "ARK: Survival Evolved",
        "DayZ", "The Finals", "Naraka: Bladepoint", "Fall Guys",
        "Warframe", "Helldivers 2",
    ),
    "Sports & Fighting": (
        "EA Sports FC 24", "NBA 2K24", "Rocket League", "Street Fighter 6",
        "Tekken 8", "Mortal Kombat 1", "Gran Turismo 7", "Forza Horizon 5",
        "F1 24", "eFootball",
    ),
}
COMPETITIVE_GAME_GENRES = frozenset({
    "FPS", "MOBA & Competitive Strategy", "Battle Royale & Co-op", "Sports & Fighting",
})

MOVIES_BY_GENRE: Dict[str, Tuple[str, ...]] = {
    "Action": (
        "The Dark Knight", "Mad Max: Fury Road", "John Wick", "Die Hard",
        "Gladiator", "The Matrix", "Terminator 2: Judgment Day",
        "Mission: Impossible - Fallout", "Top Gun: Maverick", "The Raid",
    ),
    "Sci-Fi": (
        "Interstellar", "Inception", "Blade Runner 2049", "Arrival", "Dune",
        "The Empire Strikes Back", "2001: A Space Odyssey", "Ex Machina",
        "The Martian", "Children of Men",
    ),
    "Thriller": (
        "Se7en", "Shutter Island", "Prisoners", "Gone Girl",
        "The Silence of the Lambs", "The Departed", "Zodiac", "Nightcrawler",
        "Memento", "No Country for Old Men",
    ),
    "Horror": (
        "The Shining", "Hereditary", "Get Out", "The Thing", "Alien",
        "The Conjuring", "A Quiet Place", "It Follows", "The Exorcist", "Psycho",
    ),
    "Comedy": (
        "The Grand Budapest Hotel", "Superbad", "The Big Lebowski",
        "Monty Python and the Holy Grail", "Anchorman", "Groundhog Day",
        "Step Brothers", "21 Jump Street", "Deadpool", "The Nice Guys",
    ),
    "Drama": (
        "The Godfather", "The Shawshank Redemption", "Forrest Gump", "Fight Club",
        "Whiplash", "Schindler's List", "Goodfellas", "Parasite",
        "American Beauty", "12 Angry Men",
    ),
    "Mystery": (
        "Knives Out", "Murder on the Orient Express", "Chinatown", "The Prestige",
        "Oldboy", "The Usual Suspects", "L.A. Confidential",
        "The Girl with the Dragon Tattoo", "Gone Baby Gone", "The Batman",
    ),
    "Fantasy": (
        "The Lord of the Rings: The Fellowship of the Ring",
        "Harry Potter and the Prisoner of Azkaban", "Pan's Labyrinth",
        "The Princess Bride", "Spirited Away", "Stardust",
        "The Hobbit: An Unexpected Journey", "Big Fish", "The Shape of Water",
        "Howl's Moving Castle",
    ),
    "Animation": (
        "Toy Story", "The Lion King", "Spider-Man: Into the Spider-Verse",
        "Finding Nemo", "Up", "WALL-E", "Shrek", "Coco", "Inside Out", "Ratatouille",
    ),
    "Adventure": (
        "Raiders of the Lost Ark", "Jurassic Park", "Back to the Future",
        "Pirates of the Caribbean: The Curse of the Black Pearl", "Avatar",
        "The Mummy", "National Treasure", "Jumanji", "The Goonies",
        "Ready Player One",
    ),
}

SHOWS_BY_GENRE: Dict[str, Tuple[str, ...]] = {
    "Drama": (
        "The Sopranos", "The Wire", "Mad Men", "Breaking Bad", "Better Call Saul",
        "Succession", "The Crown", "Chernobyl", "Six Feet Under", "The West Wing",
        "Friday Night Lights", "This Is Us", "Euphoria", "The Handmaid's Tale",
        "Ozark", "Bloodline", "The Affair", "Big Little Lies", "Shameless",
        "Grey's Anatomy",
    ),
    "Crime": (
        "True Detective", "Fargo", "Sherlock", "Peaky Blinders", "Mindhunter",
        "Narcos", "Sons of Anarchy", "Dexter", "Hannibal", "Luther",
        "Broadchurch", "The Killing", "Wallander", "Bosch", "Justified",
        "Longmire", "Criminal Minds", "NCIS", "CSI: Crime Scene Investigation",
        "Law & Order: Special Victims Unit",
    ),
    "Sci-Fi": (
        "Severance", "Stranger Things", "The X-Files", "Battlestar Galactica",
        "Black Mirror", "Westworld", "The Leftovers", "Doctor Who", "Dark",
        "Fringe", "The Expanse", "Firefly", "Foundation", "Silo",
        "For All Mankind", "The Mandalorian", "Andor", "Lost", "Heroes",
        "The 100",
    ),
    "Fantasy": (
        "House of the Dragon", "Game of Thrones", "The Witcher",
        "The Wheel of Time", "The Lord of the Rings: The Rings of Power",
        "Shadow and Bone", "His Dark Materials", "Good Omens", "American Gods",
        "The Sandman", "Carnival Row", "Once Upon a Time", "Merlin",
        "Avatar: The Last Airbender", "The Legend of Korra", "Supernatural",
        "Charmed", "Buffy the Vampire Slayer", "Vikings", "The Last Kingdom",
    ),
    "Thriller & Mystery": (
        "Prison Break", "24", "Homeland", "The Americans", "Killing Eve",
        "Bodyguard", "The Night Manager", "Line of Duty", "Marcella",
        "The Sinner", "Sharp Objects", "The Undoing", "Mare of Easttown",
        "Only Murders in the Building", "Deadwind", "Bordertown",
        "Money Heist", "Lupin", "The Bridge", "The Chestnut Man",
    ),
    "Comedy": (
        "Friends", "The Office", "Parks and Recreation", "Brooklyn Nine-Nine",
        "How I Met Your Mother", "The Big Bang Theory", "Seinfeld", "Frasier",
        "Modern Family", "Community", "Arrested Development", "Ted Lasso",
        "Schitt's Creek", "It's Always Sunny in Philadelphia",
        "Curb Your Enthusiasm", "Veep", "The Good Place", "New Girl",
        "Superstore", "Barry",
    ),
    "Action": (
        "Jack Ryan", "Reacher", "Strike Back", "Banshee", "Warrior",
        "Into the Badlands", "Daredevil", "The Punisher", "The Boys",
        "Invincible", "Peacemaker", "The A-Team", "MacGyver", "Hawaii Five-0",
        "The Rookie", "S.W.A.T.", "SEAL Team", "The Terminal List",
        "Altered Carbon", "The Umbrella Academy",
    ),
    "Horror": (
        "The Walking Dead", "American Horror Story", "The Haunting of Hill House",
        "Midnight Mass", "The Terror", "Penny Dreadful", "Ash vs Evil Dead",
        "Chilling Adventures of Sabrina", "The Strain", "From", "Yellowjackets",
        "Servant", "Them", "Castle Rock", "Bates Motel", "The Vampire Diaries",
        "Teen Wolf", "Z Nation", "Black Summer", "The Last of Us",
    ),
    "Animation": (
        "Arcane", "BoJack Horseman", "Rick and Morty", "South Park",
        "The Simpsons", "Futurama", "Gravity Falls", "Adventure Time",
        "Steven Universe", "Harley Quinn", "Batman: The Animated Series",
        "Castlevania", "Blue Eye Samurai", "Cowboy Bebop", "One Piece",
        "Attack on Titan", "Death Note", "Fullmetal Alchemist: Brotherhood",
        "Naruto", "Demon Slayer",
    ),
    "Documentary & Classic": (
        "Planet Earth", "Blue Planet II", "Our Planet", "Cosmos", "The Last Dance",
        "Making a Murderer", "Chef's Table", "Formula 1: Drive to Survive",
        "The Beatles: Get Back", "I, Claudius", "The Twilight Zone",
        "Star Trek: The Original Series", "M*A*S*H", "Cheers",
        "The Andy Griffith Show", "I Love Lucy", "Columbo", "Murder, She Wrote",
        "The Golden Girls", "Northern Exposure",
    ),
}


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (title or "").lower()).strip("_")


def _build(groups: Dict[str, Iterable[str]], kind=None) -> Tuple[dict, ...]:
    entries: List[dict] = []
    for genre, titles in groups.items():
        for title in titles:
            entries.append({
                "id": _slug(title),
                "title": title,
                "category": kind(genre) if kind else genre,
                "genre": [genre],
            })
    return tuple(entries)


GAMES = _build(
    GAMES_BY_GENRE,
    lambda genre: "competitive" if genre in COMPETITIVE_GAME_GENRES else "story",
)
MOVIES = _build(MOVIES_BY_GENRE)
SHOWS = _build(SHOWS_BY_GENRE)


def unique_titles(entries: Iterable[dict]) -> List[str]:
    seen, duplicates = set(), []
    for entry in entries:
        key = entry["id"]
        if key in seen:
            duplicates.append(entry["title"])
        seen.add(key)
    return duplicates
