const panel = document.querySelector("[data-status]");
if (panel) {
  const source = panel.querySelector("[data-source]");
  const sourceRow = panel.querySelector("[data-state]");
  const detail = panel.querySelector("[data-detail]");
  const delivery = panel.querySelector("[data-delivery]");
  const deliveryRow = panel.querySelector("[data-delivery-state]");
  const lastDelivery = panel.querySelector("[data-last-delivery]");
  const clock = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

  function write(node, value) {
    if (node.textContent !== value) node.textContent = value;
  }

  async function refresh() {
    try {
      const response = await fetch("/status", { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (!response.ok) throw new Error("Status indisponível");
      const status = await response.json();
      sourceRow.dataset.state = status.state;
      deliveryRow.dataset.deliveryState = status.delivery;
      write(source, status.source);
      write(detail, status.detail);
      write(delivery, status.deliveryText);
      write(lastDelivery, status.lastDelivery ? "Último envio: " + clock.format(new Date(status.lastDelivery)) : "");
    } catch {
      sourceRow.dataset.state = "error";
      write(source, "A tela perdeu contato com o app.");
      write(detail, "Tentando atualizar o estado.");
    } finally {
      window.setTimeout(refresh, 3500);
    }
  }

  refresh();
}
