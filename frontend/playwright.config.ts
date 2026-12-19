import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  timeout: 45000,
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5179",
    channel: process.env.CI ? undefined : "chrome",
    viewport: { width: 1440, height: 900 },
  },
  webServer: process.env.BUILT_DEMO
    ? {
        command:
          "cd .. && python -m uvicorn app.demo:create_demo --factory --no-access-log --host 127.0.0.1 --port 5179",
        url: "http://127.0.0.1:5179/api/health",
        env: {
          CHESS_DB: "artifacts/production-test-" + Date.now() + ".sqlite",
          CHESS_CATALOG: "fixtures/demo.csv",
        },
      }
    : [
        {
          command:
            "cd .. && python -m uvicorn app.api:create_app --factory --no-access-log --host 127.0.0.1 --port 8019",
          url: "http://127.0.0.1:8019/health",
          env: {
            CHESS_DB: "artifacts/e2e-" + Date.now() + ".sqlite",
            CHESS_CATALOG: "fixtures/demo.csv",
            CHESS_MODEL:
              process.env.CHESS_MODEL || "artifacts/run/model.joblib",
          },
        },
        {
          command: "npm run dev -- --port 5179 --host 127.0.0.1",
          url: "http://127.0.0.1:5179",
          env: { API_URL: "http://127.0.0.1:8019" },
        },
      ],
});
