# Build từ gốc repo: docker build -f apps/web/Dockerfile .
FROM node:22-alpine
WORKDIR /repo/apps/web
COPY apps/web/package.json apps/web/package-lock.json* ./
RUN npm install
COPY apps/web ./
COPY packages /repo/packages
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
