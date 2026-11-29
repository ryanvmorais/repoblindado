"""RepoBlindado: pacote de exemplo, ponto de partida para o código do seu projeto."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("repoblindado")
except PackageNotFoundError:  # rodando de uma árvore de código-fonte sem instalação
    __version__ = "0.0.0.dev0"

__all__ = ["__version__"]
