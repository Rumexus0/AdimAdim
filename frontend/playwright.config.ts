import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: "http://localhost:3000",
    trace: "on-first-retry",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"], channel: "chrome" } },
    { name: "mobile", use: { ...devices["Pixel 7"], channel: "chrome" } },
  ],
  webServer: [
    {
      command: "..\\backend\\.venv\\Scripts\\python -m uvicorn app.main:app --app-dir ..\\backend --host 127.0.0.1 --port 8000",
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: false,
      timeout: 30_000,
      env: {
        LLM_PROVIDER: "mock",
        MOCK_DELAY_MS: "20",
        INTERNAL_TOKEN: "e2e-test-internal-token-32-chars-min",
        IP_HMAC_SECRET: "e2e-test-ip-hmac-secret-32-chars-min",
        GUEST_DAILY_LIMIT: "50",
      },
    },
    {
      command: "npm run start -- -p 3000 -H localhost",
      url: "http://localhost:3000",
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        BACKEND_URL: "http://127.0.0.1:8000",
        INTERNAL_TOKEN: "e2e-test-internal-token-32-chars-min",
        IP_HMAC_SECRET: "e2e-test-ip-hmac-secret-32-chars-min",
        BETTER_AUTH_SECRET: "e2e-test-better-auth-secret-32-chars-min",
        BETTER_AUTH_URL: "http://localhost:3000",
      },
    },
  ],
});
