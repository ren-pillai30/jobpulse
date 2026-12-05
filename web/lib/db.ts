import { neon } from "@neondatabase/serverless";

export type SqlParameter = string | number | boolean | null;
export type QueryRow = Record<string, unknown>;

export function getDatabase() {
  const connectionString = process.env.DATABASE_URL;
  if (!connectionString) {
    throw new Error("DATABASE_URL is not configured");
  }
  return neon(connectionString);
}

export async function query(
  statement: string,
  parameters: SqlParameter[] = [],
): Promise<QueryRow[]> {
  const result = await getDatabase().query(statement, parameters);
  return result as QueryRow[];
}

export function queryString(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export function parseJsonValue(value: unknown): unknown {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value) as unknown;
  } catch {
    return value;
  }
}
