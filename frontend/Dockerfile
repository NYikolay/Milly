FROM node:24-alpine AS development-dependencies-env
COPY . /app
WORKDIR /app
RUN npm ci

FROM node:24-alpine AS production-dependencies-env
COPY ./package.json package-lock.json /app/
WORKDIR /app
RUN npm ci --omit=dev

FROM node:24-alpine AS build-env
ARG VITE_API_BASE_URL=/api/v1
ARG VITE_TG_BOT_USERNAME=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_TG_BOT_USERNAME=$VITE_TG_BOT_USERNAME
COPY . /app/
COPY --from=development-dependencies-env /app/node_modules /app/node_modules
WORKDIR /app
RUN npm run build

FROM node:24-alpine AS runtime
ENV NODE_ENV=production \
    PORT=3001 \
    HOST=0.0.0.0
WORKDIR /app
COPY --chown=node:node ./package.json package-lock.json /app/
COPY --chown=node:node --from=production-dependencies-env /app/node_modules /app/node_modules
COPY --chown=node:node --from=build-env /app/build /app/build
RUN chown -R node:node /app
USER node
EXPOSE 3001
CMD ["npm", "run", "start"]
