import type { Tokens } from "./types";
export const accessToken = () => localStorage.getItem("access_token");
export const refreshToken = () => localStorage.getItem("refresh_token");
export function saveTokens(tokens: Tokens): void {
    localStorage.setItem("access_token", tokens.access_token);
    localStorage.setItem("refresh_token", tokens.refresh_token);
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
export function safeNext(value: string | null): string {
    if (!value || !value.startsWith("/") || value.startsWith("//") || /[\\\u0000-\u0020]/.test(value))
        return "/incidents";
    const url = new URL(value, location.origin);
    return url.origin === location.origin ? value : "/incidents";
}
