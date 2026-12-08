FROM node:22-alpine AS builder

WORKDIR /app
COPY shared ./shared
COPY web/package.json web/package-lock.json ./web/

WORKDIR /app/web
RUN npm ci

COPY web ./
RUN npm run build

FROM nginx:alpine
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/web/dist /usr/share/nginx/html

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
