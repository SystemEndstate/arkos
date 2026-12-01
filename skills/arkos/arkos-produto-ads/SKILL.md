---
name: arkos-produto-ads
description: Acha produto ou oferta que está escalando nos anúncios (Biblioteca de Anúncios da Meta via Apify) e entrega no padrão fixo da ARKOS - nota de 30 pontos em 6 blocos, top 10 por país, um cartão por oferta com 8 números, links da Biblioteca, top 3 anúncios mais escalados, página de venda, checkout, bump e upsell, e placar em barras. Vale para infoproduto, low ticket, dropshipping, nicho e concorrente. Use em "achar produto pelos anúncios", "ofertas escaladas", "top 10 infoprodutos", "minerar biblioteca de anúncios", "o que está vendendo no Facebook Ads", "relatório de ofertas", "winning products from ads".
status: rascunho
versao: 0.1.0
modulos: [C, 7, 8]
depende_de: [Apify (token do prestador), arkos-pesquisa, arkos-oferta, arkos-base (MCP), report (arkos-report.mjs)]
---

# arkos-produto-ads

**Princípio:** anúncio que fica no ar e é duplicado está dando dinheiro. A Biblioteca de Anúncios mostra isso de graça; o trabalho é medir com número, dar nota com régua fixa e entregar de um jeito que o prestador decide em 5 minutos.

## Entrada (perguntar o que faltar, uma vez)

tipo de produto · países (padrão BR e EUA) · faixa de preço · quantos por país (padrão 10).

## Regras que não mudam

- **Número sem fonte não entra.** Faturamento sempre em faixa (baixo / médio / alto) e marcado como estimativa: `Fat ≈ anúncios × k × s × 30 × ROAS`, com as premissas escritas no método.
- Venda nunca é pública. Prova declarada pelo anunciante ("+11 mil alunas") leva nota de confiança A–D.
- **Upsell, downsell e obrigado só aparecem depois da compra. Nunca inventar esses links.** Quando não aparecem, o cartão diz isso.
- Funil só com GET público: sem login, sem preencher checkout, sem dado pessoal.
- **Custo:** o `ads.py` estima antes de cada etapa e para acima de US$ 5. Mostre a estimativa ao prestador e só rode com `--confirmo-custo` depois do sim dele. O token é o da conta Apify do prestador (`APIFY_TOKEN`); nunca grave o token em arquivo de entrega.

## Passo a passo (scripts em `scripts/`, pasta de trabalho `workspace/<cliente>/<projeto>/ads/`)

1. **Frases.** Escreva `frases_<PAIS>.txt`, uma por linha: frases que só o tipo pedido usa ("acesso vitalício", "apostila em PDF", "instant download", "printable") e frases de preço da faixa ("R$ 27,90", "only $27"). 8 a 12 por país.
2. **Varredura.** `python ads.py varrer --pais BR --frases frases_BR.txt --pasta <ads>`. Só anúncios ativos dos últimos 90 dias, até 400 por frase.
3. **Agrupar.** `python ads.py agregar --pais BR --pasta <ads>`: junta por anunciante (anúncios, cópias do mesmo criativo, curtidas, domínio, anúncio mais antigo). Peneire à mão o que não é do tipo pedido e grave `candidatos.json` (40 a 80 no total).
4. **Tamanho.** `python ads.py totais pagina --entrada paginas.json` e `totais nicho --entrada nichos.json`: separa página grande de nicho grande.
5. **Anúncios dos finalistas.** `python ads.py anuncios --finalistas finalistas.json --pasta <ads>` (60 por página) e depois `python ads.py ofertas --finalistas finalistas.json --pasta <ads>`. Escala de cada anúncio = cópias × (1 + dias no ar / 30); os 3 maiores viram "mais escalados".
6. **Funil.** `python ads.py funil --entrada funil_in.json --pasta <ads>` com as páginas de venda de `ofertas.json` (`[{"key": page_id, "urls": [...]}]`).
7. **Nota.** Abra a página de venda de cada candidato e preencha `julgamento` (A1–F30 sem o bloco B, 1 ou 0) em `candidatos.json`, seguindo as perguntas de `regua-30.json`. O bloco B sai dos números. `python placar.py candidatos.json --ofertas <ads>/ofertas.json --top 10`. Se aparecer "sem julgamento", complete antes de seguir.
8. **Mercado.** Pesquisa de apoio (`arkos-pesquisa` ou hyperresearch quando houver): preço mais anunciado, benchmarks, faixa de faturamento. Consulte o `arkos-base` (buscar "produto low ticket anúncio escala").
9. **Relatório.** Escreva `textos.json` (formato no topo de `scripts/montar.py`): resumo com veredito, líder de cada país, preço recomendado e o que fazer agora; por oferta, preço atual → recomendado, faturamento em faixa, vendas, "por que está aqui" e "risco"; fora do top; mercado; método e limites; custo da Apify. Depois:
   `python montar.py --placar placar.json --ofertas <ads>/ofertas.json --funil <ads>/funil.json --textos textos.json --saida relatorio.json --gerar workspace/<cliente>/<projeto>/relatorio/<data-id>`
10. **Conferir e fechar.** Abra o site, confira de 360 a 1800 px (nada de rolar para os lados) e diga o caminho. No fim, mande ao prestador o prompt curto abaixo, com os valores usados, e o custo da Apify.

## O cartão (o que o gerador monta)

posição, nome, nicho, nota /30 · 8 números (preço atual → recomendado, anúncios ativos, curtidas, anúncio mais antigo, criativos novos em 30 dias, formatos, faturamento baixo/médio/alto, vendas/mês) · "por que está aqui" e "risco" · nota por bloco em barras A–F com os critérios perdidos por extenso · links: Biblioteca, 3 anúncios mais escalados (cópias, dias no ar, começo do texto), páginas de venda com "X de N anúncios levam aqui", checkout, bump, upsell, downsell, obrigado. Formato: `report/SCHEMA.md` (blocos `ofertas` e `placar`).

## Prompt curto para repetir

```text
Ache [TIPO DE PRODUTO] que mais escala em [PAÍSES], faixa [FAIXA]. Biblioteca de Anúncios via Apify:
1) frases exatas do tipo + frases de preço, só ativos, 90 dias, até 400 por frase;
2) agrupe por anunciante e peneire;
3) total de anúncios ativos por página e por nicho;
4) nota na régua de 30 (A–F) e top 10 por país;
5) 60 anúncios de cada vencedor, escala = cópias × (1 + dias/30), 3 mais escalados e destinos;
6) funil público (checkout, bump, upsell) sem login;
7) entregue no padrão arkos-produto-ads.
```
