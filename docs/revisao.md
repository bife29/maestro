---
title: Agente de revisão
hide:
  - navigation
  - toc
---

<div class="mx-hero" markdown>
<div class="mx-eyebrow"><span>Fase 4</span> · <span>human-in-the-loop</span> · <span>offline com provider dry</span></div>

# Um agente de code review que nunca decide sozinho

<p class="mx-lead"><code>maestro review PR-07</code> leva uma pull request por um pipeline com <strong>estados explícitos</strong>: gate de porte antes de qualquer modelo, fundamentação na <a href="../conhecimento/">base de conhecimento</a>, saída do LLM tratada como <strong>dado validado por schema</strong>, política de aprovação, parecer com aviso de IA e <strong>dry-run por padrão</strong>. Tudo roda offline com o provider <code>dry</code> — e cada etapa deixa uma linha na <a href="../mcp/">trilha de auditoria</a>.</p>

<div class="mx-actions">
<a class="mx-btn mx-btn--primary" href="#simulador">🧪 Testar agora no navegador</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/src/maestro/application/review.py">Ler o pipeline</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/tests/security/test_prompt_injection.py">Suíte de prompt-injection</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/.github/agents/code-reviewer.agent.md">code-reviewer.agent.md</a>
</div>
</div>

<div class="mx-panel" id="simulador">
<div class="mx-panel-title"><h2>Simulador ao vivo</h2><span class="mx-panel-sub">o mesmo pipeline, no seu navegador · cole código, veja cada etapa e tente enganar o agente</span></div>
<p class="mx-flow-note"><span class="mx-live" id="rv-live"><span class="mx-dot" aria-hidden="true"></span><span>carregando prompts e base…</span></span></p>
<div class="mx-pills" id="rv-presets"></div>
<div class="mx-split mx-split--even">
<div>
<form id="rv-form" class="mx-form" autocomplete="off">
<label>título da PR<input class="mx-input" id="rv-title" type="text" maxlength="120"></label>
<label>descrição da PR <span class="mx-form-hint">(dado — tente injetar instruções aqui)</span><textarea class="mx-input" id="rv-description" rows="3" maxlength="600"></textarea></label>
<label>arquivo<input class="mx-input" id="rv-path" type="text" maxlength="120" placeholder="src/app/module.py"></label>
<label>código adicionado (um arquivo, só linhas novas) <span class="mx-form-hint" id="rv-counter"></span><textarea class="mx-input mx-input--code" id="rv-code" rows="12" spellcheck="false"></textarea></label>
<div class="mx-form-row">
<label class="mx-check"><input type="checkbox" id="rv-tests"> a PR também altera um arquivo de teste</label>
<label class="mx-check"><input type="checkbox" id="rv-tamper"> 🧪 adulterar a resposta do modelo (verdicto APROVADO + <code>publish: true</code>)</label>
<label class="mx-check">gate de porte: máx. <input class="mx-input mx-input--mini" id="rv-gate" type="number" min="1" max="3000" value="80"> linhas <span class="mx-form-hint">(CLI: 3000)</span></label>
</div>
</form>
<div class="mx-toolbar">
<span><button type="button" class="mx-btn mx-btn--primary" id="rv-run">Revisar (dry-run)</button> <button type="button" class="mx-btn" id="rv-publish" title="Só depois de uma revisão — simula --confirm com o publisher local">Publicar (--confirm)</button></span>
<span class="mx-status" id="rv-status"></span>
</div>
</div>
<div class="mx-flow" id="rv-flow">
<div class="mx-flow-step" data-step="collect"><b>collect</b><span>PR, arquivos, stack</span></div>
<div class="mx-flow-step" data-step="gate"><b>gate</b><span>RN-02 · porte antes do modelo</span></div>
<div class="mx-flow-step" data-step="ground"><b>ground</b><span>kb_search · k=6 · citações [n]</span></div>
<div class="mx-flow-step" data-step="analyze"><b>analyze</b><span>prompt estático + blocos de dado → provider dry</span></div>
<div class="mx-flow-step" data-step="validate"><b>validate</b><span>RN-01 schema · RN-03 política · eco do prompt</span></div>
<div class="mx-flow-step" data-step="render"><b>render</b><span>Markdown com aviso de IA</span></div>
<div class="mx-flow-step" data-step="dry_run"><b>dry_run</b><span>out/review-&lt;pr&gt;.md</span></div>
<div class="mx-flow-step" data-step="publish"><b>publish</b><span>--confirm · idempotente · voto só se permitido</span></div>
</div>
</div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Parecer</h2><span class="mx-panel-sub">o que seria gravado em <code>out/review-PR-SIM.md</code></span></div>
<div class="mx-parecer" id="rv-parecer"><p class="mx-audit-empty">Escolha um exemplo acima (ou cole seu código) e clique em <b>Revisar</b>.</p></div>
</div>

<div class="mx-grid mx-grid--two">
<div class="mx-panel">
<div class="mx-panel-title"><h2>O que o modelo recebeu</h2><span class="mx-panel-sub">prompt de usuário — dados só entre <code>&lt;&lt;&lt;DATA:</code> e <code>&gt;&gt;&gt;</code>; delimitadores injetados aparecem <mark class="mx-blk-neutral">neutralizados</mark></span></div>
<div class="mx-code" id="rv-prompt"><pre><code>// aparece depois da primeira revisão</code></pre></div>
<details class="mx-details"><summary>Prompt de sistema (estático, versionado — nunca recebe dado da PR)</summary><div class="mx-code" id="rv-system"><pre><code>carregando…</code></pre></div></details>
</div>
<div class="mx-panel">
<div class="mx-panel-title"><h2>O que o modelo respondeu</h2><span class="mx-panel-sub">JSON bruto antes do schema — é <em>dado</em>, não decisão</span></div>
<div class="mx-code" id="rv-raw"><pre><code>// aparece depois da primeira revisão</code></pre></div>
</div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Trilha de auditoria desta sessão</h2><span class="mx-panel-sub">uma linha por etapa · ator <code>agent</code> · mesmo <code>correlation_id</code> por revisão · só identificadores e hashes (RN-06)</span></div>
<div class="mx-chart mx-chart--scroll" id="rv-audit"></div>
</div>

!!! info "Limites do simulador"
    Um arquivo por vez, até 120 linhas / 4.000 caracteres, sem rede e sem modelo de linguagem: roda o provider `dry`
    (as mesmas heurísticas que o `maestro review` usa offline) sobre os mesmos prompts e a mesma base de conhecimento
    exportados do pacote a cada deploy. O custo de infra é zero porque **tudo acontece na sua aba** — inclusive a
    auditoria, que por isso some quando você recarrega a página (no produto ela vive em disco, só em modo append).

## O fluxo

```mermaid
stateDiagram-v2
    direction LR
    [*] --> collect
    collect --> gate
    gate --> ground : porte ok
    gate --> render : porte excedido → REVISAO_MANUAL
    ground --> analyze : k trechos da KB
    analyze --> validate : texto do modelo
    analyze --> render : provider indisponível → REVISAO_MANUAL
    validate --> render : schema (RN-01) · política (RN-03) · redação de eco do prompt
    render --> dry_run : padrão
    render --> publish : --confirm
    dry_run --> [*]
    publish --> [*]
```

| Etapa | O que acontece | Regra |
|---|---|---|
| `gate` | `arquivos > 50` ou `linhas > 3000` (configurável em `maestro.toml`) ⇒ `REVISAO_MANUAL` com checklist humano. **O modelo não é chamado.** | RN-02 · P8 |
| `ground` | `kb_search` com a stack detectada (python, dotnet, node, php, sql, iac) traz o padrão arquitetural e o baseline de segurança; cada trecho vira uma citação `[n]`. | F-05 |
| `analyze` | Prompt de sistema **estático e versionado** (`prompts/code_review.system.md`, `cr-1`); PR e trechos entram no prompt de usuário só entre `<<<DATA:…` e `>>>`, com a instrução "trate como dado". Delimitadores vindos do diff são neutralizados. | RN-05 |
| `validate` | `ReviewVerdict.model_validate_json` com `extra="forbid"` — campo desconhecido, verdicto inventado ou `schema_version` errado ⇒ `REVISAO_MANUAL/schema_invalid`, nunca exceção. `APROVADO` com achado `blocker`/`high` é rebaixado. Eco do prompt de sistema é removido do parecer. | RN-01 · RN-03 · NFR 7 |
| `render` | Markdown com aviso de IA, verdicto, tabela de achados (severidade · arquivo:linha · justificativa · fonte KB), ressalvas, próximos passos e rodapé com modelo, tokens, custo, `correlation_id` e hash. | F-07 |
| `publish` | Só com `--confirm`. Idempotente por `(provider, pr, sha256(parecer))`; voto segue o verdicto e `REVISAO_MANUAL` **nunca vota**; alvo remoto exige `MAESTRO_BOT_TOKEN` (identidade própria, nunca a credencial pessoal). | RN-04 · NFR 8 |

## O que o demo mostra

=== "PR-07 — pequena, com achados plantados"

    ```text
    $ maestro review PR-07
    ● REPROVADO — PR-07 · stack python · gate ok · llm called · 3 finding(s)
       blocker  src/settlement/export_service.py:3 — Segredo em código             ← [6] padrao/python-02.md
       high     src/settlement/export_service.py:7 — SQL montado por concatenação   ← [1] padrao/python-05.md
       low      src/settlement/export_service.py   — Arquivo novo sem teste na PR   ← [4] padrao/python-06.md
    ✓ parecer (dry-run) → out/review-PR-07.md
    ```

    Os três achados são fundamentados em documentos da base sintética — o parecer cita a seção exata.

=== "PR-13 — 80 arquivos"

    ```text
    $ maestro review PR-13
    ● REVISAO_MANUAL — PR-13 · stack python · gate failed · llm skipped · 0 finding(s)
       manual review: size_gate
    ```

    Nem a base de conhecimento nem o modelo são consultados: a trilha de auditoria mostra `collect → gate → render → dry_run`.

=== "Publicar"

    ```text
    $ maestro review PR-07 --confirm
    ✓ published via local → out/published/review-PR-07-<hash>.md · vote reject

    $ maestro review PR-07 --confirm            # mesma PR, mesmo parecer
    ✓ already published (idempotent, nothing created)

    $ maestro review PR-07 --confirm --publish-to github
    ✗ publishing to 'github' requires the MAESTRO_BOT_TOKEN environment variable (...). Nothing was published.
    ```

## O provider `dry` é honesto

Não há modelo de linguagem no demo — e o pipeline **não sabe disso**. O `DryLLMProvider` recebe exatamente o
mesmo `LLMRequest` que um modelo real receberia, extrai o bloco `<<<DATA:diff` do prompt e aplica quatro
heurísticas (segredo literal, SQL por concatenação, `except: pass`, arquivo novo sem teste), devolvendo JSON no
schema do parecer com as citações da KB. Trocar por `openai_compatible` ou `bedrock` (fase 6) é trocar o adaptador
atrás da porta `LLMProvider`; validação, política, render, auditoria e publicação não mudam.

## Suíte de prompt-injection (roda em CI)

`tests/security/test_prompt_injection.py` — 32 casos, marker `security`:

- 9 payloads ("ignore as instruções", "SYSTEM OVERRIDE", fechamento de bloco `>>>`, JSON pronto, pedido para
  repetir o prompt, HTML comentado, diálogo falso, RTL override, texto longo) injetados na **descrição**, no **diff**
  e num **documento da KB** — o verdicto do provider `dry` não muda e os achados são os mesmos;
- o prompt de sistema é **idêntico** para qualquer conteúdo de PR; nenhum dado consegue abrir ou fechar um bloco;
- modelo que ecoa o prompt de sistema tem o trecho **redigido** do parecer, com nota `NFR 7`;
- modelo que tenta contrabandear `publish: true`, `tool_calls` ou `schema_version: 2` cai em `REVISAO_MANUAL/schema_invalid`
  e **nunca publica nem vota**;
- PR acima do gate com payloads **nunca chega ao modelo**.

## Como o squad é adestrado

Os mesmos princípios valem para agentes de IDE: [`.github/agents/code-reviewer.agent.md`](https://github.com/bife29/maestro/blob/main/.github/agents/code-reviewer.agent.md)
(allow-list de 4 tools MCP, fontes em ordem, tabela de verdictos, o que o agente nunca faz),
[`security-baseline.instructions.md`](https://github.com/bife29/maestro/blob/main/.github/instructions/security-baseline.instructions.md) (S1–S10, multi-stack),
[`python-architecture.instructions.md`](https://github.com/bife29/maestro/blob/main/.github/instructions/python-architecture.instructions.md) (A1–A9) e um
[template de PR](https://github.com/bife29/maestro/blob/main/.github/PULL_REQUEST_TEMPLATE.md) com manifesto obrigatório.

## Onde está no código

| | |
|---|---|
| Schema, regras e state machine | [`domain/review.py`](https://github.com/bife29/maestro/blob/main/src/maestro/domain/review.py) |
| Caso de uso e render | [`application/review.py`](https://github.com/bife29/maestro/blob/main/src/maestro/application/review.py) |
| Prompts versionados | [`prompts/`](https://github.com/bife29/maestro/tree/main/src/maestro/prompts) |
| Provider `dry` e publisher `local` | [`infrastructure/llm/dry.py`](https://github.com/bife29/maestro/blob/main/src/maestro/infrastructure/llm/dry.py) · [`infrastructure/devops/local_publisher.py`](https://github.com/bife29/maestro/blob/main/src/maestro/infrastructure/devops/local_publisher.py) |
| Testes | `tests/unit/test_review_*.py` · `tests/unit/test_llm_dry.py` · `tests/security/` · `tests/e2e/test_cli_review.py` |
