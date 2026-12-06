---
estimado_h: 14                 # soma do estimado das specs da tabela
real_h: 0.42                   # soma do real das mesmas specs, pelo worklog do Jira
razao: 0.03                    # real_h / estimado_h, com duas casas
planejamento_real_h: 0.42      # worklog do épico: planejamento e gestão do grupo
planejamento_previo_h:         # o prévio da estimativa aprovada; vazio sem ela
planejamento_estimado_h:       # planejamento_h da estimativa aprovada; vazio sem ela
fechado_em: 2026-12-06         # AAAA-MM-DD do fechamento; vazio = parcial, não calibra
---

# Horas — CI do plugin

Épico DEV-1. Real pelo worklog do Jira, lido em 2026-12-06; estimado pelo
`estimativa_h` das specs. Real total do grupo: 0,83h (50 min), somando as specs e o
épico.

Entram na tabela as specs com card concluído e horas lançadas. As outras vão para
"Fora da conta".

| Spec | Tipo | Estimado | Real | Desvio |
|---|---|---|---|---|
| [ci-01](01-janela-no-dia-da-mensagem.md) | fix | 2h | 0,08h | −1,92h (−96%) |
| [ci-02](02-ci-testes-e-validacao.md) | feat | 6h | 0,08h | −5,92h (−99%) |
| [ci-03](03-convencoes-de-versao-e-commits.md) | feat | 4h | 0,08h | −3,92h (−98%) |
| [ci-08](08-cadeia-de-bumps.md) | fix | 2h | 0,17h | −1,83h (−92%) |
| **Total** | | **14h** | **0,42h** | **−13,58h (−97%)** |

## Por tipo

| Tipo | Specs | Estimado | Real | Razão |
|---|---|---|---|---|
| feat | 2 | 10h | 0,17h | 0,02 |
| fix | 2 | 4h | 0,25h | 0,06 |

## Planejamento

| | Horas |
|---|---|
| Estimado (`planejamento_h` da estimativa; `—` sem ela) | — |
| Real (worklog do épico) | 0,42h |

## Fora da conta

- Horas não lançadas: ci-04 (DEV-5), ci-05 (DEV-6), ci-06 (DEV-7) e ci-07 (DEV-8),
  concluídas sem worklog, com 16h estimados. O usuário informou que o grupo inteiro
  levou 50 min, já lançados nas specs e no épico.
