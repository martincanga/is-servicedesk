import { ApiFailure } from "./api";
import { priorities, statuses } from "./labels";
import type { Comment, Priority, Status } from "./types";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "short", timeStyle: "short" });

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", className = ""): HTMLElementTagNameMap[K] {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
}

export const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;

/** Show the error's message in the banner, or hide the banner when there is no error. */
export function banner(error?: unknown, id = "error-banner"): void {
    const node = byId(id);
    node.textContent = error instanceof Error ? error.message : "";
    node.hidden = !error;
}

export function badge(value: Priority | Status): HTMLElement {
    const { label, color } = value in priorities ? priorities[value as Priority] : statuses[value as Status];
    return el("span", label, `inline-flex rounded-full px-3 py-1 text-sm font-medium ring-1 ring-inset ${color}`);
}

export function date(value: string): HTMLTimeElement {
    const node = el("time", dateFormat.format(new Date(value)));
    node.dateTime = value;
    return node;
}

export function renderComment(comment: Comment): HTMLElement {
    const heading = el("div", "", "flex flex-wrap items-center justify-between gap-2");
    heading.append(el("strong", comment.user_name ?? "Deleted user"), date(comment.created_at));

    const node = el("li", "", "comment-card");
    node.dataset.commentId = String(comment.id);
    node.append(heading, el("p", comment.comment, "mt-3 whitespace-pre-wrap break-words"));
    return node;
}

export function positiveInteger(value: string | null): number | null {
    if (!value || !/^[0-9]+$/.test(value)) return null;
    const number = Number(value);
    return Number.isSafeInteger(number) && number > 0 ? number : null;
}

export function notFound(): void {
    byId("loading").hidden = true;
    byId("not-found").hidden = false;
}

/** Run a page's initial load: a 404 shows the not-found state, other errors the banner. */
export async function loadPage(action: () => Promise<void>): Promise<void> {
    try {
        await action();
    } catch (error) {
        if (error instanceof ApiFailure && error.status === 404) notFound();
        else banner(error);
    } finally {
        byId("loading").hidden = true;
    }
}

/** Disable the button while the action runs and show any error in the given banner. */
export async function whileBusy(
    button: HTMLButtonElement,
    bannerId: string,
    action: () => Promise<void>,
): Promise<void> {
    banner(undefined, bannerId);
    button.disabled = true;
    try {
        await action();
    } catch (error) {
        banner(error, bannerId);
    } finally {
        button.disabled = false;
    }
}
