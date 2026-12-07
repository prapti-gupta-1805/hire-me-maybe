import createClient from "openapi-fetch";

import type { paths } from "./schema";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Typed client generated from the FastAPI OpenAPI spec (ADR-12). Run `just gen-client` after API changes. */
export const api = createClient<paths>({ baseUrl: API_URL });
