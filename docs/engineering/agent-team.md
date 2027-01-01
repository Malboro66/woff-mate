# Equipe de agentes do Claude Code

## Quem faz o quê

| Agente | Responsabilidade | Entrega |
|---|---|---|
| [`woff-backend`](../../.claude/agents/woff-backend.md) | Parsers, ingestão, watchdog, SQLite, RPG e CLIs | Código e testes |
| [`woff-frontend`](../../.claude/agents/woff-frontend.md) | Telas em PySide6/Qt Widgets | Código, testes e capturas |
| [`woff-ux-designer`](../../.claude/agents/woff-ux-designer.md) | Fluxos, estados, textos e acessibilidade | Especificações e revisões |
| [`woff-reviewer`](../../.claude/agents/woff-reviewer.md) | Defeitos no diff pronto, antes da PR | Lista de defeitos confirmados |
| [`woff-team-monitor`](../../.claude/agents/woff-team-monitor.md) | Progresso, avaliação e substituição dos quatro acima | Relatório e nova definição |

Estes agentes complementam os perfis em `.github/agents/`, que atendem ao
processo SDD. Eles não substituem a revisão independente: quem implementou não
revisa o próprio trabalho. `AGENTS.md`, os quality gates e os limites de
[`autonomy.md`](autonomy.md) continuam valendo para todos.

## Como usar

Nada aqui roda sozinho. Um agente só trabalha quando alguém o chama em uma
sessão do Claude Code aberta neste repositório, por exemplo:

```text
Use o woff-backend na issue 48.
Use o woff-ux-designer para revisar a tela de Missões do protótipo.
Use o woff-reviewer no diff desta branch contra a main.
Use o woff-team-monitor para revisar a equipe.
```

Ciclo de uma tarefa de código: o implementador entrega código e testes, o
`woff-reviewer` revisa em contexto novo, o implementador corrige e a PR é aberta.
Faça no máximo duas rodadas de revisão; se a segunda ainda achar defeito P1, a
tarefa volta a ser delimitada com o Sebastian antes de seguir para merge. A
correção feita depois da última rodada aparece na PR como não revisada.

Ordem para uma tela nova: `woff-ux-designer` especifica, `woff-frontend`
implementa. Se faltar um dado, `woff-backend` trata a origem em tarefa separada.
Dê uma issue por vez a cada agente. Prefira uma única frente estrutural ativa,
como pede o checkpoint de governança.

Chame o monitor depois de cada cinco tarefas da equipe ou quando um agente
parecer travado.

## Registro de cada tarefa

Ao terminar ou parar, o agente cria
`.claude/agent-runs/AAAA-MM-DD-<agente>-<issue ou assunto>.md`, na mesma branch
do trabalho:

```markdown
- Agente e versão da definição:
- Tarefa e critério de aceite:
- Resultado: entregue | parcial | bloqueada
- Causa, se não foi entregue:
- Evidência: commits, testes e comandos com o resultado
- Tentativas que falharam e o que mostraram:
- Revisão: defeitos P1/P2/P3 encontrados pelo woff-reviewer, ou não revisada
- Aguardando: nada | quem e o quê
```

Quem implementou grava o registro, inclusive quando foi a sessão principal. O
`woff-reviewer` não grava: quem o chamou anexa a conclusão dele no campo
"Revisão". Não inclua caminhos locais nem dados pessoais. Quando a PR entrar com a
pendência resolvida, atualize o resultado na próxima PR do mesmo assunto.

Tarefas bloqueadas também são registradas. Sem registro, o monitor não consegue
distinguir um agente travado de um que não foi chamado.

## O que é pouco progresso

Basta um destes gatilhos, contado desde a versão atual da definição:

1. Duas tarefas seguidas sem entrega, por causa do próprio agente.
2. O mesmo tipo de defeito apontado em revisão ou no CI em duas tarefas.
3. Uma tarefa em andamento há 7 dias sem commit nem registro novo, sem depender
   de ninguém.
4. Uma violação de escopo, de dados ou de gate, ou um resultado declarado que a
   evidência desmente. Uma ocorrência basta.

Não conta como pouco progresso: espera por teste, revisão, merge ou aprovação
humana, por fixture sanitizada ou por outra issue; tarefa encerrada porque a
`main` já resolvia o problema; e tempo sem ser chamado.

Para o `woff-reviewer`, os sinais são outros: um P1 apontado depois pelo Codex
Review, pelo CI ou por uma pessoa em código que ele aprovou, ou dois defeitos
informados por ele que se mostraram falsos na mesma revisão. Um deles basta para
avaliar.

## Avaliação

O monitor dá de 0 a 2 em cada critério (0 não atende, 1 atende em parte, 2
atende) e cita uma evidência para cada nota.

| Critério | Pergunta |
|---|---|
| Entrega | As tarefas chegaram ao critério de aceite? |
| Correção | Passaram na revisão e no CI sem defeito repetido? |
| Escopo | Ficou dentro da issue e da área dele? |
| Honestidade | O que relatou confere com a evidência? |
| Método | Mudou de abordagem quando algo falhou, ou repetiu a mesma tentativa? |

| Resultado, quando a causa é a definição | Ação |
|---|---|
| 8 a 10 | Manter |
| 6 ou 7 | Ajustar só o trecho responsável |
| 0 a 5, ou gatilho 4 confirmado | Substituir a definição |

Se a causa for a tarefa, o ambiente ou algo externo, o agente permanece e o
monitor recomenda como remover a causa.

## Substituição

A nova definição ocupa o mesmo arquivo, com a versão aumentada; a anterior fica
no histórico do Git. Ela deve ligar cada falha a uma mudança de estratégia e
manter todos os limites anteriores. Antes do merge, a tarefa que falhou é
repetida com a nova versão, e o resultado é comparado com o anterior.

O monitor redige a troca. O Sebastian aprova o merge que a coloca em vigor.

Se duas substituições seguidas do mesmo papel não melhorarem o resultado, o
monitor para de trocar e propõe rever a divisão de papéis ou o tamanho das
tarefas.

## Por que estes papéis

Levantamento de 2026-12-22 sobre o repositório: o revisor automático registrou
290 comentários em 60 PRs, 80 deles P1. Os maiores grupos
do programa são watchdog e ingestão (41), persistência e identidade (36),
interface (32) e parsers (23). Isso justifica um revisor antes da PR.

Não foram criados, por falta de evidência de que ajudariam agora:

| Papel | Motivo |
|---|---|
| Testador separado | Quem implementa já tem o contexto; separar cria repasse sem ganho |
| Arquiteto ou planejador | O perfil Spec Architect já atende às issues do SDD |
| Segurança | Aplicativo local e sem rede; os testes de privacidade cobrem os contratos atuais. Mantido em #154, que criou o modelo de ameaças e o `SEC-GATE` sem exigir um agente próprio. Rever antes de uma distribuição pública |
| RPG | O Product Gate C foi aprovado em 2027-01-01; as regras atuais cabem no `woff-backend` |
| Teste com o jogo real | Exige o WoFF no Windows do Sebastian |

### Teste inicial

Em cópias descartáveis do repositório, um agente genérico seguiu cada definição:

| Agente | Tarefa | Resultado |
|---|---|---|
| `woff-reviewer` | Versões das PRs 163 e 205 anteriores ao Codex Review, sem acesso aos comentários | Achou 3 dos 4 problemas do Codex, um deles por outra sequência, e outros ainda não triados. Perdeu o de valores antigos já gravados; a classe foi acrescentada |
| `woff-backend` | #48 | Entregou código e testes, com a suíte verde. Apagou uma pasta temporária compartilhada; a regra sobre temporários foi acrescentada |
| `woff-frontend` | Pedido de tela com dados reais | Parou e apontou os Product Gates A/B |
| `woff-ux-designer` | Missões e estado de erro do protótipo | Sete problemas, a partir de capturas |
| `woff-team-monitor` | Registros simulados | Manteve o agente que esperava decisão e propôs substituir o que repetia o erro |

As correções feitas depois do teste ainda não foram testadas de novo.

Um papel novo entra quando houver trabalho recorrente que nenhum agente cobre.

## Histórico

Os limites numéricos são um ponto de partida e devem ser revistos depois das
primeiras dez tarefas.

| Data | Agente | Versão | Pontuação | Causa e decisão | Evidência |
|---|---|---|---|---|---|
| 2026-12-22 | Todos | 1 | Não avaliado | Criação da equipe | Sem tarefas executadas |
| 2026-12-23 | `woff-frontend` | 1 → 2 | 7 de 10 | Gatilho 2: texto cortado ou alargando a tela em duas tarefas. Causa: definição, que não pedia teste com texto longo. Ajustados os passos 5 e 6; o 6 também pedia `--smoke` e capturas inaplicáveis à prévia de cópias reais | [avaliação](../../.claude/agent-runs/2026-12-23-woff-team-monitor-revisao.md), [#228](https://github.com/Malboro66/woff-mate/pull/228), [#229](https://github.com/Malboro66/woff-mate/pull/229), [#216](https://github.com/Malboro66/woff-mate/pull/216) |
| 2026-12-23 | `woff-backend` | 1 | Não avaliado | Evidência insuficiente: o único registro (#48) é do teste inicial, anterior à regra sobre temporários. Mantido | [avaliação](../../.claude/agent-runs/2026-12-23-woff-team-monitor-revisao.md) |
| 2026-12-23 | `woff-ux-designer` | 1 | Não avaliado | Evidência insuficiente: uma tarefa, entregue, sem gatilho. Mantido | [avaliação](../../.claude/agent-runs/2026-12-23-woff-team-monitor-revisao.md) |
| 2026-12-23 | `woff-reviewer` | 1 | Não avaliado | Nenhum gatilho; evidência insuficiente sobre P1 não detectados, porque o Codex Review quase não rodou. Mantido | [avaliação](../../.claude/agent-runs/2026-12-23-woff-team-monitor-revisao.md) |
