import { priorities, statuses } from "./labels";
import type { Priority, Status, Comment } from "./types";
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "short", timeStyle: "short" });
export function el<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", className = ""): HTMLElementTagNameMap[K] {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
}
export const byId = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
export function banner(error?: unknown, id = "error-banner"): void {
    const node = byId(id);
    node.textContent = error instanceof Error ? error.message : "";
    node.hidden = !error;
}
export function badge(value: Priority | Status): HTMLElement {
    const entry = value in priorities ? priorities[value as Priority] : statuses[value as Status];
    return el(
        "span",
        entry.label,
        `inline-flex rounded-full px-3 py-1 text-sm font-medium ring-1 ring-inset ${entry.color}`,
    );
}
export function date(value: string): HTMLTimeElement {
    const node = el("time", dateFormat.format(new Date(value)));
    node.dateTime = value;
    return node;
}
export function renderComment(comment: Comment): HTMLElement {
    const node = el("li", "", "comment-card");
    node.dataset.commentId = String(comment.id);
    const heading = el("div", "", "flex flex-wrap items-center justify-between gap-2");
    heading.append(el("strong", comment.user_name ?? "Deleted user"), date(comment.created_at));
    node.append(heading, el("p", comment.comment, "whitespace-pre-wrap break-words mt-3"));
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
