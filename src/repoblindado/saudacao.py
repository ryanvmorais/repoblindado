"""
Função de exemplo, só para a trilha de qualidade ter o que conferir.

Mostra o formato esperado do código do projeto: assinatura anotada, docstring no estilo Google
e um erro explícito para a entrada inválida, coberto por teste.
"""

from __future__ import annotations


def saudar(nome: str) -> str:
    """
    Monta a saudação para um nome.

    Args:
        nome (str): Nome de quem recebe a saudação. Espaços nas pontas são descartados.

    Returns:
        str: A saudação, no formato ``"Olá, <nome>!"``.

    Raises:
        ValueError: Se o nome estiver vazio ou tiver só espaços.
    """
    nome_limpo = nome.strip()
    if not nome_limpo:
        raise ValueError("o nome não pode ficar vazio")
    return f"Olá, {nome_limpo}!"
