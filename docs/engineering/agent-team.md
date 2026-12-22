# Equipe de agentes do Claude Code

## Quem faz o quê

| Agente | Responsabilidade | Entrega |
|---|---|---|
| [`woff-backend`](../../.claude/agents/woff-backend.md) | Parsers, ingestão, watchdog, SQLite, RPG e CLIs | Código e testes |
| [`woff-frontend`](../../.claude/agents/woff-frontend.md) | Telas em PySide6/Qt Widgets | Código, testes e capturas |
| [`woff-ux-designer`](../../.claude/agents/woff-ux-designer.md) | Fluxos, estados, textos e acessibilidade | Especificações e revisões |
| [`woff-team-monitor`](../../.claude/agents/woff-team-monitor.md) | Progresso, avaliação e substituição dos três acima | Relatório e nova definição |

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
Use o woff-team-monitor para revisar a equipe.
```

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
- Aguardando: nada | quem e o quê
```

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

## Histórico

Os limites numéricos são um ponto de partida e devem ser revistos depois das
primeiras dez tarefas.

| Data | Agente | Versão | Pontuação | Causa e decisão | Evidência |
|---|---|---|---|---|---|
| 2026-12-22 | Todos | 1 | Não avaliado | Criação da equipe | Sem tarefas executadas |
