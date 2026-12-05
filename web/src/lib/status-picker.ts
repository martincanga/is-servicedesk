import { statuses } from "./labels";
import type { Status } from "./types";
import { badge, el, whileBusy } from "./ui";

const STATUSES = Object.keys(statuses) as Status[];

/**
 * A status badge that opens a menu of every status. Picking a different one
 * calls `save`; the badge only changes once it succeeds, and any error is
 * shown in the page's error banner.
 */
export function statusPicker(initial: Status, save: (status: Status) => Promise<void>): HTMLElement {
    let current = initial;

    const button = el("button", "", "status-button");
    button.id = "status-button";
    button.type = "button";
    button.setAttribute("aria-haspopup", "listbox");
    button.setAttribute("aria-controls", "status-menu");

    const menu = el("ul", "", "status-menu");
    menu.id = "status-menu";
    menu.setAttribute("role", "listbox");
    menu.setAttribute("aria-label", "Status");

    const options = STATUSES.map((value) => {
        const option = el("li", "", "status-option");
        option.setAttribute("role", "option");
        option.dataset.value = value;
        option.tabIndex = -1;
        option.append(el("span", "✓", "status-check"), badge(value));
        option.addEventListener("click", () => void choose(value));
        return option;
    });
    menu.append(...options);

    function render(): void {
        const arrow = el("span", "▾");
        arrow.setAttribute("aria-hidden", "true");
        button.replaceChildren(badge(current), arrow);
        button.setAttribute("aria-label", `Status: ${statuses[current].label}. Change status`);
        for (const option of options) {
            option.setAttribute("aria-selected", String(option.dataset.value === current));
        }
    }

    function open(): void {
        menu.hidden = false;
        button.setAttribute("aria-expanded", "true");
        options[STATUSES.indexOf(current)].focus();
    }

    function close(): void {
        menu.hidden = true;
        button.setAttribute("aria-expanded", "false");
    }

    async function choose(value: Status): Promise<void> {
        close();
        button.focus();
        if (value === current) return;
        await whileBusy(button, "error-banner", async () => {
            await save(value);
            current = value;
            render();
        });
        button.focus();
    }

    button.addEventListener("click", () => (menu.hidden ? open() : close()));
    button.addEventListener("keydown", (event) => {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            open();
        }
    });

    menu.addEventListener("keydown", (event) => {
        const index = options.indexOf(document.activeElement as HTMLLIElement);
        const moves: Record<string, number> = {
            ArrowDown: (index + 1) % options.length,
            ArrowUp: (index - 1 + options.length) % options.length,
            Home: 0,
            End: options.length - 1,
        };
        if (event.key in moves) {
            options[moves[event.key]].focus();
        } else if (event.key === "Enter" || event.key === " ") {
            void choose(STATUSES[index]);
        } else if (event.key === "Escape") {
            close();
            button.focus();
        } else if (event.key === "Tab") {
            close();
            return;
        } else {
            return;
        }
        event.preventDefault();
    });

    const picker = el("div", "", "relative inline-block");
    picker.append(button, menu);
    document.addEventListener("click", (event) => {
        if (!picker.contains(event.target as Node)) close();
    });

    close();
    render();
    return picker;
}
