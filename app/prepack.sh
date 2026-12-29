#!/usr/bin/env bash
set -euo pipefail
if ! command -v npm >/dev/null 2>&1; then
  echo "[prepack] npm not found; frontend build needs Node.js" >&2
  exit 1
fi

cd frontend

# dist 已存在且不旧于源码时直接复用。
if [ -f dist/index.html ]; then
  # 找比 dist/index.html 新的源文件;一旦命中即停
  STALE=$(find src package.json package-lock.json \
    vite.config.ts vite.config.js vite.config.mts vite.config.mjs \
    tsconfig.json tsconfig.app.json index.html \
    -type f -newer dist/index.html -print 2>/dev/null | head -1)
  if [ -z "$STALE" ]; then
    echo "[prepack] dist 已是最新，跳过构建 ($(du -sh dist | cut -f1))"
    exit 0
  fi
  echo "[prepack] dist 过期 (新于 dist 的文件: $STALE), 重 build"
fi

echo "[prepack] 安装前端依赖并生成生产构建"
if [ -f package-lock.json ]; then
  npm ci --include=dev --no-audit
else
  npm install --include=dev --no-audit --prefer-offline
fi
echo "[prepack] frontend: npm run build"
npm run build
test -f dist/index.html || { echo "[prepack] frontend/dist/index.html 未生成" >&2; exit 1; }
echo "[prepack] frontend/dist ready ($(du -sh dist | cut -f1))"
