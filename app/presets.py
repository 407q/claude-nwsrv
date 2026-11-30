"""Recommended first settings for models we know something about.

Each entry matches "vendor model" with a regular expression. The setup page
pre-fills these; the user can still change everything. Add models here as
their requirements become known (and say where the knowledge came from).
"""
import re

PRESETS = [
    {
        # Sony Walkman S310 series (non-Android). From Sony's spec page as quoted by the user:
        # FLAC up to 48 kHz / 16 bit; playlists next to the music, relative paths,
        # Shift_JIS, CRLF and "\" separators.
        "match": r"\bNW-S31\d",
        "label": "Walkman S310",
        "fields": {
            "music_root": "MUSIC",
            "playlist_dir": "MUSIC",
            "playlist_ext": "m3u",
            "playlist_enc": "cp932",
            "playlist_paths": "relative",
            "playlist_sep": "\\",
            "default_format": "flac:8",
            "convert_uploads": False,
            "max_rate": 48000,
            "max_bits": 16,
        },
    },
]


def match(vendor: str, model: str):
    name = f"{vendor} {model}"
    for p in PRESETS:
        if re.search(p["match"], name, re.IGNORECASE):
            return {"label": p["label"], "fields": p["fields"]}
    return None
