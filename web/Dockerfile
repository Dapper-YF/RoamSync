FROM node:24-alpine AS build

WORKDIR /app
RUN npm install --global pnpm@11.19.0

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
ARG BUILD_HTTPS_PROXY="http://host.docker.internal:7897"
RUN pnpm --config.https-proxy=${BUILD_HTTPS_PROXY} --config.proxy=${BUILD_HTTPS_PROXY} install --frozen-lockfile

COPY . .
ARG VITE_AMAP_WEB_KEY=""
ARG VITE_AMAP_SECURITY_CODE=""
ENV VITE_AMAP_WEB_KEY=${VITE_AMAP_WEB_KEY} \
    VITE_AMAP_SECURITY_CODE=${VITE_AMAP_SECURITY_CODE}
ARG VITE_DISCOVERY_PRODUCT="true"
ENV VITE_DISCOVERY_PRODUCT=${VITE_DISCOVERY_PRODUCT}
ARG VITE_TRAVEL_CONTENT_CONTRACT="place-content-v1"
ARG VITE_ASSISTANT_CONTEXT_CONTRACT="assistant-context-v1"
ENV VITE_TRAVEL_CONTENT_CONTRACT=${VITE_TRAVEL_CONTENT_CONTRACT} \
    VITE_ASSISTANT_CONTEXT_CONTRACT=${VITE_ASSISTANT_CONTEXT_CONTRACT}
ARG RUN_TESTS="true"
ARG VITE_ROAMSYNC_ACCOUNTS="false"
RUN pnpm typecheck && if [ "$RUN_TESTS" = "true" ]; then VITE_ROAMSYNC_ACCOUNTS= VITE_DISCOVERY_PRODUCT= VITE_TRAVEL_CONTENT_CONTRACT= VITE_ASSISTANT_CONTEXT_CONTRACT= pnpm test --maxWorkers=1; fi && pnpm build
RUN node scripts/write-build-manifest.mjs

FROM nginx:1.27-alpine AS production

# Ship only attested application artifacts, not the base image's sample site.
RUN rm -f /usr/share/nginx/html/index.html /usr/share/nginx/html/50x.html
ARG VITE_ROAMSYNC_ACCOUNTS="false"
COPY nginx.local-product.conf.template nginx.local-account.conf.template /tmp/roamsync/
RUN if [ "$VITE_ROAMSYNC_ACCOUNTS" = "true" ]; then template=nginx.local-account.conf.template; else template=nginx.local-product.conf.template; fi && \
    mkdir -p /etc/nginx/templates && mv "/tmp/roamsync/$template" /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
COPY --from=build /app/release-manifest.json /usr/share/nginx/roamsync-source-manifest.json

EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
