// Rolagem da área do meio (a conversa do Claude) com o topo e o rodapé parados.
// A moldura liga o mouse SGR (1000+1006) só para receber a roda. Se o próprio Claude ligar o mouse,
// tudo vai para ele como antes. Seleção de texto: Shift+arrastar (WT e O Maestro).
const ESC = "\x1b";
export const LINHAS_HISTORICO = 10000;
export const PASSO_RODA = 3;

// s: o que chegou do teclado/mouse. Devolve { passar, rolar, fim, mouse, legado }.
// rolar > 0 sobe no histórico; fim = voltar ao fim (End, ou qualquer tecla quando rolado).
// ctx: { ativo (tela normal, não alternativa), claudeMouse, rolado, areaIni, areaFim (linhas reais, 1-based), pagina }
export function filtrarEntrada(s, ctx) {
  let rolar = 0, fim = false;
  const mouse = []; // botão esquerdo (clique, arrastar, soltar) para a seleção da moldura: { tipo, x, y }
  let legado = false; // chegou mouse X10 (ESC [ M b x y): o terminal perdeu o modo 1006 e quem chamou religa
  const re = /\x1b\[<(\d+);(\d+);(\d+)([Mm])|\x1b\[M([\s\S])([\s\S])([\s\S])|\x1b\[5;2~|\x1b\[6;2~|\x1b\[1;2A|\x1b\[1;2B|\x1b\[F|\x1bOF|\x1b\[4~/g;
  const passar = s.replace(re, (seq, b, _x, y, f, xb, xx, xy) => {
    // X10: o O Maestro recria o xterm a partir de um snapshot que devolve o ?1002h mas não o ?1006h,
    // e a roda passa a chegar nesse formato (botão, coluna e linha somados a 32)
    if (xb !== undefined) {
      legado = true;
      const cb = xb.charCodeAt(0) - 32;
      b = String(cb & 64 ? cb : (cb & 3) === 3 ? cb & ~3 : cb);
      f = !(cb & 64) && (cb & 3) === 3 ? "m" : "M";
      _x = String(xx.charCodeAt(0) - 32); y = String(xy.charCodeAt(0) - 32);
    }
    if (b !== undefined) {
      if (ctx.claudeMouse) return seq; // o Claude pediu o mouse: é dele
      const bt = +b, linha = +y;
      // roda vale em qualquer linha: no O Maestro o canvas tem zoom e o xterm calcula a linha do mouse sem ele,
      // então a linha chega errada (caía "fora da área" e a conversa não rolava)
      if (ctx.ativo && bt & 64) rolar += bt & 1 ? -PASSO_RODA : PASSO_RODA;
      // botão esquerdo sem modificador: seleção de texto feita pela moldura (o terminal não seleciona com o mouse ligado)
      else if ((bt & ~32) === 0) mouse.push({ tipo: f === "m" ? "solta" : bt & 32 ? "arrasta" : "aperta", x: +_x, y: linha });
      return "";
    }
    if (!ctx.ativo) return seq;
    if (seq === `${ESC}[5;2~`) { rolar += ctx.pagina; return ""; }
    if (seq === `${ESC}[6;2~`) { rolar -= ctx.pagina; return ""; }
    if (seq === `${ESC}[1;2A`) { rolar += 1; return ""; }
    if (seq === `${ESC}[1;2B`) { rolar -= 1; return ""; }
    // End: só é da moldura quando a conversa está rolada
    if (ctx.rolado) { fim = true; return ""; }
    return seq;
  });
  // digitar volta ao fim; resposta automática do terminal (foco, posição do cursor, DA, OSC) não é digitação:
  // no O Maestro o foco do quadro muda junto com a roda e o ESC[I devolvia a conversa ao fim na hora
  if (ctx.rolado && !rolar && digitado(passar)) fim = true;
  return { passar, rolar, fim, mouse, legado };
}

// tira o que o terminal manda sozinho; sobra o que a pessoa digitou
export const RESPOSTAS = /\x1b\[[IO]|\x1b\[\d+;\d+R|\x1b\[[?>][\d;]*c|\x1b\[[\d;]*t|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1bP[^\x1b]*\x1b\\/g;
export const digitado = (s) => !!s && s.replace(RESPOSTAS, "").length > 0;

// Barra de rolagem: { inicio, tamanho } do polegar dentro de `altura` linhas.
// total = linhas do histórico + tela; rolagem = linhas acima do fim.
export function polegar(altura, total, rolagem) {
  if (total <= altura) return { inicio: 0, tamanho: altura };
  const tamanho = Math.max(1, Math.round((altura * altura) / total));
  const maxRol = total - altura;
  const frac = 1 - Math.min(rolagem, maxRol) / maxRol; // 0 = topo, 1 = fim
  return { inicio: Math.round(frac * (altura - tamanho)), tamanho };
}
