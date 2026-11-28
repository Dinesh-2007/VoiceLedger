import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir:'./tests/web',
  workers:1,
  use:{baseURL:process.env.VOICELEDGER_TEST_URL || 'http://localhost:3000',...devices['Pixel 7'], headless:true},
});
