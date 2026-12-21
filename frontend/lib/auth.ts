import { betterAuth } from "better-auth";
import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";

const dbPath = process.env.AUTH_DATABASE_URL || path.join(process.cwd(), "data", "auth.db");
fs.mkdirSync(path.dirname(dbPath), { recursive: true });

const db = new Database(dbPath);
db.pragma("journal_mode = WAL");

// Ensure Better Auth tables exist on first boot in local SQLite mode
db.exec(`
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

const googleClientId = process.env.GOOGLE_CLIENT_ID?.trim() || "";
const googleClientSecret = process.env.GOOGLE_CLIENT_SECRET?.trim() || "";
const baseURL = process.env.BETTER_AUTH_URL?.trim() || "http://localhost:3000";

export function isGoogleAuthEnabled(): boolean {
  return Boolean(googleClientId && googleClientSecret);
}

const trustedOrigins = Array.from(
  new Set([baseURL, "http://localhost:3000", "http://127.0.0.1:3000"])
);

export const auth = betterAuth({
  database: db,
  secret: process.env.BETTER_AUTH_SECRET || "dev-better-auth-secret-32-chars-minimum",
  baseURL,
  trustedOrigins,
  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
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

export function countAuthUsers(): number {
  try {
    const row = db.prepare("SELECT COUNT(*) as cnt FROM user").get() as { cnt: number };
    return row?.cnt ?? 0;
  } catch {
    return 0;
  }
}

export function deleteAuthUser(userId: string): void {
  db.prepare("DELETE FROM user WHERE id = ?").run(userId);
}
