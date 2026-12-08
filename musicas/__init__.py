"""Músicas do jogo (dentro dos bancos de som das fases): ouvir, exportar, trocar e editar no SoundCraft."""


def open_musicas(host, master=None):
    from .ui import MusicWindow
    return MusicWindow(host, master)
