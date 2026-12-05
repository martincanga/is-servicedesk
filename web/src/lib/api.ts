import { accessToken, clearTokens, loginRedirect, refreshToken, saveTokens } from "./auth";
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

type Method = "GET" | "POST" | "PUT" | "DELETE";

let refreshInFlight: Promise<string> | null = null;

function endSession(): never {
    clearTokens();
    loginRedirect();
    throw new ApiFailure(401, { error: "unauthorized", message: "Session expired" });
}

async function send(path: string, method: Method, body: string | undefined, token: string | null): Promise<Response> {
    const headers = new Headers();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (body) headers.set("Content-Type", "application/json");
    try {
        // Never reuse a cached response: Firefox does so on Back, showing stale data.
        return await fetch(path, { method, body, headers, cache: "no-store" });
    } catch {
        throw new Error(NETWORK_ERROR);
    }
}

async function refresh(): Promise<string> {
    const token = refreshToken();
    if (!token) return endSession();
    try {
        const response = await send("/api/auth/refresh", "POST", undefined, token);
        if (!response.ok) return endSession();
        const { access_token } = await response.json();
        // The user logged out or in again while this refresh was in flight.
        if (refreshToken() !== token) return endSession();
        saveTokens({ access_token });
        return access_token;
    } catch {
        return endSession();
    }
}

/** Call the API with a JSON body, refreshing an expired access token once. */
export async function api<T>(path: string, method: Method = "GET", data?: unknown): Promise<T> {
    const body = data === undefined ? undefined : JSON.stringify(data);
    const originalToken = accessToken();
    let response = await send(path, method, body, originalToken);

    if (response.status === 401 && path !== "/api/auth/login") {
        // A delayed 401 may arrive after another request has already refreshed.
        let token = accessToken();
        if (!token || token === originalToken) {
            refreshInFlight ??= refresh().finally(() => {
                refreshInFlight = null;
            });
            token = await refreshInFlight;
        }
        response = await send(path, method, body, token);
        if (response.status === 401) return endSession();
    }

    if (!response.ok) {
        let error: ApiError;
        try {
            error = await response.json();
        } catch {
            throw new Error(NETWORK_ERROR);
        }
        throw new ApiFailure(response.status, error);
    }
    return response.status === 204 ? (undefined as T) : response.json();
}
