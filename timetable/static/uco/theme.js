(() => {
    const key = "organizer-theme";
    const system = matchMedia("(prefers-color-scheme: dark)");
    let choice;
    try {
        choice = localStorage.getItem(key);
    } catch { /* Pamięć przeglądarki może być wyłączona. */ }

    function apply() {
        const dark = choice === "dark" || (choice !== "light" && system.matches);
        document.documentElement.dataset.bsTheme = dark ? "dark" : "light";
        const button = document.getElementById("theme");
        if (!button) return;
        button.hidden = false;
        button.setAttribute("aria-pressed", String(dark));
        button.title = dark ? "Włącz jasny motyw" : "Włącz ciemny motyw";
    }

    apply();
    system.addEventListener("change", apply);
    window.addEventListener("storage", event => {
        if (event.key !== key && event.key !== null) return;
        choice = event.newValue;
        apply();
    });
    document.addEventListener("DOMContentLoaded", () => {
        apply();
        document.getElementById("theme")?.addEventListener("click", () => {
            choice = document.documentElement.dataset.bsTheme === "light" ? "dark" : "light";
            apply();
            try {
                localStorage.setItem(key, choice);
            } catch { /* Wybór pozostaje aktywny na bieżącej stronie. */ }
        });
    });
})();
