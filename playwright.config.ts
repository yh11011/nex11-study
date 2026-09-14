import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./tests/browser',workers:1,retries:0,use:{baseURL:'http://127.0.0.1:8161',headless:true,trace:'retain-on-failure'},webServer:{command:'.venv/bin/python scripts/test_server.py',url:'http://127.0.0.1:8161/study/api/health',reuseExistingServer:false},reporter:'list'});
