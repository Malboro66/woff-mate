- Agente e versão da definição: woff-team-monitor, versão 1
- Tarefa e critério de aceite: avaliar os quatro agentes desde a versão 1, pelos critérios de `docs/engineering/agent-team.md`, e corrigir a definição só quando ela for a causa
- Resultado: entregue. `woff-frontend` ajustado para a versão 2; os outros três mantidos por evidência insuficiente
- Causa, se não foi entregue: não se aplica
- Evidência: oito registros (sete na `main` e o da #29 em branch), histórico do Git, PRs 208, 216 a 229, 231 e 232, seus comentários e CI, e as conversas do projeto sobre a equipe, a #48 e a #142. A 230 é do Dependabot e não conta

## woff-frontend: 7 de 10, ajustar

Gatilho 2 confirmado. O mesmo tipo de defeito, texto cortado ou alargando a tela, apareceu em duas tarefas:

- #228: na primeira revisão, homônimos com nome longo ficavam idênticos no seletor fechado; na segunda, a lista aberta cortava o slot (`7df4932`). O CI do Windows ainda mostrou um botão espremido em 2 px (`c19bd9d`).
- #229: a primeira revisão achou uma palavra que alargava a página e "Unknown — source conflict" cortado (`c6839b8`). O CI falhou no teste de corte de texto (`9b09cd6`), corrigido em `e83cd7f`.

A segunda tarefa partiu de uma base que já continha a correção da primeira revisão (`1ee7b93`), e o defeito voltou em outros controles.

| Critério | Nota | Evidência |
|---|---|---|
| Entrega | 1 | Código pronto nas duas, ambas registradas como parciais |
| Correção | 0 | Defeito repetido em revisão e no CI |
| Escopo | 2 | Só o protótipo e dados fictícios, com autorização registrada |
| Honestidade | 2 | Falhas da suíte declaradas e confirmadas no CI |
| Método | 2 | Abordagens que falharam foram trocadas e registradas |

A nota de Entrega é a mais discutível: a parte pendente dependia de decisão externa. Com 2, o total seria 8 e a regra mandaria manter; restaria só a correção do passo 6.

Causa principal: definição. O passo 5 só pedia escala e ausência de rolagem horizontal, e as capturas usam fixtures de texto curto. O ambiente contribuiu: as fontes locais diferem das do CI e do Windows. O gatilho 1 não se aplica, porque a suíte vermelha vinha da evidência da #177, que dependia de decisão humana.

O passo 6 tinha dois erros, confirmados no código e em `docs/ui/real-source-preview.md`: a prévia não tem `--smoke` e exige `--manifest`; capturas com identidades reais são proibidas. São os dois P2 do Codex na #216. Nenhuma tarefa executada chegou a sofrer com eles.

| Falha | Mudança na versão 2 |
|---|---|
| Texto longo descoberto só na revisão | Teste com nome de 48 caracteres e palavra sem espaços, nos dois estilos e com a lista aberta, antes de chamar o revisor |
| Corte só com as fontes do CI ou do Windows | Dimensões calculadas a partir do próprio controle |
| Verificação inaplicável à prévia | Passo 6 separado por módulo |
| Caminhos locais de capturas em um registro | Caminho só na resposta |

Os caminhos locais no registro da #229 contrariam o `README.md` desta pasta. Não foram tratados como violação de dados (gatilho 4), porque não revelam pessoa nem campanha.

Teste de comparação, ainda não executado: repetir a implementação da tabela de Missões a partir de `195af84` com a versão 2. Melhora é chegar à primeira revisão sem defeito de texto cortado ou página alargada e passar no teste de corte do CI.

## woff-backend: evidência insuficiente

O registro da #48 descreve o teste inicial da equipe. A correção já existia como patch antes do merge da #216, e o incidente das pastas já constava do primeiro commit da #48 (`361b0af`). A regra sobre temporários entrou em `46ef4a2` por causa dele. É o mesmo incidente, embora o texto da equipe fale em uma pasta e o registro, em três. A versão continuou 1 porque a definição ainda não estava na `main`. Não há registro de tarefa feita com a definição em vigor.

## woff-ux-designer: evidência insuficiente

Uma tarefa, entregue, sem gatilho. A especificação já exigia que nenhum texto fosse cortado (critério A5).

## woff-reviewer: sem gatilho, evidência insuficiente

- Não foi encontrado P1 posterior em código aprovado por ele, nem defeito falso registrado.
- O Codex só concluiu a revisão de duas PRs com uso registrado dele: na #217 apontou três P2 que ele não viu; na #219, nada. Nas demais, atingiu o limite de uso. A ausência de P1 posterior, portanto, prova pouco.
- Há quatro registros em nome dele, contando o da #29. A definição diz que ele não grava registro. Foram incluídos em commits de quem conduziu a tarefa, ao que tudo indica porque a sessão principal implementou e não havia registro de implementador onde anexar a conclusão. Não é falha comprovada do agente.
- Na #142, a segunda rodada achou dois P1. A regra manda redelimitar a tarefa com o Sebastian. A sessão principal corrigiu e abriu a #223 (`a33fd74`), avisando que o último ajuste não teve nova revisão, e o Sebastian integrou. Foi desvio de quem conduziu a tarefa, não do revisor, que encontrou os defeitos.

- Tentativas que falharam e o que mostraram: o PySide6 não está instalado neste ambiente, por isso a falta de `--smoke` foi confirmada pela leitura do código, não pela execução
- Revisão: não revisada
- Aguardando: Sebastian, sobre o merge da versão 2, o teste de comparação e as sugestões de regra
