# Specs

O RepoBlindado é desenvolvido por specs: toda funcionalidade que não é trivial é descrita aqui antes de ser construída, em três documentos (requisitos, design e tarefas). As specs são Markdown comum, legíveis sem nenhuma ferramenta específica.

## Convenções

- **Pasta:** `specs/NNN-nome-curto/`, com `NNN` sequencial de três dígitos e o nome em kebab-case, estável depois de criado.
- **Arquivos:** `requirements.md` (o quê e por quê), `design.md` (como) e `tasks.md` (a quebra executável).
- **Frontmatter** igual nos três arquivos:

  ```yaml
  ---
  feature: <título de uma linha>
  status: rascunho | aprovado | em andamento | concluído
  date: AAAA-MM-DD
  related:
    - NNN-outra/requirements.md
  origin: concepção | engenharia reversa
  ---
  ```

  As chaves ficam em inglês e a data em ISO 8601: são estrutura, lida por qualquer ferramenta.

- **Critério de aceite:** cada requisito funcional é um `### RF-NN` com cenários Given/When/Then; os não funcionais são `### RNF-NN` com um critério verificável. As decisões de design são `### ADR-N` (Decisão, Alternativas, Porquê, Trade-off).
- **Rastreabilidade:** toda tarefa cita o requisito ou o ADR que atende (`— RF-03`), e toda etapa termina no portão de qualidade, com o resultado anotado.
- **Idioma:** português, como o resto do projeto.

## Fluxo

```text
requisitos ──► design ──► tarefas ──► implementação
     ok            ok          ok          portão verde
```

Nenhuma fase começa sem a aprovação da anterior. O que mudar durante a implementação vai para a seção `## Desvios` do `design.md`; o texto aprovado não é reescrito. Uma spec concluída muda por correção factual, por adendo no fim dos próprios arquivos ou por uma spec nova que aponte a antiga em `related:`.

## Roadmap

A coluna "Entrega" traz o marco de cada spec, um rótulo do histórico, não uma versão publicada: `v0.1`, `v0.2` e `v0.3` vieram com a `1.0.0`, o primeiro lançamento.

| Spec                              | Escopo                                                                                        | Entrega | Status       |
| --------------------------------- | --------------------------------------------------------------------------------------------- | ------- | ------------ |
| [001](001-fundacao/)              | Fundação: pacote de exemplo, portão local, CI, trilha de segurança, comunidade e documentação | `v0.1`  | concluído    |
| [002](002-configuracao-pela-api/) | Script de configuração do repositório copiado pela API do GitHub                              | `v0.2`  | concluído    |
| [003](003-script-de-partida/)     | Script de partida: troca o nome do pacote e do dono e tira o que é só do modelo               | `v0.3`  | concluído    |

## Notas de manutenção

- Os nomes dos jobs da matriz do CI (`Qualidade (Python 3.12)` e `Qualidade (Python 3.15)`) são checks obrigatórios do ruleset da `main` ([001](001-fundacao/)): renomear um job trava todo pull request até o ruleset acompanhar. O `CHECKS_OBRIGATORIOS` do `scripts/configurar.py` cria esses checks nas cópias e segue o piso e o topo da matriz; o `tests/test_configurar.py` falha se divergirem ([002](002-configuracao-pela-api/)).
- O cooldown de 7 dias vale em quatro lugares que precisam andar juntos: o `[tool.uv] exclude-newer`, o `--exclude-newer` dos `uvx` nos workflows, o `cooldown` do Dependabot e o `version: latest-known` do setup-uv, que prende o uv à versão da Action ([001](001-fundacao/)).

A [001](001-fundacao/) é a referência de formato para as próximas specs.
