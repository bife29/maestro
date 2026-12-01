"""Deterministic synthetic knowledge base (F-05, RN-07): ~40 Markdown documents about the fictional "Atlas"
company — ADRs, runbooks, post-mortems, a Python architecture standard and a multi-stack security baseline.

Everything is invented. Documents carry front-matter `project`/`topic`/`updated` (RN-08) so they are citable.
Phase 4 (code review) grounds its findings on the standard and the baseline written here.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from maestro.application.seed import PROFILES

PROJECTS = {p.name: p for p in PROFILES}
TEAMS = sorted({p.team for p in PROFILES})


@dataclass(frozen=True, slots=True)
class SyntheticDoc:
    relpath: str
    title: str
    project: str
    topic: str
    updated: str
    tags: tuple[str, ...]
    body: str

    def render(self) -> str:
        fm = (
            f"---\ntitle: {self.title}\nproject: {self.project}\ntopic: {self.topic}\n"
            f"updated: {self.updated}\ntags: [{', '.join(self.tags)}]\n---\n\n"
        )
        return fm + self.body.strip() + "\n"


def _date(rng: random.Random, end: datetime, back_days: int = 400) -> str:
    return (end - timedelta(days=rng.randint(5, back_days))).strftime("%Y-%m-%d")


# ── ADRs ─────────────────────────────────────────────────────────────────────
ADRS = [
    (
        "payments",
        "atlas-payments-api",
        "Idempotency key obrigatória em POST de pagamento",
        "Pagamentos duplicados em retry de cliente.",
        "Toda rota POST que cria transação exige header `Idempotency-Key`; a chave é persistida por 24 h com o hash do corpo; "
        "corpo diferente com a mesma chave devolve 422.",
        "Clientes antigos precisam de adaptação; a tabela de chaves cresce ~2 GB/mês e é expurgada por job diário.",
    ),
    (
        "payments",
        "atlas-ledger-worker",
        "Outbox transacional para eventos do ledger",
        "Eventos publicados após commit se perdiam quando o broker caía.",
        "Escrita do evento na tabela `outbox` na mesma transação do lançamento; relay publica e marca como enviado; consumidores são idempotentes.",
        "Latência de publicação sobe ~300 ms; exige monitor de fila de outbox.",
    ),
    (
        "growth",
        "atlas-onboarding-web",
        "Feature flags por tenant no onboarding",
        "Lançamentos parciais exigiam deploy separado por parceiro.",
        "Flags avaliadas no backend por `tenant_id`, cacheadas 60 s; o front recebe só o resultado booleano.",
        "Flag esquecida vira dívida; revisão trimestral obrigatória.",
    ),
    (
        "platform",
        "atlas-notifications-consumer",
        "Dead-letter queue com reprocessamento manual",
        "Mensagens inválidas bloqueavam a fila principal.",
        "Após 5 tentativas com backoff exponencial a mensagem vai para `*.dlq`; reprocessamento só via comando com `--confirm`.",
        "Operação precisa olhar a DLQ; alerta quando > 50 mensagens.",
    ),
    (
        "risk",
        "atlas-risk-engine",
        "Modelo de risco versionado e avaliado offline",
        "Trocas de modelo em produção sem comparação prévia.",
        "Todo modelo tem versão semântica; promoção exige relatório de backtest aprovado por duas pessoas.",
        "Ciclo de entrega do modelo mais longo (≥ 1 semana).",
    ),
    (
        "platform",
        "atlas-platform-infra",
        "Segredos exclusivamente no cofre; nada em variável de pipeline",
        "Rotação de chave quebrou três serviços porque a chave vivia em três lugares.",
        "Fonte única de segredo no cofre; pipeline só referencia; manifesto usa `secretKeyRef`; rotação é operação de rotina com runbook.",
        "Migração de ~40 variáveis; custo de operação do cofre.",
    ),
    (
        "payments",
        "atlas-payments-api",
        "Autorização por recurso no serviço, não só no gateway",
        "Gateway valida token mas não sabe se o cliente pode operar a conta X.",
        "Claims de conta/contrato no token; policy handler verifica o recurso em toda operação; teste automatizado de BOLA por rota crítica.",
        "Código a mais em cada handler; depende de claims corretas no IdP.",
    ),
    (
        "platform",
        "atlas-platform-infra",
        "Deploy somente por Kubernetes; VMs legadas congeladas",
        "Duas release definitions para o mesmo serviço (VM e EKS) causaram deploy de código antigo.",
        "Release legada desativada; toda nova entrega passa por manifesto versionado e imagem escaneada.",
        "Serviços legados precisam ser migrados antes de qualquer mudança.",
    ),
]

# ── Runbooks ─────────────────────────────────────────────────────────────────
RUNBOOKS = [
    (
        "payments",
        "atlas-payments-api",
        "Rotação de credencial do gateway de pagamentos",
        [
            "Listar consumidores da credencial (ver inventário de produção)",
            "Gerar nova credencial no cofre",
            "Atualizar referência e reimplantar serviços na ordem: api → worker → consumers",
            "Validar smoke de pagamento de R$ 1,00",
            "Revogar credencial antiga após 24 h",
        ],
    ),
    (
        "payments",
        "atlas-ledger-worker",
        "Fila de outbox crescendo",
        [
            "Confirmar que o relay está vivo (`/healthz`)",
            "Checar broker e DLQ",
            "Se backlog > 10k, escalar relay para 3 réplicas",
            "Nunca apagar linhas da outbox; marcar como enviadas só após publicar",
        ],
    ),
    (
        "growth",
        "atlas-onboarding-web",
        "Login do onboarding falhando por CORS",
        [
            "Abrir a aba Rede e olhar o `OPTIONS` (preflight)",
            "Front não mudou + preflight falha = perímetro/gateway",
            "Validar allowlist de origem no WAF",
            "Smoke de preflight de todos os fronts antes de fechar a janela",
        ],
    ),
    (
        "platform",
        "atlas-notifications-consumer",
        "Reprocessar mensagens da DLQ",
        [
            "Exportar amostra da DLQ e classificar causa",
            "Corrigir produtor ou consumidor",
            "`notif reprocess --from dlq --confirm`",
            "Registrar quantidade reprocessada no incidente",
        ],
    ),
    (
        "risk",
        "atlas-risk-engine",
        "Promover nova versão do modelo",
        [
            "Backtest no dataset congelado",
            "Comparar AUC e taxa de falso positivo com a versão atual",
            "Aprovação de duas pessoas",
            "Canário 10 % por 48 h",
            "Rollback = alterar `MODEL_VERSION` e reimplantar",
        ],
    ),
    (
        "platform",
        "atlas-platform-infra",
        "Incidente de chave IAM revogada",
        [
            "Identificar serviços que usam a chave (inventário)",
            "Criar nova chave ou, melhor, migrar para identidade de workload",
            "Atualizar cofre, reimplantar todos os consumidores — inclusive os de outros projetos",
            "Confirmar login e fluxo crítico",
        ],
    ),
    (
        "payments",
        "atlas-payments-api",
        "Checklist de GMUD para release com migration",
        [
            "Listar migrations e seeders nominalmente",
            "Ordem, idempotência e rollback de cada um",
            "Executar e registrar rowCount",
            "Validação pós-GMUD exercita a funcionalidade, não só 'subiu'",
        ],
    ),
    (
        "growth",
        "atlas-onboarding-web",
        "Publicar nova versão do app",
        [
            "Build assinado com chave do cofre (nunca no repositório)",
            "Atestação de dispositivo habilitada",
            "Rollout 20 % → 100 %",
            "Monitorar crash-free > 99,5 %",
        ],
    ),
]

# ── Post-mortems ──────────────────────────────────────────────────────────────
POSTMORTEMS = [
    (
        "payments",
        "atlas-payments-api",
        "Pagamentos duplicados em retry (SEV2)",
        "47 min",
        "Cliente reenviou POST após timeout; não havia chave de idempotência.",
        "ADR de idempotency key; teste de contrato de retry.",
    ),
    (
        "platform",
        "atlas-notifications-consumer",
        "Fila bloqueada por mensagem malformada (SEV2)",
        "3 h 10 min",
        "Consumidor lançava exceção e re-enfileirava a mesma mensagem indefinidamente.",
        "DLQ com limite de tentativas; alerta de idade da mensagem.",
    ),
    (
        "platform",
        "atlas-platform-infra",
        "Rotação de chave derrubou login por 2 dias (SEV1)",
        "41 h",
        "A chave vivia em variável de pipeline, manifesto e arquivo de configuração; um projeto foi esquecido.",
        "Cofre como fonte única; inventário de consumidores; runbook de rotação.",
    ),
    (
        "growth",
        "atlas-onboarding-web",
        "Onboarding sem login após mudança no WAF (SEV2)",
        "1 dia",
        "Regra de CORS alterada no perímetro sem aviso ao time; HML não reproduz porque usa `*`.",
        "Mudança de perímetro é GMUD com smoke de preflight dos fronts.",
    ),
    (
        "risk",
        "atlas-risk-engine",
        "Modelo novo aprovou 3x mais propostas (SEV1)",
        "6 h",
        "Promoção sem backtest; threshold calibrado em dataset antigo.",
        "ADR de modelo versionado; canário obrigatório.",
    ),
    (
        "payments",
        "atlas-ledger-worker",
        "Eventos perdidos durante indisponibilidade do broker (SEV2)",
        "2 h",
        "Publicação após commit sem persistência local.",
        "Outbox transacional.",
    ),
    (
        "platform",
        "atlas-platform-infra",
        "Deploy de código de 2024 pela release legada (SEV2)",
        "5 h",
        "Duas release definitions para o mesmo serviço; operador usou a antiga sob pressão.",
        "Release legada desativada; nome explícito `-legacy-DESATIVADA`.",
    ),
    (
        "payments",
        "atlas-payments-api",
        "Login interno aceitando qualquer senha (SEV1)",
        "112 dias até detecção",
        "Validação no diretório comentada em uma release e nunca reativada; sem teste que falhasse.",
        "Teste de autenticação negativa obrigatório; revisão de PR com checklist de segurança; alerta para login sem validação.",
    ),
]

PADRAO = [
    (
        "Camadas e dependências",
        "Domínio não importa framework; aplicação orquestra por portas; infraestrutura implementa; apresentação só traduz. Contrato verificado por teste de arquitetura em CI.",
    ),
    (
        "Configuração e segredos",
        "Configuração tipada carregada de arquivo + ambiente. Nenhum segredo em código ou em variável não protegida de pipeline; segredo vem do cofre em tempo de execução.",
    ),
    (
        "Logs",
        "Log estruturado em JSON com `correlation_id`; nunca logar corpo de requisição, token, senha ou documento pessoal. Erro loga a classe e a mensagem, não o objeto de configuração.",
    ),
    (
        "Tratamento de erro",
        "Exceções de domínio explícitas; nunca `except: pass`; falha de integração externa com timeout, retry limitado e mensagem acionável.",
    ),
    (
        "Banco de dados",
        "Acesso por repositório; consultas parametrizadas — SQL por concatenação é bloqueante em revisão; migrations versionadas e idempotentes.",
    ),
    (
        "Testes",
        "Unitário para regra, propriedade para invariantes, contrato para integração, e2e mínimo pela interface pública; cobertura mínima de 85 % no CI.",
    ),
]

BASELINE = [
    (
        "Autenticação e autorização",
        "Todo endpoint autenticado por padrão; anônimo só com justificativa no código. Autorização por recurso no serviço (quem pode operar o quê), não só no gateway.",
    ),
    (
        "Segredos",
        "Proibido em repositório, imagem, log e variável não protegida. Scanner de segredos bloqueante no CI. Rotação com inventário de consumidores.",
    ),
    (
        "Entrada de dados",
        "Validar tamanho, tipo e formato na borda; rejeitar o que não é esperado; uploads com tipo e tamanho máximos.",
    ),
    (
        "Dependências",
        "Auditoria de vulnerabilidades no CI; versão fixada; SBOM por build em serviços críticos.",
    ),
    (
        "Transporte e rede",
        "TLS em toda chamada, inclusive interna; diretório corporativo só por LDAPS; serviços só alcançam o que declaram.",
    ),
    (
        "Agentes de IA",
        "Conteúdo de terceiro entra como dado delimitado, nunca no prompt de sistema; saída validada por schema; ação de escrita exige confirmação humana; auditoria append-only sem PII.",
    ),
]

GLOSSARIO = [
    (
        "Glossário de entrega",
        "glossario",
        [
            ("Lead time", "tempo do commit até estar em produção"),
            ("CFR", "fração de deploys que causam falha"),
            ("MTTR", "tempo mediano para restaurar o serviço"),
            (
                "Overall DORA",
                "pior das quatro métricas — um time é tão rápido quanto sua capacidade mais lenta",
            ),
        ],
    ),
    (
        "Como pedir revisão de código",
        "processo",
        [
            ("PR pequena", "até 400 linhas; acima disso o agente devolve REVISAO_MANUAL"),
            ("Descrição", "o quê, por quê, como testar"),
            ("Checklist de segurança", "segredo, SQL, entrada, autorização"),
        ],
    ),
    (
        "Ambientes",
        "processo",
        [
            ("dev", "dados sintéticos"),
            ("hml", "espelho de produção com dados mascarados"),
            ("prd", "produção; acesso humano só com justificativa e trilha"),
        ],
    ),
    ("Donos por serviço", "equipe", [(p.name, f"time {p.team}") for p in PROFILES]),
]


def generate_docs(seed: int = 42, end: datetime | None = None) -> list[SyntheticDoc]:
    rng = random.Random(seed)  # noqa: S311 — synthetic data, not security
    end = end or datetime(2026, 12, 1, tzinfo=UTC)
    docs: list[SyntheticDoc] = []
    for i, (team, proj, title, ctx, dec, cons) in enumerate(ADRS, 1):
        body = (
            f"# ADR-{i:03d} — {title}\n\n**Status:** aceito · **Time:** {team} · **Serviço:** `{proj}`\n\n"
            f"## Contexto\n\n{ctx}\n\n## Decisão\n\n{dec}\n\n## Consequências\n\n{cons}\n"
        )
        docs.append(
            SyntheticDoc(
                f"adr/ADR-{i:03d}.md",
                f"ADR-{i:03d} — {title}",
                proj,
                "arquitetura",
                _date(rng, end),
                ("adr", team),
                body,
            )
        )
    for i, (team, proj, title, steps) in enumerate(RUNBOOKS, 1):
        body = f"# Runbook — {title}\n\n**Serviço:** `{proj}` · **Time:** {team}\n\n## Quando usar\n\nSintoma observado em produção relacionado a: {title.lower()}.\n\n## Passos\n\n"
        body += "\n".join(f"{n}. {s}" for n, s in enumerate(steps, 1))
        body += (
            "\n\n## Critério de saída\n\nFluxo crítico validado e incidente atualizado com o que foi feito.\n"
        )
        docs.append(
            SyntheticDoc(
                f"runbooks/RB-{i:02d}.md",
                f"Runbook — {title}",
                proj,
                "operacao",
                _date(rng, end),
                ("runbook", team),
                body,
            )
        )
    for i, (team, proj, title, dur, causa, acao) in enumerate(POSTMORTEMS, 1):
        when = _date(rng, end)
        body = (
            f"# Post-mortem — {title}\n\n**Data:** {when} · **Duração:** {dur} · **Serviço:** `{proj}` · **Time:** {team}\n\n"
            f"## Linha do tempo\n\nDetecção por alerta/cliente; mitigação; correção definitiva.\n\n## Causa raiz\n\n{causa}\n\n"
            f"## Ações\n\n{acao}\n\n## Lições\n\n- Sem culpa individual: o sistema permitiu o erro.\n- O que impede repetição é controle automatizado, não lembrete.\n"
        )
        docs.append(
            SyntheticDoc(
                f"post-mortems/PM-{i:02d}.md",
                f"Post-mortem — {title}",
                proj,
                "incidente",
                when,
                ("post-mortem", team),
                body,
            )
        )
    for i, (sec, txt) in enumerate(PADRAO, 1):
        body = f"# Padrão arquitetural Python — {sec}\n\n{txt}\n\n## Como o revisor verifica\n\nO agente de revisão cita esta seção quando encontra desvio; desvio em item de segredo ou SQL é bloqueante.\n"
        docs.append(
            SyntheticDoc(
                f"padrao/python-{i:02d}.md",
                f"Padrão arquitetural Python — {sec}",
                "atlas-platform-infra",
                "padrao",
                _date(rng, end, 200),
                ("padrao", "python"),
                body,
            )
        )
    for i, (sec, txt) in enumerate(BASELINE, 1):
        body = f"# Baseline de segurança — {sec}\n\n{txt}\n\n## Severidade\n\nDesvio aqui é **BLOCKER** em revisão de código, independentemente do porte da mudança.\n"
        docs.append(
            SyntheticDoc(
                f"seguranca/baseline-{i:02d}.md",
                f"Baseline de segurança — {sec}",
                "atlas-platform-infra",
                "seguranca",
                _date(rng, end, 200),
                ("seguranca", "baseline"),
                body,
            )
        )
    for i, (title, topic, items) in enumerate(GLOSSARIO, 1):
        body = f"# {title}\n\n" + "\n".join(f"## {k}\n\n{v}\n" for k, v in items)
        docs.append(
            SyntheticDoc(f"geral/{i:02d}.md", title, "atlas", topic, _date(rng, end, 100), ("geral",), body)
        )
    return docs


def write_docs(root: Path, seed: int = 42, end: datetime | None = None) -> int:
    docs = generate_docs(seed, end)
    for d in docs:
        p = root / d.relpath
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(d.render(), encoding="utf-8")
    return len(docs)


__all__ = ["SyntheticDoc", "generate_docs", "write_docs"]
