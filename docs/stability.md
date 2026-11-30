# Estabilidade e versões

Desde a `1.0.0`, o RepoBlindado segue o [Versionamento Semântico](https://semver.org/lang/pt-BR/). Cada versão tem tag e Release, e o [CHANGELOG](../CHANGELOG.md) traz o que mudou. O botão do GitHub copia a `main`, que pode estar à frente da última versão, e uma cópia já criada não recebe as seguintes.

## O que cada versão pode mudar

- **Major:** tira ou quebra um comando, uma opção ou um código de saída do `scripts/configurar.py` ou do `scripts/partida.py`, uma camada da tabela "O que ele verifica" do [README](../README.md#o-que-ele-verifica) ou o suporte a um Python que ainda recebe correção de segurança.
- **Minor:** acrescenta uma camada, um comando ou uma opção, ou muda a matriz do CI e, com ela, os nomes dos checks obrigatórios.
- **Patch:** corrige, sem mudar o que está acima.

## O que fica fora do contrato

O texto que os scripts imprimem, as funções internas deles, as versões exatas das ferramentas e o pacote de exemplo.

## Quando uma versão sai

Uma correção de segurança ou de algo que impede o uso sai assim que fica pronta; o resto sai junto, em até quatro semanas. Mudança só de ferramenta de desenvolvimento, de CI do próprio modelo ou de documentação espera a versão seguinte.
