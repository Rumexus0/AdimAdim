import { betterAuth } from "better-auth";
import Database from "better-sqlite3";
import { Pool } from "pg";
import fs from "node:fs";
import path from "node:path";

const rawAuthDbUrl = process.env.AUTH_DATABASE_URL?.trim() || "";
const isPostgres = rawAuthDbUrl.startsWith("postgres://") || rawAuthDbUrl.startsWith("postgresql://");

const isProdRuntime =
  process.env.NODE_ENV === "production" &&
  process.env.NEXT_PHASE !== "phase-production-build";

const authSecret = process.env.BETTER_AUTH_SECRET?.trim() || "";
if (isProdRuntime && (!authSecret || authSecret.startsWith("dev-") || authSecret.length < 24)) {
  throw new Error(
    "[auth] Refusing to run in production: BETTER_AUTH_SECRET must be set to a strong secret (>= 24 chars, not 'dev-*')."
  );
}

const sqliteDb = !isPostgres
  ? (() => {
      const dbPath = rawAuthDbUrl || path.join(process.cwd(), "data", "auth.db");
      fs.mkdirSync(path.dirname(dbPath), { recursive: true });
      const instance = new Database(dbPath);
      instance.pragma("journal_mode = WAL");
      instance.exec(`
        CREATE TABLE IF NOT EXISTS user (
          id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          emailVerified INTEGER NOT NULL DEFAULT 0,
          image TEXT,
          createdAt INTEGER NOT NULL,
          updatedAt INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS session (
          id TEXT PRIMARY KEY,
          expiresAt INTEGER NOT NULL,
          token TEXT NOT NULL UNIQUE,
          createdAt INTEGER NOT NULL,
          updatedAt INTEGER NOT NULL,
          ipAddress TEXT,
          userAgent TEXT,
          userId TEXT NOT NULL REFERENCES user(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS account (
          id TEXT PRIMARY KEY,
          accountId TEXT NOT NULL,
          providerId TEXT NOT NULL,
          userId TEXT NOT NULL REFERENCES user(id) ON DELETE CASCADE,
          accessToken TEXT,
          refreshToken TEXT,
          idToken TEXT,
          accessTokenExpiresAt INTEGER,
          refreshTokenExpiresAt INTEGER,
          scope TEXT,
          password TEXT,
          createdAt INTEGER NOT NULL,
          updatedAt INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS verification (
          id TEXT PRIMARY KEY,
          identifier TEXT NOT NULL,
          value TEXT NOT NULL,
          expiresAt INTEGER NOT NULL,
          createdAt INTEGER,
          updatedAt INTEGER
        );
      `);
      return instance;
    })()
  : null;

const pgPool = isPostgres
  ? new Pool({
      connectionString: rawAuthDbUrl,
      max: 5,
      ssl: rawAuthDbUrl.includes("sslmode=require") || rawAuthDbUrl.includes("neon.tech")
        ? { rejectUnauthorized: true }
        : undefined,
    })
  : null;

let pgSchemaReady: Promise<void> | null = null;
export function ensureAuthSchema(): Promise<void> {
  if (!pgPool) return Promise.resolve();
  if (!pgSchemaReady) {
    pgSchemaReady = pgPool
      .query(`
        CREATE TABLE IF NOT EXISTS "user" (
          id TEXT PRIMARY KEY,
          name TEXT NOT NULL,
          email TEXT NOT NULL UNIQUE,
          "emailVerified" BOOLEAN NOT NULL DEFAULT FALSE,
          image TEXT,
          "createdAt" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          "updatedAt" TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "session" (
          id TEXT PRIMARY KEY,
          "expiresAt" TIMESTAMPTZ NOT NULL,
          token TEXT NOT NULL UNIQUE,
          "createdAt" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          "updatedAt" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          "ipAddress" TEXT,
          "userAgent" TEXT,
          "userId" TEXT NOT NULL REFERENCES "user"(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS "account" (
          id TEXT PRIMARY KEY,
          "accountId" TEXT NOT NULL,
          "providerId" TEXT NOT NULL,
          "userId" TEXT NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
          "accessToken" TEXT,
          "refreshToken" TEXT,
          "idToken" TEXT,
          "accessTokenExpiresAt" TIMESTAMPTZ,
          "refreshTokenExpiresAt" TIMESTAMPTZ,
          scope TEXT,
          password TEXT,
          "createdAt" TIMESTAMPTZ NOT NULL DEFAULT NOW(),
          "updatedAt" TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS "verification" (
          id TEXT PRIMARY KEY,
          identifier TEXT NOT NULL,
          value TEXT NOT NULL,
          "expiresAt" TIMESTAMPTZ NOT NULL,
          "createdAt" TIMESTAMPTZ DEFAULT NOW(),
          "updatedAt" TIMESTAMPTZ DEFAULT NOW()
        );
      `)
      .then(() => undefined)
      .catch((err) => {
        pgSchemaReady = null;
        throw err;
      });
  }
  return pgSchemaReady;
}

const googleClientId = process.env.GOOGLE_CLIENT_ID?.trim() || "";
const googleClientSecret = process.env.GOOGLE_CLIENT_SECRET?.trim() || "";
const baseURL = process.env.BETTER_AUTH_URL?.trim() || "http://localhost:3000";

export function isGoogleAuthEnabled(): boolean {
  return Boolean(googleClientId && googleClientSecret);
}

const trustedOrigins = Array.from(
  new Set([
    baseURL,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    ...(process.env.VERCEL_URL ? [`https://${process.env.VERCEL_URL}`] : []),
  ])
);

export const auth = betterAuth({
  database: pgPool ?? sqliteDb!,
  secret: authSecret || "dev-better-auth-secret-32-chars-minimum",
  baseURL,
  trustedOrigins,
  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
  },
  session: {
    cookieCache: {
      enabled: true,
      maxAge: 300, // 5-minute signed cookie cache avoids DB round-trips on page loads
    },
  },
  account: {
    accountLinking: {
      enabled: true,
      trustedProviders: ["google"],
      // Local email/password signup has no SMTP verification; allow trusted Google OAuth to link.
      requireLocalEmailVerified: false,
      updateUserInfoOnLink: true,
    },
  },
  socialProviders: isGoogleAuthEnabled()
    ? {
        google: {
          clientId: googleClientId,
          clientSecret: googleClientSecret,
          prompt: "select_account",
        },
      }
    : {},
});

export async function countAuthUsers(): Promise<number> {
  try {
    if (pgPool) {
      await ensureAuthSchema();
      const res = await pgPool.query('SELECT COUNT(*)::int AS cnt FROM "user"');
      return Number(res.rows[0]?.cnt ?? 0);
    }
    const row = sqliteDb!.prepare("SELECT COUNT(*) as cnt FROM user").get() as { cnt: number };
    return row?.cnt ?? 0;
  } catch {
    return 0;
  }
}

export async function deleteAuthUser(userId: string): Promise<void> {
  if (pgPool) {
    await ensureAuthSchema();
    await pgPool.query('DELETE FROM "user" WHERE id = $1', [userId]);
    return;
  }
  sqliteDb!.prepare("DELETE FROM user WHERE id = ?").run(userId);
}
