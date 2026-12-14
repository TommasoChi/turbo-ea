#!/usr/bin/env node
const path = require('path');
const fs = require('fs');
const { pathToFileURL } = require('url');

const target = path.join(__dirname, '..', 'node_modules', '@trailhq', 'trail-code', 'dist', 'claude', 'statusline.js');
if (fs.existsSync(target)) import(pathToFileURL(target).href).then((m) => m.main()).catch(() => { /* trail unavailable */ });
