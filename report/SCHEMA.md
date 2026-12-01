# ARKOS Engine — formato do relatório (v1.0)

Toda entrega da ARKOS vira um JSON neste formato. O gerador transforma em site local:

```bash
node arkos-report.mjs resultado.json --out reports/<pasta>
```

Sai `reports/<pasta>/index.html` + `assets/` (CSS, JS, fontes, favicon) + `report.json` (a fonte, para refazer). Abre direto do disco, sem servidor e sem internet. Em código: `import { renderReport } from "./arkos-report.mjs"` devolve o HTML.

## Topo

| Campo | Obrigatório | O que é |
|---|---|---|
| `title` | sim | Título grande. Diz o que foi feito: "Setup guiado da operação orgânica" |
| `kind` | não | Tipo da entrega, vira o selo à direita do cabeçalho: `Setup guiado`, `Pesquisa`, `Plano`, `Auditoria`, `Relatório` |
| `lead` | não | 2–4 frases: o que é, o tamanho (passos, fases), o que a ARKOS fez e o que fica com você |
| `breadcrumb` | não | Trilha, ex.: `["ARKOS Engine", "Orgânico"]` |
| `meta` | não | Até 4 cartões `{ "label", "value" }`: produto, mercado, data, cliente… |
| `date`, `run`, `id`, `lang` | não | Data por extenso, id da execução, id do relatório (guarda o checklist), idioma (`pt-BR`) |
| `sections` | sim | Lista de seções. Cada uma entra no sumário e no trilho lateral |

Seção: `{ "title", "kicker"?, "id"?, "blocks": [...] }`. `title` é o item do sumário; `kicker` é o rótulo pequeno acima do título.

## Blocos

Todo texto aceita markdown de linha: `**negrito**`, `*itálico*`, `` `código` ``, `[link](url)`. Parágrafos separados por linha em branco (`\n\n`). Todo o resto é escapado (sem HTML cru).

| `type` | Campos | Uso |
|---|---|---|
| `text` | `text` | Parágrafos |
| `heading` | `text` | Subtítulo dentro da seção |
| `list` | `items[]`, `ordered`? | Lista simples |
| `callout` | `text`, `label`?, `tone`? (`ok`, `warn`, `err`) | Regra, alerta, conclusão |
| `kpis` | `items[]` de `{ value, label }` | Números de destaque |
| `split` | `columns[]` de `{ label, items[], dark? }` | Quem faz o quê. A primeira coluna sai escura |
| `table` | `columns[]`, `rows[][]`, `caption`? | Comparações, decisões |
| `steps` | `phases[]` de `{ title, note?, steps[] }` ou `items[]` | Passos com status |
| `code` | `code`, `lang`?, `title`? | Comandos, com botão Copiar. Em `sh`, linhas com `$ ` ganham o prompt |
| `checklist` | `items[]` | Caixas que o leitor marca; ficam salvas no navegador |
| `sources` | `items[]` de `{ title, url, note? }` | Fontes pesquisadas e arquivos |
| `ofertas` | `items[]` de cartão de oferta (abaixo) | Ranking de produto/oferta achado pelos anúncios: um cartão por oferta |
| `placar` | `grupos[]` de `{ titulo, items[] de { id, nome, nota, blocos[] de { sigla, v } } }`, `legenda`? | Placar em barras por país, com link para o cartão (`#id`) |

Tabelas viram cartões abaixo de 1100 px: nunca há rolagem lateral.

### Cartão de oferta (`ofertas.items[]`)

```json
{ "id": "of-br-1", "rank": 1, "nome": "Kit Inglês Visual", "sub": "idiomas · página Fluente com Legenda", "nota": 27,
  "nums": [{ "label": "Preço atual → recomendado", "value": "R$37,90 → manter" }],
  "porque": "Por que está aqui (parágrafos).", "risco": "Risco principal.",
  "blocos": [{ "nome": "A · Demanda", "v": 5 }],
  "perde": "Bump ou upsell visível; Recompra ou coleção.",
  "links": [{ "tipo": "Biblioteca de Anúncios", "url": "https://...", "texto": "Todos os anúncios ativos", "nota": "61 anúncios lidos" },
            { "tipo": "Upsell, downsell, obrigado", "texto": "Não aparecem sem comprar." }] }
```

- `nums`: os 8 números fixos (preço atual e recomendado, anúncios ativos, curtidas, anúncio mais antigo, criativos novos em 30 dias, formatos, faturamento baixo/médio/alto, vendas/mês).
- `blocos`: nota 0 a 5 por bloco (A a F da régua `produto-ads`). `perde`: critérios perdidos por extenso, nunca 0 e 1.
- Link sem `url` vira texto: use para dizer o que não dá para ver de fora (upsell só depois da compra).
- Quem gera esse JSON a partir da coleta: `skills/arkos/arkos-produto-ads/scripts/montar.py`.

### Passo

```json
{ "title": "Conectar a conta do Instagram", "status": "waiting", "owner": "voce", "when": "dia 2", "detail": "Precisa do login do dono da conta." }
```

- `status`: `done` (concluído) · `running` (executando: o rotor gira, pá Volt) · `queued` (na fila) · `waiting` (aguardando você) · `error` (falhou)
- `owner`: `arkos` · `voce` · ou um nome livre
- O cartão de **Andamento** no topo conta os passos de todas as seções sozinho.

## Regras de escrita para o Claude

1. O título diz o que foi entregue; o `lead` diz o tamanho e quem faz o quê.
2. Uma seção por pergunta que o leitor faria: "o que você faz hoje", "o que a ARKOS faz sozinha", "o que fica com você e por quê", "os passos", "fontes".
3. Nada inventado: número sem fonte não entra; fonte pesquisada vai em `sources`.
4. Decisão com custo, publicação ou exclusão é sempre `owner: "voce"` com `status: "waiting"`.
5. Português do Brasil, frases curtas, sem hype.

Exemplo completo: `examples/setup-guiado-arkos.json`.

## Relatório completo, detalhe por detalhe (regra de extrema importância, 2026-11-23)

Vale para VIP e membro (engine/REGRAS-ACESSO-E-SIGILO.md). Objetivo: o cliente executa sozinho, sem contratar outro serviço. Tamanho grande não é problema; faltar detalhe é.

Toda entrega de trabalho (plano, auditoria, campanha, setup) marca cada seção obrigatória com o campo `papel`. As 7 são obrigatórias:

| `papel` | O que tem que ter |
|---|---|
| `diagnostico` | Situação atual **com números**, o que está errado e por quê |
| `plano` | Passo a passo executável sem ajuda: o que fazer, onde clicar, configuração, custo, tempo, quem faz (bloco `steps` ou lista numerada com 3+ passos) |
| `material` | Material pronto: copy, roteiros, estrutura de campanha, públicos, orçamentos, e-mails e mensagens **escritos**, não descritos |
| `numeros` | Metas, benchmarks, limites de corte (pausar/escalar), conta de custo e retorno (`kpis` ou `table` com números) |
| `riscos` | O que pode dar errado, como perceber, o que fazer (plano B) |
| `cronograma` | 7, 30 e 90 dias, com bloco `checklist` marcável no site |
| `medicao` | Métricas, onde ver, frequência |

```json
{ "title": "Diagnóstico", "papel": "diagnostico", "blocks": [ { "type": "kpis", "items": [ { "value": "R$ 38", "label": "CPA atual" } ] } ] }
```

O `arkos-gate` (`scripts/relatorio_completo.py`) **reprova** e devolve para completar quando:

1. falta qualquer um dos 7 papéis;
2. a seção é genérica: menos de 60 palavras, ou com "a definir", "TODO", "lorem", "[preencher]";
3. o diagnóstico ou os números não têm número; o plano não tem passos; o cronograma não cobre 7, 30 e 90 dias ou não tem checklist;
4. aparece "procure um especialista", "contrate alguém", "consulte um profissional" e afins;
5. o relatório revela origem do método (limite A): link de vídeo, rede social, curso ou fórum, ou "segundo o professor", "no curso", "na aula", "aprendi com";
6. plano `membro`: aparece nome técnico de skill (limite B) ou tema do plano VIP (e-commerce, TikTok Shop, UGC, VSL, advertorial).

Fonte de dado público pesquisado na tarefa (estatística oficial, página do concorrente) pode ir em `sources`; a origem do método nunca vai.
