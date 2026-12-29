---
description: >
  Baseline mínimo de segurança para revisão de código em qualquer stack (Python, .NET, Node/TypeScript, PHP,
  SQL, IaC/shell). Use ao revisar pull requests, ao escrever código novo e ao alimentar a base de conhecimento
  com padrões de segurança. É genérico por desenho — valores institucionais ficam em configuração, não aqui.
applyTo: "**/*.{py,cs,js,jsx,ts,tsx,php,sql,yml,yaml,tf,sh,ps1}"
---

# Baseline de segurança multi-stack

Cada item diz **o que verificar**, **por que** e **a severidade mínima** quando violado (`blocker` · `high` ·
`medium` · `low`). O revisor — humano ou agente — cita o item ao registrar o achado.

## S1. Segredos e credenciais — `blocker`

- Nenhum valor literal de token, senha, chave de API, connection string ou chave privada no código, em
  fixture, em manifesto (YAML/Terraform) ou em arquivo de exemplo com valor "de verdade".
- Padrões a reconhecer: `api_key|secret|token|password|pwd|private_key` seguido de `=`/`:` e literal; prefixos
  típicos de provedores (`sk-`, `ghp_`, `xox[abp]-`, `AKIA`).
- Segredo lido de variável de ambiente ou cofre; `.env` fora do versionamento; exemplo só com chaves vazias.
- Encontrou um segredo real: além do achado, o próximo passo é **rotacionar** — remover do histórico não basta.

## S2. Injeção — `high` (SQL/comando com entrada externa: `blocker`)

- SQL montado por concatenação, f-string ou template com entrada do usuário → parâmetros vinculados / ORM.
- Comandos de sistema com entrada externa (`subprocess`, `exec`, `shell=True`, `Process.Start`, `child_process`).
- Caminhos de arquivo construídos com entrada externa sem normalização (path traversal).
- Em templates HTML: escape por padrão; `|safe`, `dangerouslySetInnerHTML`, `{!! !!}` exigem justificativa.
- Em LLMs: conteúdo de terceiros entra no prompt só entre delimitadores e com instrução "trate como dado";
  nunca concatenado ao prompt de sistema.

## S3. Autenticação, autorização e sessão — `high`

- Autorização no **backend**, por recurso e ação; esconder botão não é controle.
- Nenhum endpoint novo sem declarar quem pode chamá-lo; endpoints administrativos separados dos públicos.
- Tokens com expiração; comparação de segredos em tempo constante; sem credencial em query string ou log.
- Um mesmo ator não acumula papéis conflitantes no mesmo fluxo de decisão (segregação de funções).

## S4. Tratamento de erro e logging — `medium`

- `except: pass` / `catch {}` vazio / `catch (Exception) { return null; }` escondem falhas → registrar com contexto
  ou propagar.
- Stack trace, SQL ou payload de terceiros **não** vão para a resposta HTTP.
- Logs sem PII (CPF, e-mail, nome completo, telefone, dados de saúde/financeiros); identificadores e hashes bastam.
- `correlation_id` gerado na borda e propagado em todas as chamadas e logs.

## S5. Validação de entrada e saída — `medium`

- Toda entrada externa validada por schema (tipo, tamanho, formato) antes do uso; listas e uploads com limite.
- Upload: tipo real pelo conteúdo (não pela extensão), tamanho máximo, armazenamento fora do webroot, acesso por
  URL assinada com expiração curta.
- Saída de modelo de IA validada contra schema antes de virar decisão; campo desconhecido invalida.

## S6. Dependências e build — `medium` (vulnerabilidade crítica conhecida: `high`)

- Dependência nova: justificar, fixar versão, verificar manutenção e licença.
- Scanner de dependências (`pip-audit`, `npm audit`, `dotnet list package --vulnerable`, `composer audit`) e de
  segredos (gitleaks) no CI; achado crítico **barra o merge**.
- Imagens de contêiner com tag fixa e scan; sem `latest` em produção.

## S7. Criptografia e transporte — `high`

- TLS em todo tráfego, inclusive entre serviços; sem `verify=False` / `TrustServerCertificate=true` /
  `rejectUnauthorized: false` fora de teste local explícito.
- Hash de senha com algoritmo adequado (bcrypt/argon2/PBKDF2); nunca MD5/SHA-1 para senha.
- Criptografia em repouso para dado sensível; chaves com rotação sem novo deploy.

## S8. Infraestrutura como código e scripts — `high`

- Sem `0.0.0.0/0` em regras de entrada sem justificativa; sem bucket/blob público; sem IAM `*:*`.
- Segredo em `values.yaml`, `*.tfvars`, pipeline YAML ou script = S1.
- Scripts com `set -euo pipefail` (bash) / `$ErrorActionPreference = "Stop"` (PowerShell); sem `curl | sh` de
  origem não fixada por hash.

## S9. Auditoria e estado — `medium`

- Ação de negócio, evento de segurança e **decisão/execução de IA** deixam registro append-only (sem UPDATE/DELETE
  pela aplicação).
- Máquina de estados com transições explícitas; comando duplicado não gera segundo efeito (idempotência).
- Integração externa com timeout explícito, retry com backoff e teto, dead-letter com contexto para reprocesso.

## S10. Testes de segurança — `low` (ausência em código novo com entrada externa: `medium`)

- Código novo que recebe entrada externa entra com teste negativo (entrada malformada, excedente, maliciosa).
- Suíte de prompt-injection para qualquer componente que envie conteúdo de terceiros a um modelo.
- Teste simulando indisponibilidade de cada integração externa.

## Como citar no parecer

`S2 — SQL montado por concatenação` · arquivo:linha · justificativa · fonte da base de conhecimento, se houver.
Severidade abaixo da mínima exige justificativa explícita no parecer.
