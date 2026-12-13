# Frontend para PRODUÇÃO: compila o React e serve com nginx.
# Build a partir da pasta frontend/ (veja o docker-compose.prod.yml na raiz do projeto).

# Etapa 1: compila o React (gera arquivos estáticos em /app/build)
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY tsconfig.json ./
COPY public public
COPY src src
# Vazio = a API é chamada no MESMO domínio do site (o nginx repassa /api para o Django)
ENV REACT_APP_API_URL=""
RUN npm run build

# Etapa 2: imagem final, pequena, só com o nginx e os arquivos compilados
FROM nginx:1.27-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY docker/40-acesso-restrito.sh /docker-entrypoint.d/40-acesso-restrito.sh
COPY --from=build /app/build /usr/share/nginx/html
EXPOSE 80
