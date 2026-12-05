import { accessToken, refreshToken, clearTokens, loginRedirect } from "./auth";
import type { ApiError } from "./types";
export const NETWORK_ERROR = "Couldn't reach the server. Check your connection and try again.";
export class ApiFailure extends Error {
    constructor(
        public status: number,
        public body: ApiError,
    ) {
        super(body.message);
    }
}
let refreshInFlight: Promise<string> | null = null;
function endSession(): never {
    clearTokens();
    loginRedirect();
    throw new ApiFailure(401, { error: "unauthorized", message: "Session expired" });
}
async function send(path: string, init: RequestInit, token: string | null): Promise<Response> {
    const headers = new Headers(init.headers);
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (init.body) headers.set("Content-Type", "application/json");
    try {
        return await fetch(path, { ...init, headers });
    } catch {
        throw new Error(NETWORK_ERROR);
    }
}
async function refresh(): Promise<string> {
    const token = refreshToken();
    if (!token) return endSession();
    try {
        const response = await send("/api/auth/refresh", { method: "POST" }, token);
        if (!response.ok) return endSession();
        const data = await response.json();
        if (refreshToken() !== token) return endSession();
        localStorage.setItem("access_token", data.access_token);
        return data.access_token;
    } catch {
        return endSession();
    }
}
export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
    const originalToken = accessToken();
    let response = await send(path, init, originalToken);
    if (response.status === 401 && path !== "/api/auth/login") {
        // A delayed 401 may arrive after another request has already refreshed.
        let token = accessToken();
        if (!token || token === originalToken) {
            if (!refreshInFlight)
                refreshInFlight = refresh().finally(() => {
                    refreshInFlight = null;
                });
            token = await refreshInFlight;
        }
        response = await send(path, init, token);
        if (response.status === 401) return endSession();
    }
    if (!response.ok) {
        let body: ApiError;
        try {
            body = await response.json();
        } catch {
            throw new Error(NETWORK_ERROR);
        }
        throw new ApiFailure(response.status, body);
    }
    return response.status === 204 ? (undefined as T) : response.json();
}
