# Governança

O Maestro é um toolkit para **agentes de IA dentro de uma esteira de engenharia**. Por isso aplica, desde a
fundação, um baseline de requisitos não-funcionais pensado para esse tipo de plataforma. A tabela abaixo é o
resumo do que está em [`specs/constitution.md §4`](https://github.com/bife29/maestro/blob/main/specs/constitution.md).

| # | Requisito | Como o Maestro atende |
|---|---|---|
| 1 | Identidade e acesso | Sem usuários nem endpoint. Credenciais de integração são do operador, lidas do ambiente; quando o agente publica, usa identidade própria (`MAESTRO_BOT_TOKEN`), nunca a credencial pessoal. |
| 2 | Segredos | Nenhum segredo em código; `.env.example` só com chaves vazias; gitleaks em CI com histórico completo. |
| 4 | Auditoria append-only | `audit/*.jsonl` — uma linha por execução/publicação, sem PII, com `correlation_id`, modelo, custo e hash do input. Nenhum código reescreve ou apaga. |
| 5 | Máquina de estados | Pipeline de revisão com estados explícitos (`collect → gate → ground → analyze → validate → render → publish/dry_run`); transição inválida levanta exceção. |
| 6 | Agente sem acesso irrestrito | Servidor MCP expõe só as tools do `tools.yaml` (allow-list, `read_only`); limites de chamadas e tokens por execução. |
| 7 | Prompt injection | Diff, descrição de PR e documentos entram como **dado delimitado**, nunca no prompt de sistema; saída validada por schema; suíte de ataques em CI. |
| 8 | Human-in-the-loop | Dry-run por padrão; publicar exige `--confirm`; verdictos `REPROVADO`/`REVISAO_MANUAL` nunca aplicam voto automático. |
| 9 | Observabilidade | Log JSON estruturado sem PII; `correlation_id` da borda ao provider; duração e custo no audit. |
| 10 | Resiliência | Timeout explícito, retry com backoff e teto em todo provider remoto — inclusive o `github_public` do observatório. |
| 12 | DevSecOps | ruff, mypy (strict no domínio), import-linter, pytest ≥ 85 %, gitleaks, pip-audit; falha barra o merge. |

## Dois princípios que o observatório torna visíveis

**Métrica é de time, nunca de pessoa.** DORA mede a capacidade do sistema de entrega. O provider público
descarta logins (`author_id = "anon"`) e o JSON publicado não contém nome, e-mail ou avatar. Ferramentas que
ranqueiam desenvolvedores por commits medem a coisa errada e destroem a confiança que o próprio dado precisa.

**Proxy declarado é melhor que número sem contexto.** Em open-source não existe "deploy em produção". Em vez de
fingir, o observatório publica os proxies junto com os dados (`proxies` no JSON) e explica cada um
na [página do observatório](observatorio.md#como-lemos-dora-em-open-source).

## Zero dado de empregador

Nenhum dado, nome de sistema, credencial ou URL interna de qualquer organização entra neste repositório
(princípio P1 da constitution). O demo roda sobre dados sintéticos (`atlas-*`); o observatório, sobre
repositórios **públicos**. Cada commit é revisado contra essa regra antes do push.
