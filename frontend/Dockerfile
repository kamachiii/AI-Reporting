# Image frontend: build Vite lalu disajikan nginx. API dipanggil di asal yang sama lewat /api (diteruskan ke backend),
# jadi cookie sesi SameSite=Lax ikut tanpa CORS.
FROM node:24-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js eslint.config.js ./
COPY public ./public
COPY src ./src
ARG VITE_API_URL=/api
ENV VITE_API_URL=${VITE_API_URL}
RUN npm run build

FROM nginx:1.29-alpine
COPY docker/nginx.conf /etc/nginx/templates/default.conf.template
COPY docker/security_headers.conf /etc/nginx/snippets/security_headers.conf
COPY --from=build /src/dist /usr/share/nginx/html
# Alamat backend di jaringan compose; diisi envsubst image nginx saat start.
ENV BACKEND_URL=http://backend:8000
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1/healthz || exit 1
