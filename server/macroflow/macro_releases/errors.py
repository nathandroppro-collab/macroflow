"""Motifs d'arrêt d'une source publique."""


class SourceError(Exception):
    pass


class QuotaExceeded(SourceError):
    pass


class TermsChanged(SourceError):
    pass
