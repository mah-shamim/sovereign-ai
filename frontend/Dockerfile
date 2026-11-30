# Build Nuxt with the Node.js LTS toolchain.
FROM node:22-alpine AS build
WORKDIR /app

COPY package*.json ./
RUN npm install

COPY . .
RUN npm run build

# The production Nitro output is self-contained; npm tooling is not needed at runtime.
FROM node:22-alpine AS runtime
ENV NODE_ENV=production NITRO_HOST=0.0.0.0 NITRO_PORT=3000
WORKDIR /app

# Remove bundled package managers and their dependency tree from the runtime image.
# This avoids shipping npm's tar/minimatch/pacote/sigstore packages in production.
RUN rm -rf /usr/local/lib/node_modules/npm \
           /usr/local/lib/node_modules/corepack \
           /usr/local/bin/npm \
           /usr/local/bin/npx \
           /usr/local/bin/corepack

COPY --from=build /app/.output ./.output

EXPOSE 3000
USER node
CMD ["node", ".output/server/index.mjs"]
