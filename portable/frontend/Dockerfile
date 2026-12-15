FROM node:22-alpine AS build
WORKDIR /app
COPY package.json tsconfig.json index.html vite.config.ts ./
RUN npm install --no-audit --no-fund
COPY src ./src
RUN npm run build
FROM nginxinc/nginx-unprivileged:stable-alpine
# Update available Alpine runtime packages, then drop privileges again.
USER root
RUN apk upgrade --no-cache && apk add --no-cache 'nginx>=1.30.7-r0'
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
