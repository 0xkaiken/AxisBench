/* Use the live navigation links, including their localized labels and Dash routing. */
(function () {
  "use strict";

  function fold(text) {
    return text.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/\u0131/g, "i");
  }

  function openFinder() {
    const button = document.querySelector(".sidebar .page-finder-toggle");
    if (!button || document.querySelector("dialog[open], .modal.show")) return;

    const copy = button.dataset;
    const dialog = document.createElement("dialog");
    dialog.className = "page-finder";
    dialog.setAttribute("aria-label", copy.label);
    dialog.innerHTML = `
      <header>
        <i class="bi bi-search" aria-hidden="true"></i>
        <input type="text" role="combobox" aria-autocomplete="list" aria-controls="page-results"
          aria-expanded="true" autocomplete="off" autocapitalize="off" enterkeyhint="go" autofocus>
        <button type="button"><i class="bi bi-x-lg" aria-hidden="true"></i></button>
      </header>
      <ul id="page-results" role="listbox"></ul>
      <p role="status" hidden></p>
      <footer></footer>`;
    const input = dialog.querySelector("input");
    const close = dialog.querySelector("button");
    const list = dialog.querySelector("ul");
    const empty = dialog.querySelector("p");
    input.placeholder = copy.placeholder;
    input.setAttribute("aria-label", copy.label);
    list.setAttribute("aria-label", copy.label);
    close.setAttribute("aria-label", copy.close);
    close.onclick = () => dialog.close();
    empty.textContent = copy.empty;
    dialog.querySelector("footer").textContent = copy.keys;

    const links = document.querySelectorAll(".sidebar .nav .sidebar-nav-link:not(.disabled)");
    const options = Array.from(links, (link, i) => {
      const item = document.createElement("li");
      item.id = "page-option-" + i;
      item.setAttribute("role", "option");
      link.childNodes.forEach(node => item.append(node.cloneNode(true)));
      if (link.classList.contains("active")) item.setAttribute("aria-current", "page");
      item.onclick = () => {
        dialog.close();
        link.click();
      };
      list.append(item);
      return { item, text: fold(link.textContent + " " + link.pathname.split("/").pop()) };
    });

    let matches = [];
    let index = 0;
    function select(next) {
      index = matches.length ? (next + matches.length) % matches.length : 0;
      const active = matches[index];
      for (const { item } of options) item.setAttribute("aria-selected", String(active === item));
      if (active) {
        input.setAttribute("aria-activedescendant", active.id);
        active.scrollIntoView({ block: "nearest" });
      } else {
        input.removeAttribute("aria-activedescendant");
      }
    }

    input.oninput = () => {
      const query = fold(input.value.trim());
      matches = [];
      for (const { item, text } of options) {
        item.hidden = !text.includes(query);
        if (!item.hidden) matches.push(item);
      }
      empty.hidden = matches.length !== 0;
      select(0);
    };
    input.onkeydown = event => {
      if (event.isComposing) return;
      if (event.key === "ArrowDown") select(index + 1);
      else if (event.key === "ArrowUp") select(index - 1);
      else if (event.key === "Enter") matches[index]?.click();
      else return;
      event.preventDefault();
    };
    dialog.onclick = event => {
      if (event.target === dialog) dialog.close();
    };
    dialog.onclose = () => dialog.remove();
    document.body.append(dialog);
    dialog.showModal();
    input.oninput();
  }

  document.addEventListener("click", event => {
    if (event.target.closest(".page-finder-toggle")) openFinder();
  });
  document.addEventListener("keydown", event => {
    if (event.defaultPrevented || !(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey) return;
    if (event.key.toLowerCase() !== "k" || event.target.closest("input, textarea, select, [contenteditable], [role=combobox]")) return;
    if (document.querySelector("dialog[open], .modal.show, [role=listbox]")) return;
    event.preventDefault();
    openFinder();
  });
})();
