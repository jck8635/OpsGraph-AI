import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  use: { baseURL: 'http://127.0.0.1:15173', browserName: 'chromium' },
  webServer: [
    {
      command: '"' + (process.env.OPSGRAPH_PYTHON || 'python') + '" -m uvicorn backend.main:app --host 127.0.0.1 --port 18080',
      cwd: '..',
      url: 'http://127.0.0.1:18080/api/health',
      env: { LLM_PROVIDER: 'mock', NEO4J_URI: '', OPSGRAPH_IMPACT_TRANSPORT: 'direct', OPSGRAPH_HISTORY_PATH: '.runtime/e2e.sqlite' },
      reuseExistingServer: false,
    },
    { command: 'npm run dev -- --port 15173', url: 'http://127.0.0.1:15173', reuseExistingServer: false,
      env: { OPSGRAPH_API_PORT: '18080' } },
  ],
})
