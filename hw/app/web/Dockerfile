FROM node:20-bookworm-slim

WORKDIR /app

COPY package.json ./
RUN npm install

COPY . ./
RUN chmod +x docker-entrypoint.sh \
    && npm run build

EXPOSE 3430
ENV PORT=3430 HOSTNAME=0.0.0.0

CMD ["./docker-entrypoint.sh"]
