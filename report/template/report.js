/* ARKOS Engine — comportamento do relatório: tema, trilho ativo, copiar código, checklist salvo. */
(() => {
  const root = document.documentElement;
  const id = root.dataset.report || "arkos";
  const store = {
    get(k) { try { return localStorage.getItem(`arkos:${id}:${k}`); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(`arkos:${id}:${k}`, v); } catch { /* sem armazenamento: segue sem lembrar */ } },
  };

  // tema: claro, escuro ou o do sistema
  const themeBtn = document.querySelector("[data-theme-toggle]");
  const saved = (() => { try { return localStorage.getItem("arkos:theme"); } catch { return null; } })();
  if (saved) root.dataset.theme = saved;
  const isDark = () => root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  const syncTheme = () => themeBtn && themeBtn.setAttribute("aria-label", isDark() ? "Usar tema claro" : "Usar tema escuro");
  syncTheme();
  themeBtn?.addEventListener("click", () => {
    root.dataset.theme = isDark() ? "light" : "dark";
    try { localStorage.setItem("arkos:theme", root.dataset.theme); } catch { /* ok */ }
    syncTheme();
  });

  // rolagem suave só no clique dos links internos (Tab continua instantâneo)
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  document.addEventListener("click", e => {
    const a = e.target.closest('a[href^="#"]');
    if (!a || a.hash.length < 2) return;
    const t = document.getElementById(decodeURIComponent(a.hash.slice(1)));
    if (!t) return;
    e.preventDefault();
    t.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
    history.replaceState(null, "", a.hash);
    if (t.id === "conteudo" || t.id === "topo") t.setAttribute("tabindex", "-1"), t.focus({ preventScroll: true });
  });

  // trilho: marca a seção em leitura
  const links = [...document.querySelectorAll(".rail a")];
  if (links.length && "IntersectionObserver" in window) {
    const byId = new Map(links.map(a => [a.hash.slice(1), a]));
    const io = new IntersectionObserver(entries => {
      for (const e of entries) {
        if (!e.isIntersecting) continue;
        links.forEach(a => a.removeAttribute("aria-current"));
        byId.get(e.target.id)?.setAttribute("aria-current", "true");
      }
    }, { rootMargin: "-30% 0px -60% 0px" });
    document.querySelectorAll("section.sec[id]").forEach(s => io.observe(s));
  }

  // copiar código
  document.querySelectorAll("[data-copy]").forEach(btn => {
    btn.addEventListener("click", async () => {
      const pre = btn.closest(".code")?.querySelector("pre");
      if (!pre) return;
      const text = [...pre.querySelectorAll("[data-line]")].map(l => l.dataset.line).join("\n") || pre.innerText;
      try { await navigator.clipboard.writeText(text); btn.textContent = "Copiado"; }
      catch { btn.textContent = "Selecione e copie"; }
      setTimeout(() => (btn.textContent = "Copiar"), 1800);
    });
  });

  // checklist: lembra o que já foi feito neste relatório
  document.querySelectorAll(".checks").forEach(list => {
    const boxes = [...list.querySelectorAll("input[type=checkbox]")];
    const count = list.previousElementSibling?.classList.contains("checks-count") ? list.previousElementSibling : null;
    const update = () => { if (count) count.textContent = `${boxes.filter(b => b.checked).length} de ${boxes.length} feitos`; };
    boxes.forEach(b => {
      if (store.get(b.id) === "1") b.checked = true;
      b.addEventListener("change", () => { store.set(b.id, b.checked ? "1" : "0"); update(); });
    });
    update();
  });
})();
