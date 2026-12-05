import type { Tokens } from "./types";

export const accessToken = () => localStorage.getItem("access_token");
export const refreshToken = () => localStorage.getItem("refresh_token");

export function saveTokens(tokens: Partial<Tokens>): void {
    for (const [name, value] of Object.entries(tokens)) {
        if (value) localStorage.setItem(name, value);
    }
}

export function clearTokens(): void {
    localStorage.removeItem("access_token");
    localStorage.removeItem("refresh_token");
}

export function loginRedirect(): void {
    const next = location.pathname + location.search;
    location.replace(`/login?next=${encodeURIComponent(next)}`);
}

export function logout(): void {
    clearTokens();
    location.assign("/login");
}

/** Return `value` if it is a same-origin path, otherwise the incident list. */
export function safeNext(value: string | null): string {
    const fallback = "/incidents";
    if (!value?.startsWith("/") || value.startsWith("//") || /[\\\u0000- ]/.test(value)) {
        return fallback;
    }
    return new URL(value, location.origin).origin === location.origin ? value : fallback;
}
