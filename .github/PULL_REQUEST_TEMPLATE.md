<!-- Manifesto obrigatório. O agente de revisão (maestro review) e os revisores humanos leem estas seções. -->

## O que muda e por quê

<!-- 2–5 linhas. Problema, abordagem, alternativa descartada. -->

## Rastreabilidade

- Task / issue: <!-- ex.: T18, #42 -->
- Spec / regra afetada: <!-- ex.: SPEC-001 RN-02, constitution P4 — ou "nenhuma" -->

## Porte e risco

- Arquivos / linhas: <!-- ex.: 6 / 420 — acima de 50 / 3000 o agente devolve REVISAO_MANUAL -->
- Risco: <!-- baixo · médio · alto — e por quê -->
- Migração, configuração ou segredo novo? <!-- não · sim (qual chave em .env.example / maestro.toml) -->

## Como foi validado

- [ ] `ruff check . && ruff format --check .`
- [ ] `mypy`
- [ ] `lint-imports`
- [ ] `pytest` (cobertura ≥ 85 %)
- [ ] Testes novos cobrem o comportamento introduzido / corrigido
- [ ] Se toca prompt, provider de LLM ou publicação: `pytest -m security` verde

## Checklist de segurança (baseline S1–S10)

- [ ] Nenhum segredo, token ou dado real de pessoa/organização no diff
- [ ] Entrada externa validada; SQL/comando sem concatenação
- [ ] Erros tratados ou propagados — sem `except: pass`
- [ ] Logs e auditoria sem PII

## Revisão por IA

- [ ] Rodei `maestro review <PR>` (dry-run) e li o parecer <!-- cole o verdicto e os achados que decidiu não tratar, com motivo -->
- Verdicto do agente: <!-- APROVADO · APROVADO_COM_RESSALVA · REPROVADO · REVISAO_MANUAL (motivo) -->

<!-- Parecer de IA é apoio à revisão humana, não substituto. A decisão de merge é de quem revisa. -->
