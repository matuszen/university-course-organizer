"use strict";
const one = (selector, root = document) => root.querySelector(selector);
const all = (selector, root = document) => [...root.querySelectorAll(selector)];
const modal = one("#modal");
const grid = one("#grid");
const term = one("#term");
const scroll = one(".scroll");
const notice = one(".toast-note");
let dirty = false;
let sending = false;
if (notice) setTimeout(() => notice.remove(), 3000);
if (notice && scroll) {
    scroll.scrollLeft = Number(sessionStorage.getItem("plan-x"));
    window.scrollTo(0, Number(sessionStorage.getItem("plan-y")));
}
one("#filters")?.addEventListener("change", e => e.currentTarget.requestSubmit());
window.addEventListener("beforeunload", e => {
    if (dirty) { e.preventDefault(); e.returnValue = true; }
});
function watchForm(form) {
    if (!form) return;
    form.addEventListener("input", () => dirty = true);
    if (!modal.contains(form)) form.addEventListener("submit", () => dirty = false);
    if (!form.hasAttribute("data-preview")) return;
    for (const input of all('input[type="time"]',form)) {
        if (input.showPicker) input.addEventListener("click", event => {
            if (event.isTrusted && event.detail && navigator.userActivation?.isActive) input.showPicker();
        });
    }
    const save = one('[type="submit"]', form);
    const feedback = one("#feedback", form);
    const retry = one("#retry", form);
    let timer, pending;
    function validate() {
        clearTimeout(timer);
        pending?.abort();
        retry.hidden = true;
        save.disabled = true;
        const data = new FormData(form);
        if (form.dataset.preview) data.set("editing", form.dataset.preview);
        for (const field of all("[data-error]", form)) {
            field.textContent = "";
            form.elements[field.dataset.error].removeAttribute("aria-invalid");
        }
        if (!data.get("weekday")) {
            feedback.textContent = "Wybierz dzień tygodnia, aby sprawdzić kolizje.";
            return;
        }
        if (!data.get("start_time") || !data.get("end_time")) {
            feedback.textContent = "Uzupełnij obie godziny w formacie HH:MM.";
            return;
        }
        feedback.textContent = "Sprawdzanie terminu…";
        pending = new AbortController();
        const signal = pending.signal;
        timer = setTimeout(async () => {
            try {
                const response = await fetch("/classes/validate/", {method:"POST", body:data, signal});
                if (!response.ok) throw Error();
                const {errors} = await response.json();
                if (signal.aborted) return;
                const invalid = Object.keys(errors).length > 0;
                feedback.textContent = invalid ? "Popraw wskazane pola." : "Brak kolizji dla wybranych zasobów.";
                for (const [key, messages] of Object.entries(errors)) {
                    const box = one('[data-error="' + key + '"]', form) || feedback;
                    box.textContent = messages.join(" ");
                    form.elements[key]?.setAttribute("aria-invalid","true");
                }
                save.disabled = invalid || !form.checkValidity() || form.dataset.missing !== "0";
            } catch {
                if (signal.aborted) return;
                feedback.textContent = "Nie udało się sprawdzić terminu. Sprawdź sesję i ponów próbę.";
                retry.hidden = false;
            }
        }, 300);
    }
    form.addEventListener("input", validate);
    retry.onclick = validate;
    validate();
}
watchForm(one("main form[method=post]:not(#grid)"));

function show(html, url) {
    const page = new DOMParser().parseFromString(html, "text/html");
    const content = one("main", page);
    if (!content || one('[name="username"]',content)) throw Error();
    one("#body").replaceChildren(...content.childNodes);
    if (!modal.open) modal.showModal();
    const form = one("form", modal);
    watchForm(form);
    if (!form) return;
    form.onsubmit = async e => {
        e.preventDefault();
        if (sending || one("[type=submit]:disabled",form)) return;
        sending = true;
        try {
            const response = await fetch(url,{method:"POST",body:new FormData(form)});
            const target = new URL(response.url);
            if (response.redirected && target.pathname === "/") {
                dirty = false;
                sessionStorage.setItem("plan-x",scroll?.scrollLeft || 0);
                sessionStorage.setItem("plan-y",window.scrollY);
                location.assign(target);
                return;
            }
            if (response.redirected || ![200,409].includes(response.status)) throw Error();
            show(await response.text(),url);
        } catch {
            alert("Zapis niepotwierdzony. Sprawdź sesję i stan planu przed ponowieniem.");
        } finally { sending = false; }
    };
}
async function openDialog(url) {
    try {
        const response = await fetch(url);
        if (!response.ok || response.redirected) throw Error();
        show(await response.text(), url);
    } catch { location.assign(url); }
}
function closeDialog() {
    if (!sending && (!dirty || confirm("Odrzucić niezapisane zmiany?"))) {
        dirty = false;
        modal.close();
        one("#body").replaceChildren();
    }
}
modal.oncancel = e => { e.preventDefault(); closeDialog(); };
one(".btn-close",modal).onclick = closeDialog;
document.addEventListener("click", e => {
    if (e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    const link = e.target.closest("a");
    if (link?.hasAttribute("data-modal")) {
        e.preventDefault();
        openDialog(link.href);
    } else if (link?.hasAttribute("data-close") && modal.open) {
        e.preventDefault();
        closeDialog();
    } else if (link && grid && dirty) {
        e.preventDefault();
        leave(link.href);
    }
});
const clock = n => [Math.floor(n/60),n%60].map(x => String(x).padStart(2,"0")).join(":");
const highlight = document.createElement("div");
highlight.className = "selection";
modal.addEventListener("close", () => highlight.remove());
if (one("#add")) for (const day of all(".day")) {
    day.addEventListener("pointerdown", e => {
        if (e.target !== day || e.button !== 0 || !e.isPrimary || modal.open) return;
        const origin = Number(day.dataset.start)*60;
        const offset = event => Math.max(0, Math.min(day.clientHeight, event.clientY-day.getBoundingClientRect().top));
        const anchor = Math.min(1425, Math.floor(Math.round(offset(e))/15)*15 + origin);
        let start, end;
        function update(event) {
            if (event.pointerId !== e.pointerId) return;
            const edge = Math.min(1439, origin+Math.round(offset(event)/15)*15);
            if (Math.abs(event.clientY-e.clientY) < 6 || edge === anchor) {
                start = Math.min(anchor, 1439-90);
                end = start+90;
            } else {
                start = Math.min(anchor,edge);
                end = Math.max(anchor,edge);
            }
            highlight.style.top = (start-origin)+"px";
            highlight.style.height = (end-start)+"px";
            highlight.textContent = clock(start)+"–"+clock(end);
        }
        day.setPointerCapture(e.pointerId);
        day.append(highlight);
        update(e);
        day.onpointermove = update;
        day.onlostpointercapture = event => {
            if (event.pointerId !== e.pointerId) return;
            if (day.onpointerup) highlight.remove();
            day.onpointermove = day.onpointerup = null;
        };
        day.onpointerup = event => {
            if (event.pointerId !== e.pointerId) return;
            update(event);
            day.onpointerup = null;
            const url = new URL(one("#add").href);
            url.searchParams.set("weekday",day.dataset.day);
            url.searchParams.set("start_time",clock(start));
            url.searchParams.set("end_time",clock(end));
            openDialog(url);
        };
    });
}
function leave(url) {
    const dialog = one("#leave");
    dialog.returnValue = "";
    dialog.onclose = () => {
        if (dialog.returnValue === "save") saveRows(url);
        if (dialog.returnValue === "discard") { dirty = false; location.assign(url); }
    };
    dialog.showModal();
}
term?.addEventListener("change", () => {
    const params = new URLSearchParams(new FormData(term));
    const filters = one("main form.filters");
    if (filters) {
        for (const field of filters.elements) {
            if (field.type !== "submit" && field.name && field.name !== "semester" && field.value && field.validity.valid)
                params.set(field.name, field.value);
        }
    }
    const url = term.action + "?" + params;
    term.reset();
    if (grid && dirty) leave(url);
    else location.assign(url);
});
const changedRows = () => all("tbody tr.changed",grid);
function updateGrid() {
    const rows = all("tbody tr",grid);
    for (const row of rows) {
        const inputs = all("input",row);
        const changed = inputs.some(i => i.value !== i.defaultValue);
        row.classList.toggle("changed", changed || row.classList.contains("deleted"));
        one("button",row).hidden = !row.dataset.id && !changed;
    }
    if (!rows.length || rows.at(-1).classList.contains("changed") || rows.at(-1).dataset.id) {
        const blank = one("template",grid).content.cloneNode(true);
        one("button",blank).hidden = true;
        one("tbody",grid).append(blank);
    }
    dirty = !!changedRows().length;
    one(".btn-primary",grid).disabled = !dirty || sending;
}
async function saveRows(url) {
    if (sending || !dirty) return;
    const rows = changedRows();
    if (rows.length > 50) {
        one("[role=status]",grid).textContent = "Możesz zapisać maksymalnie 50 wierszy na raz.";
        return;
    }
    const status = one("[role=status]",grid);
    const data = rows.map(row => {
        const value = row.dataset.id ? {id:Number(row.dataset.id),version:Number(row.dataset.version)} : {};
        if (row.classList.contains("deleted")) value.delete = true;
        else for (const input of all("input",row)) value[input.name] = input.value;
        return value;
    });
    sending = true;
    grid.inert = true;
    status.textContent = "Zapisywanie…";
    all("small",grid).forEach(s => s.replaceChildren());
    try {
        const response = await fetch(location.href,{method:"POST",headers:{
            "Content-Type":"application/json","X-CSRFToken":grid.elements.csrfmiddlewaretoken.value
        },body:JSON.stringify(data)});
        const result = await response.json();
        if (result.saved) {
            dirty = false;
            sessionStorage.setItem("saved-grid","1");
            location.assign(url || location.href);
            return;
        }
        if (!result.errors) throw Error();
        status.textContent = "Nie zapisano zmian. Popraw wiersz i spróbuj ponownie.";
        const row = rows[result.index];
        for (const [key,value] of Object.entries(result.errors)) {
            const input = all("input",row).find(i => i.name === key);
            const box = one("small",input?.closest("td") || row.lastElementChild);
            box.textContent = String(value);
            box.scrollIntoView({block:"nearest"});
        }
        if (result.current) {
            const box = one("td:last-child small",row);
            const retry = document.createElement("button");
            retry.type = "button";
            retry.textContent = "Porównałem, ponów z nową wersją";
            retry.onclick = () => { row.dataset.version = result.current.version; box.replaceChildren(); };
            const labels = all("th",grid);
            const values = all("input",row).map((field,i) =>
                labels[i].textContent + " – " + result.current[field.name]);
            box.append(" W bazie: " + values.join(" · "),retry);
        }
    } catch {
        status.textContent = "Brak potwierdzenia zapisu. Sprawdź sesję i dane przed ponowieniem.";
    } finally { sending = false; grid.inert = false; updateGrid(); }
}
if (grid) {
    grid.noValidate = true;
    grid.onsubmit = e => { e.preventDefault(); saveRows(); };
    grid.onreset = e => { e.preventDefault(); dirty = false; location.reload(); };
    grid.oninput = updateGrid;
    grid.onkeydown = e => {
        if (e.key === "Escape" && e.target.matches("input")) {
            e.target.value = e.target.defaultValue;
            updateGrid();
        }
    };
    grid.onclick = e => {
        if (!e.target.matches(".remove")) return;
        const row = e.target.closest("tr");
        if (!row.dataset.id) row.remove();
        else {
            const deleted = row.classList.toggle("deleted");
            all("input",row).forEach(i => i.disabled = deleted);
            e.target.textContent = deleted ? "Przywróć" : "Usuń";
        }
        updateGrid();
    };
    if (sessionStorage.getItem("saved-grid")) {
        sessionStorage.removeItem("saved-grid");
        one("[role=status]",grid).textContent = "Zapisano zmiany.";
    }
    updateGrid();
}
