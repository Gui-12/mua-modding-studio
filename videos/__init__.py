"""Vídeos do jogo (movies/*.sfd): galeria, legendas, conversão e edição no FilmCraft. Módulo à parte do MUA Studio."""


def open_videos(host, master=None, select: str | None = None):
    from .ui import VideoWindow
    return VideoWindow(host, master, select)
