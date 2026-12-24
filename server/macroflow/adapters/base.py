"""Interfaces remplaçables : source de marché, passerelle d'exécution, horloge.

Une nouvelle source se branche en produisant les mêmes événements (voir engine/core.py), sans toucher
au moteur, aux indicateurs ni au risque. Cette version ne fournit qu'une passerelle : le simulateur local.
"""
from __future__ import annotations
from typing import Protocol, runtime_checkable


@runtime_checkable
class MarketFeed(Protocol):
    """Source incrémentale. `poll` renvoie les événements reçus depuis le dernier appel, dans l'ordre."""
    errors: int

    def poll(self, limit: int = ...) -> list[tuple]: ...

    @property
    def checkpoint(self) -> int:
        """Position reprise après une coupure : tout ce qui précède a été traité."""

    @property
    def backlog(self) -> int:
        """Quantité présente et pas encore lue."""


@runtime_checkable
class ExecutionGateway(Protocol):
    """Passerelle d'ordres. Toute commande est idempotente par order_id."""

    def submit(self, **kw): ...
    def cancel(self, o, reason: str, status: str = ...): ...
    def replace(self, o, qty=None, px=None): ...
    def on_time(self, t: int, inst: str): ...
    def on_quote(self, t: int, inst: str): ...
    def on_trade(self, t: int, inst: str, p: int, q: int): ...


class Clock(Protocol):
    """Heure du marché en µs UTC : horloge du scénario en replay, horloge du poste pour un fichier continu."""
    now: int
