"""
Testes da função de exemplo `saudar`.

A função é pura: nenhum teste toca rede, disco ou relógio, então não há isolamento a montar.
"""

from __future__ import annotations

import pytest

from repoblindado.saudacao import saudar


def test_saudar_monta_a_saudacao_com_o_nome() -> None:
    assert saudar("Ana") == "Olá, Ana!"


def test_saudar_descarta_espacos_nas_pontas() -> None:
    assert saudar("  Ana  ") == "Olá, Ana!"


@pytest.mark.parametrize("nome", ["", "   "])
def test_saudar_recusa_nome_vazio(nome: str) -> None:
    with pytest.raises(ValueError, match="vazio"):
        saudar(nome)
