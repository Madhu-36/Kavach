"""Kavach: Cryptographic Micro-Mandates for Agentic AI."""

__version__ = "0.1.0"

__all__ = [
    "VoiceListener",
    "SpokenPaymentIntent",
    "AudioConfig",
    "parse_spoken_currency",
    "resolve_spoken_vpa",
]


def __getattr__(name: str):
    """Lazily expose voice_listener symbols so core imports stay lightweight."""
    if name in __all__:
        from kavach import voice_listener
        return getattr(voice_listener, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
