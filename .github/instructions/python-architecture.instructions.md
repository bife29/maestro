---
description: >
  Padrão arquitetural para serviços e ferramentas Python: Clean Architecture com camadas verificadas, tipagem,
  erros, configuração, testes e observabilidade. Use ao revisar ou escrever código Python. Genérico — o próprio
  Maestro é o exemplo executável (src/maestro).
applyTo: "**/*.py"
---

# Padrão arquitetural Python

Cada item tem **regra**, **como verificar** e **severidade mínima** quando violado (`high` · `medium` · `low`).

## A1. Camadas e direção das dependências — `high`

- `presentation → application → domain`; `infrastructure → domain`. O domínio não importa I/O, framework web,
  driver de banco, SDK de nuvem nem biblioteca de CLI.
- Casos de uso dependem de **portas** (`typing.Protocol`) definidas no domínio; adaptadores em `infrastructure`
  as implementam; a composição acontece em uma fábrica, não dentro do caso de uso.
- Verificar: `import-linter` com contratos `layers` e `forbidden` rodando em CI. Um import de `infrastructure`
  dentro de `domain` é achado `high` mesmo que "funcione".

## A2. Modelo de domínio — `medium`

- Entidades e value objects como `dataclass(frozen=True, slots=True)` ou `pydantic.BaseModel` **congelado**;
  invariantes validadas no construtor (`__post_init__` / `model_validator`), não espalhadas pelos chamadores.
- Enumerações com `StrEnum`; nada de strings mágicas comparadas por igualdade.
- Regras de negócio são funções puras testáveis sem mock; se precisa de mock para testar uma regra, ela está na
  camada errada.

## A3. Tipagem — `medium`

- `from __future__ import annotations`; tipos em toda assinatura pública; `mypy --strict` no domínio, no mínimo
  `check_untyped_defs` no resto.
- `Any` só na borda (JSON externo) e convertido imediatamente para tipo próprio.
- Sem `# type: ignore` sem código de erro e justificativa.

## A4. Erros — `medium` (`except: pass`: ver baseline S4)

- Exceções próprias por domínio (`class PullRequestNotFoundError(LookupError)`), lançadas com mensagem
  acionável e sem segredo.
- A camada de apresentação traduz exceção em código de saída / resposta; o domínio nunca imprime.
- Falha de dependência externa é **resultado previsto**: timeout explícito, retry com teto, e um caminho de saída
  controlado (ex.: verdicto `REVISAO_MANUAL`, status `degraded`), nunca stack trace para o usuário.

## A5. Configuração e segredos — `high`

- Configuração tipada (`pydantic-settings`) com precedência explícita: argumento → ambiente → arquivo → padrão.
- Segredo só por variável de ambiente, lido pelo adaptador que o usa; nunca em `settings` serializáveis, log
  ou mensagem de erro.
- Limites operacionais (tamanhos, custos, timeouts) são configuração com padrão documentado, não constantes no
  código do caso de uso.

## A6. Testes — `medium`

- Estrutura `tests/{unit,property,architecture,security,e2e}`; nome `test_<comportamento>`; AAA.
- Caso de uso testado com **fakes das portas** (em memória), não com `MagicMock` de métodos internos.
- Propriedades (`hypothesis`) para invariantes numéricas; e2e pela interface real (CLI/HTTP) com dados sintéticos.
- Cobertura mínima definida em configuração e aplicada em CI (`fail_under`); cobertura não substitui asserção.

## A7. Observabilidade — `low`

- Log estruturado (JSON) sem PII; `correlation_id` criado na borda e propagado.
- Métricas de duração e custo por execução registradas em trilha append-only quando houver agente de IA.

## A8. Estilo e manutenção — `low`

- `ruff` (lint + format) com regras de segurança (`S`), complexidade (`PL`) e import (`I`) habilitadas.
- Funções pequenas com um motivo para mudar; parâmetros além de cinco viram objeto de opções.
- Docstring de módulo explicando o **porquê** e as regras que o módulo materializa (ex.: "RN-02, P8").
- Código e identificadores em inglês; documentação no idioma do time.

## A9. CLI e composição — `low`

- CLI fina: valida argumentos, chama um caso de uso, formata saída. Lógica de negócio na CLI é achado `medium`.
- `--json` para consumo por máquina; dry-run por padrão em qualquer ação com efeito externo e `--confirm` para
  executá-la.

## Como citar no parecer

`A1 — import de infrastructure no domínio` · arquivo:linha · justificativa · fonte da base de conhecimento.
