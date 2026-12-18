FROM node:22-alpine AS build
WORKDIR /app
COPY package.json tsconfig.json index.html vite.config.ts ./
RUN npm install --no-audit --no-fund
COPY src ./src
RUN npm run build
FROM alpine:3.24
# Distribution nginx only; no unused vendor dynamic modules.
RUN apk upgrade --no-cache && apk add --no-cache 'nginx>=1.30.7-r0'
COPY nginx-runtime.conf /etc/nginx/nginx.conf
COPY nginx.conf /etc/nginx/http.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
CMD ["nginx","-g","daemon off;"]
